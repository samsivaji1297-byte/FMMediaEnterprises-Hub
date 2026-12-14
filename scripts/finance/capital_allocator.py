#!/usr/bin/env python3
"""
Division IV & VI — Deterministic Capital Allocation & Scenario Engine.

Reads:
  - data/ledgers/financial_overview.json
  - data/ledgers/cash_ledger.json
  - data/ledgers/asset_portfolio.json
  - data/ledgers/opportunity_ledger.json
  - data/ledgers/capital_ledger.json

Writes:
  - data/ledgers/capital_ledger.json

Strict invariants:
  - Python 3.12 standard library only (zero external dependencies).
  - All financial calculations use decimal.Decimal quantized cleanly.
  - Never treats unpaid gross sales as available or deployable cash.
  - Strictly advisory: human_approval_required is always true; zero autonomous transfers.
  - Preserves custom user allocations, policy thresholds, and custom scenarios.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any

AEDT = timezone(timedelta(hours=11), name="AEDT")
CENT = Decimal("0.01")
HUNDRED = Decimal("100")

DEFAULT_RESERVE_TARGET_PCT = Decimal("30.00")
DEFAULT_MAX_CONCENTRATION_PCT = Decimal("50.00")

STANDARD_SCENARIO_IDS = {
    "reinvest_10_pct_deployable",
    "reinvest_25_pct_deployable",
    "revenue_drop_30_pct",
    "opex_increase_25_pct",
    "single_asset_70_pct_concentration_shock",
}


def now_aedt() -> datetime:
    return datetime.now(AEDT)


def now_aedt_iso() -> str:
    return now_aedt().isoformat(timespec="seconds")


def parse_iso_aedt(timestamp_str: str | None) -> datetime | None:
    if not timestamp_str or not isinstance(timestamp_str, str):
        return None
    cleaned = timestamp_str.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=AEDT)
        return dt.astimezone(AEDT)
    except ValueError:
        return None


def d(value: Any, default: str = "0.00") -> Decimal:
    if value is None or isinstance(value, bool):
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "")
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text or text in {"-", ".", "-."}:
        return Decimal(default)
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal(default)


def q_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def q_str(value: Decimal) -> str:
    return f"{q_money(value):.2f}"


def resolve_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def read_json_safe(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return default


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    tmp_path.replace(path)


def _extract_portfolio_assets(portfolio_raw: Any) -> list[dict[str, Any]]:
    if isinstance(portfolio_raw, dict):
        if isinstance(portfolio_raw.get("assets"), list):
            return [a for a in portfolio_raw["assets"] if isinstance(a, dict)]
        if isinstance(portfolio_raw.get("items"), list):
            return [a for a in portfolio_raw["items"] if isinstance(a, dict)]
    elif isinstance(portfolio_raw, list):
        return [a for a in portfolio_raw if isinstance(a, dict)]
    return []


def _compute_committed_capital(
    capital_ledger: dict[str, Any],
    cash_ledger: dict[str, Any],
) -> tuple[Decimal, str]:
    allocations = capital_ledger.get("allocations")
    if isinstance(allocations, list) and allocations:
        active_sum = Decimal("0.00")
        has_active = False
        for alloc in allocations:
            if not isinstance(alloc, dict):
                continue
            status = str(alloc.get("status") or "").strip().lower()
            if status in {"active", "committed"}:
                amt = d(alloc.get("committed_amount_aud") or alloc.get("amount_aud"), "0.00")
                if amt > Decimal("0.00"):
                    active_sum = q_money(active_sum + amt)
                    has_active = True
        if has_active:
            return active_sum, "MANUAL_VERIFIED"

    cash_committed = q_money(max(Decimal("0.00"), d(cash_ledger.get("committed_capital"), "0.00")))
    return cash_committed, ("VERIFIED_API" if cash_ledger else "UNKNOWN")


def _compute_monthly_opex(
    cash_ledger: dict[str, Any],
    portfolio_raw: Any,
    reference_now: datetime,
) -> tuple[Decimal, str]:
    expenses = cash_ledger.get("operating_expenses")
    if isinstance(expenses, list) and expenses:
        cutoff = reference_now.date() - timedelta(days=29)
        trailing_sum = Decimal("0.00")
        undated_sum = Decimal("0.00")
        has_verified = False
        has_estimate = False

        for exp in expenses:
            if not isinstance(exp, dict):
                continue
            amt = max(Decimal("0.00"), q_money(d(exp.get("amount_aud"), "0.00")))
            if amt == Decimal("0.00"):
                continue
            tier = str(exp.get("epistemic_tier") or "MANUAL_VERIFIED").upper()
            if tier in {"VERIFIED_API", "MANUAL_VERIFIED"}:
                has_verified = True
            else:
                has_estimate = True

            ts = (
                exp.get("date_aedt")
                or exp.get("timestamp_aedt")
                or exp.get("created_at_aedt")
                or exp.get("incurred_at")
            )
            dt = parse_iso_aedt(ts)
            is_recurring = bool(exp.get("recurring_monthly"))
            if is_recurring or dt is None:
                undated_sum = q_money(undated_sum + amt)
            elif dt.date() >= cutoff:
                trailing_sum = q_money(trailing_sum + amt)

        total = q_money(trailing_sum + undated_sum)
        prov = "MANUAL_VERIFIED" if has_verified and not has_estimate else (
            "ESTIMATE" if has_estimate else "VERIFIED_API"
        )
        return total, prov

    if isinstance(portfolio_raw, dict):
        summary = portfolio_raw.get("summary")
        if isinstance(summary, dict) and summary.get("operating_cost_aud") is not None:
            port_opex = max(Decimal("0.00"), q_money(d(summary.get("operating_cost_aud"), "0.00")))
            prov = str(summary.get("financial_epistemic_tier") or "ESTIMATE")
            return port_opex, prov

    return Decimal("0.00"), "VERIFIED_API"


def _compute_concentration_metrics(
    financial_overview: dict[str, Any],
    portfolio_assets: list[dict[str, Any]],
) -> tuple[Decimal, str | None, str]:
    top_pct = max(Decimal("0.00"), q_money(d(financial_overview.get("revenue_concentration_top1_pct"), "0.00")))
    rev_by_prod = financial_overview.get("revenue_by_product")
    if isinstance(rev_by_prod, list) and rev_by_prod and top_pct > Decimal("0.00"):
        top_name = str(rev_by_prod[0].get("product_name") or rev_by_prod[0].get("asset_id") or "")
        return top_pct, (top_name or None), "VERIFIED_API"

    asset_revs: list[tuple[Decimal, str]] = []
    for asset in portfolio_assets:
        raw_rev = asset.get("verified_revenue_aud") if asset.get("verified_revenue_aud") is not None else asset.get("revenue_aud")
        rev = max(Decimal("0.00"), q_money(d(raw_rev, "0.00")))
        if rev > Decimal("0.00"):
            label = str(asset.get("title") or asset.get("slug") or asset.get("asset_id") or "Unnamed Asset")
            asset_revs.append((rev, label))

    total_rev = sum((r for r, _ in asset_revs), Decimal("0.00"))
    if total_rev > Decimal("0.00"):
        asset_revs.sort(key=lambda item: item[0], reverse=True)
        top_rev, top_label = asset_revs[0]
        pct = q_money((top_rev / total_rev) * HUNDRED)
        return pct, top_label, "ESTIMATE"

    return Decimal("0.00"), None, "VERIFIED_API"


def _compute_runway(
    liquid_cash_aud: Decimal,
    monthly_revenue_aud: Decimal,
    monthly_opex_aud: Decimal,
) -> tuple[str | None, str, str]:
    """
    Compute deterministic runway in months.
    Returns (runway_months_str_or_None, runway_status, runway_note).
    Never invents synthetic numbers when OpEx is zero or cashflow is positive.
    """
    if monthly_opex_aud <= Decimal("0.00"):
        return (
            None,
            "ZERO_BURN_UNBOUNDED",
            "Monthly OpEx is $0.00 AUD; runway is unbounded under current zero-cost infrastructure.",
        )

    net_burn = q_money(monthly_opex_aud - monthly_revenue_aud)
    if net_burn <= Decimal("0.00"):
        return (
            None,
            "SELF_SUSTAINING",
            "Verified monthly revenue covers or exceeds monthly OpEx; net cash burn is $0.00 AUD.",
        )

    if liquid_cash_aud <= Decimal("0.00"):
        return (
            "0.00",
            "NO_LIQUID_BUFFER",
            "Net monthly burn exceeds $0.00 AUD with $0.00 AUD liquid cash buffer.",
        )

    months = q_money(liquid_cash_aud / net_burn)
    return (
        q_str(months),
        "FINITE_BURN",
        f"Computed as liquid cash (${q_str(liquid_cash_aud)}) / net monthly burn (${q_str(net_burn)}).",
    )


def _build_scenario_record(
    *,
    scenario_id: str,
    label: str,
    category: str,
    assumptions: dict[str, Any],
    post_cash_aud: Decimal,
    explicit_reserves_aud: Decimal,
    reserve_target_aud: Decimal,
    committed_capital_aud: Decimal,
    deployed_aud: Decimal,
    monthly_revenue_aud: Decimal,
    monthly_opex_aud: Decimal,
    projected_concentration_pct: Decimal,
    max_concentration_pct: Decimal,
    epistemic_tier: str,
) -> dict[str, Any]:
    post_available_aud = max(
        Decimal("0.00"),
        q_money(post_cash_aud - explicit_reserves_aud - committed_capital_aud),
    )
    post_headroom_aud = max(
        Decimal("0.00"),
        q_money(post_cash_aud - reserve_target_aud - committed_capital_aud),
    )
    post_net_cf_aud = q_money(monthly_revenue_aud - monthly_opex_aud)
    liquid_for_runway = max(Decimal("0.00"), q_money(post_cash_aud - committed_capital_aud))
    runway_months, runway_status, runway_note = _compute_runway(
        liquid_for_runway,
        monthly_revenue_aud,
        monthly_opex_aud,
    )

    reserve_breached = (
        reserve_target_aud > Decimal("0.00")
        and q_money(post_cash_aud - committed_capital_aud) < reserve_target_aud
    )
    concentration_breached = projected_concentration_pct > max_concentration_pct
    negative_cashflow = post_net_cf_aud < Decimal("0.00")

    if reserve_breached or concentration_breached:
        guardrail_status = "BREACH"
    elif negative_cashflow:
        guardrail_status = "WARN"
    else:
        guardrail_status = "PASS"

    return {
        "scenario_id": scenario_id,
        "label": label,
        "category": category,
        "assumptions": assumptions,
        "projected_deployed_aud": q_str(deployed_aud),
        "post_scenario_available_cash_aud": q_str(post_available_aud),
        "post_scenario_deployable_headroom_aud": q_str(post_headroom_aud),
        "post_scenario_reserve_target_aud": q_str(reserve_target_aud),
        "post_scenario_monthly_revenue_aud": q_str(monthly_revenue_aud),
        "post_scenario_monthly_opex_aud": q_str(monthly_opex_aud),
        "post_scenario_net_monthly_cashflow_aud": q_str(post_net_cf_aud),
        "post_scenario_runway_months": runway_months,
        "post_scenario_runway_status": runway_status,
        "post_scenario_runway_note": runway_note,
        "projected_top_asset_concentration_pct": q_str(projected_concentration_pct),
        "reserve_breached": reserve_breached,
        "concentration_limit_breached": concentration_breached,
        "guardrail_status": guardrail_status,
        "epistemic_tier": epistemic_tier,
        "requires_human_approval": True,
    }


def _extract_advisory_candidates(
    opportunity_ledger: dict[str, Any],
    deployable_headroom_aud: Decimal,
) -> list[dict[str, Any]]:
    opps = opportunity_ledger.get("opportunities")
    if not isinstance(opps, list):
        return []

    candidates: list[dict[str, Any]] = []
    for opp in opps:
        if not isinstance(opp, dict):
            continue
        rec = str(opp.get("routing_recommendation") or "")
        if rec not in {"HUMAN_REVIEW_PRODUCT", "AUTO_BUILD_UTILITY"}:
            continue
        qual = opp.get("qualitative_analysis") or {}
        rev_scenarios = qual.get("revenue_scenarios") or {}
        candidates.append(
            {
                "slug": str(opp.get("slug") or ""),
                "title": str(opp.get("title") or "Untitled Opportunity"),
                "category": str(opp.get("category") or "General"),
                "opportunity_score": q_str(d(opp.get("opportunity_score"), "0.00")),
                "routing_recommendation": rec,
                "projected_base_monthly_aud": q_str(d(rev_scenarios.get("base_monthly_aud"), "0.00")),
                "deployable_headroom_aud": q_str(deployable_headroom_aud),
                "epistemic_tier": str(opp.get("epistemic_tier") or "ESTIMATE"),
                "requires_human_approval": True,
            }
        )
        if len(candidates) >= 8:
            break
    return candidates


def evaluate_capital_state(
    *,
    financial_overview: dict[str, Any],
    cash_ledger: dict[str, Any],
    asset_portfolio: Any,
    opportunity_ledger: dict[str, Any],
    existing_capital_ledger: dict[str, Any],
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    ref_now = (reference_now or now_aedt()).astimezone(AEDT)
    base_cap = dict(existing_capital_ledger) if isinstance(existing_capital_ledger, dict) else {}

    reserve_target_pct = max(
        Decimal("0.00"),
        min(HUNDRED, q_money(d(base_cap.get("reserve_target_pct"), str(DEFAULT_RESERVE_TARGET_PCT)))),
    )
    max_concentration_pct = max(
        Decimal("0.00"),
        min(
            HUNDRED,
            q_money(d(base_cap.get("max_single_asset_concentration_pct"), str(DEFAULT_MAX_CONCENTRATION_PCT))),
        ),
    )

    net_cash_balance_aud = q_money(d(cash_ledger.get("net_cash_balance_aud"), "0.00"))
    explicit_reserves_aud = max(Decimal("0.00"), q_money(d(cash_ledger.get("cash_reserves"), "0.00")))
    pending_payouts_aud = max(Decimal("0.00"), q_money(d(cash_ledger.get("pending_payouts_aud"), "0.00")))

    committed_capital_aud, committed_prov = _compute_committed_capital(base_cap, cash_ledger)

    if cash_ledger.get("available_deployable_cash_aud") is not None:
        available_cash_aud = max(
            Decimal("0.00"),
            q_money(d(cash_ledger.get("available_deployable_cash_aud"), "0.00")),
        )
    else:
        available_cash_aud = max(
            Decimal("0.00"),
            q_money(net_cash_balance_aud - explicit_reserves_aud - committed_capital_aud),
        )

    policy_reserve_aud = (
        q_money(net_cash_balance_aud * (reserve_target_pct / HUNDRED))
        if net_cash_balance_aud > Decimal("0.00")
        else Decimal("0.00")
    )
    reserve_target_aud = max(explicit_reserves_aud, policy_reserve_aud)
    deployable_headroom_aud = max(
        Decimal("0.00"),
        q_money(net_cash_balance_aud - reserve_target_aud - committed_capital_aud),
    )

    monthly_block = financial_overview.get("monthly") if isinstance(financial_overview.get("monthly"), dict) else {}
    monthly_revenue_aud = max(Decimal("0.00"), q_money(d(monthly_block.get("net_revenue_aud"), "0.00")))
    sales_status = (
        financial_overview.get("integration_health", {}).get("sales_api", {}).get("status")
        if isinstance(financial_overview.get("integration_health"), dict)
        else None
    )
    revenue_prov = "VERIFIED_API" if sales_status == "OK" else (
        "VERIFIED_API" if monthly_revenue_aud > Decimal("0.00") else "UNKNOWN"
    )

    monthly_opex_aud, opex_prov = _compute_monthly_opex(cash_ledger, asset_portfolio, ref_now)

    liquid_for_runway = max(Decimal("0.00"), q_money(net_cash_balance_aud - committed_capital_aud))
    runway_months, runway_status, runway_note = _compute_runway(
        liquid_for_runway,
        monthly_revenue_aud,
        monthly_opex_aud,
    )

    portfolio_assets = _extract_portfolio_assets(asset_portfolio)
    top_conc_pct, top_conc_asset, conc_prov = _compute_concentration_metrics(
        financial_overview,
        portfolio_assets,
    )
    concentration_alert = top_conc_pct > max_concentration_pct

    cash_prov = "VERIFIED_API" if (
        isinstance(cash_ledger.get("payouts_received"), list) and len(cash_ledger["payouts_received"]) > 0
    ) or (
        isinstance(financial_overview.get("integration_health"), dict)
        and financial_overview["integration_health"].get("payouts_api", {}).get("status") == "OK"
    ) else ("MANUAL_VERIFIED" if explicit_reserves_aud > Decimal("0.00") or net_cash_balance_aud > Decimal("0.00") else "ESTIMATE")

    baseline = {
        "available_cash_aud": q_str(available_cash_aud),
        "net_cash_balance_aud": q_str(net_cash_balance_aud),
        "pending_payouts_excluded_aud": q_str(pending_payouts_aud),
        "explicit_cash_reserves_aud": q_str(explicit_reserves_aud),
        "reserve_target_pct": q_str(reserve_target_pct),
        "reserve_target_aud": q_str(reserve_target_aud),
        "committed_capital_aud": q_str(committed_capital_aud),
        "deployable_headroom_aud": q_str(deployable_headroom_aud),
        "monthly_verified_revenue_aud": q_str(monthly_revenue_aud),
        "monthly_opex_aud": q_str(monthly_opex_aud),
        "monthly_net_cashflow_aud": q_str(q_money(monthly_revenue_aud - monthly_opex_aud)),
        "runway_months": runway_months,
        "runway_status": runway_status,
        "runway_note": runway_note,
        "top_asset_concentration_pct": q_str(top_conc_pct),
        "top_concentration_asset": top_conc_asset,
        "max_single_asset_concentration_pct": q_str(max_concentration_pct),
        "concentration_alert": concentration_alert,
        "provenance": {
            "cash_and_reserves": cash_prov,
            "committed_capital": committed_prov,
            "monthly_revenue": revenue_prov,
            "monthly_opex": opex_prov,
            "concentration": conc_prov,
        },
    }

    deploy_10 = q_money(deployable_headroom_aud * Decimal("0.10"))
    deploy_25 = q_money(deployable_headroom_aud * Decimal("0.25"))
    baseline_cash_aud = max(Decimal("0.00"), net_cash_balance_aud)

    deterministic_scenarios = [
        _build_scenario_record(
            scenario_id="reinvest_10_pct_deployable",
            label="Reinvest 10% of Deployable Headroom",
            category="reinvestment",
            assumptions={
                "reinvestment_pct_of_deployable": "10.00",
                "revenue_multiplier": "1.00",
                "opex_multiplier": "1.00",
            },
            post_cash_aud=max(Decimal("0.00"), q_money(baseline_cash_aud - deploy_10)),
            explicit_reserves_aud=explicit_reserves_aud,
            reserve_target_aud=reserve_target_aud,
            committed_capital_aud=committed_capital_aud,
            deployed_aud=deploy_10,
            monthly_revenue_aud=monthly_revenue_aud,
            monthly_opex_aud=monthly_opex_aud,
            projected_concentration_pct=top_conc_pct,
            max_concentration_pct=max_concentration_pct,
            epistemic_tier="ESTIMATE",
        ),
        _build_scenario_record(
            scenario_id="reinvest_25_pct_deployable",
            label="Reinvest 25% of Deployable Headroom",
            category="reinvestment",
            assumptions={
                "reinvestment_pct_of_deployable": "25.00",
                "revenue_multiplier": "1.00",
                "opex_multiplier": "1.00",
            },
            post_cash_aud=max(Decimal("0.00"), q_money(baseline_cash_aud - deploy_25)),
            explicit_reserves_aud=explicit_reserves_aud,
            reserve_target_aud=reserve_target_aud,
            committed_capital_aud=committed_capital_aud,
            deployed_aud=deploy_25,
            monthly_revenue_aud=monthly_revenue_aud,
            monthly_opex_aud=monthly_opex_aud,
            projected_concentration_pct=top_conc_pct,
            max_concentration_pct=max_concentration_pct,
            epistemic_tier="ESTIMATE",
        ),
        _build_scenario_record(
            scenario_id="revenue_drop_30_pct",
            label="Stress Test: -30% Monthly Revenue Drop",
            category="stress_test",
            assumptions={
                "revenue_shock_pct": "-30.00",
                "opex_multiplier": "1.00",
            },
            post_cash_aud=baseline_cash_aud,
            explicit_reserves_aud=explicit_reserves_aud,
            reserve_target_aud=reserve_target_aud,
            committed_capital_aud=committed_capital_aud,
            deployed_aud=Decimal("0.00"),
            monthly_revenue_aud=q_money(monthly_revenue_aud * Decimal("0.70")),
            monthly_opex_aud=monthly_opex_aud,
            projected_concentration_pct=top_conc_pct,
            max_concentration_pct=max_concentration_pct,
            epistemic_tier="ESTIMATE",
        ),
        _build_scenario_record(
            scenario_id="opex_increase_25_pct",
            label="Stress Test: +25% Monthly OpEx Increase",
            category="stress_test",
            assumptions={
                "revenue_multiplier": "1.00",
                "opex_shock_pct": "+25.00",
            },
            post_cash_aud=baseline_cash_aud,
            explicit_reserves_aud=explicit_reserves_aud,
            reserve_target_aud=reserve_target_aud,
            committed_capital_aud=committed_capital_aud,
            deployed_aud=Decimal("0.00"),
            monthly_revenue_aud=monthly_revenue_aud,
            monthly_opex_aud=q_money(monthly_opex_aud * Decimal("1.25")),
            projected_concentration_pct=top_conc_pct,
            max_concentration_pct=max_concentration_pct,
            epistemic_tier="ESTIMATE",
        ),
        _build_scenario_record(
            scenario_id="single_asset_70_pct_concentration_shock",
            label="Concentration Shock: 70% Single-Asset Dependency Loss",
            category="concentration_shock",
            assumptions={
                "simulated_top_asset_share_pct": "70.00",
                "revenue_retained_after_loss_pct": "30.00",
            },
            post_cash_aud=baseline_cash_aud,
            explicit_reserves_aud=explicit_reserves_aud,
            reserve_target_aud=reserve_target_aud,
            committed_capital_aud=committed_capital_aud,
            deployed_aud=Decimal("0.00"),
            monthly_revenue_aud=q_money(monthly_revenue_aud * Decimal("0.30")),
            monthly_opex_aud=monthly_opex_aud,
            projected_concentration_pct=Decimal("70.00"),
            max_concentration_pct=max_concentration_pct,
            epistemic_tier="HYPOTHESIS",
        ),
    ]

    preserved_custom_scenarios: list[dict[str, Any]] = []
    if isinstance(base_cap.get("scenarios"), list):
        for sc in base_cap["scenarios"]:
            if not isinstance(sc, dict):
                continue
            sid = str(sc.get("scenario_id") or sc.get("id") or "").strip()
            if sid not in STANDARD_SCENARIO_IDS or bool(sc.get("user_defined")):
                preserved_custom_scenarios.append(sc)

    preserved_allocations = (
        [a for a in base_cap["allocations"] if isinstance(a, dict)]
        if isinstance(base_cap.get("allocations"), list)
        else []
    )
    for alloc in preserved_allocations:
        alloc.setdefault("requires_human_approval", True)

    advisory_candidates = _extract_advisory_candidates(opportunity_ledger, deployable_headroom_aud)

    updated = dict(base_cap)
    updated.update(
        {
            "schema_version": str(base_cap.get("schema_version") or "1.0.0"),
            "timezone": "AEDT (UTC+11)",
            "last_updated_aedt": ref_now.isoformat(timespec="seconds"),
            "reserve_target_pct": q_str(reserve_target_pct),
            "max_single_asset_concentration_pct": q_str(max_concentration_pct),
            "human_approval_required": True,
            "autonomous_execution_allowed": False,
            "baseline": baseline,
            "scenarios": deterministic_scenarios + preserved_custom_scenarios,
            "allocations": preserved_allocations,
            "advisory_reinvestment_candidates": advisory_candidates,
            "epistemic_notes": (
                "Deterministic capital allocation ledger. Unpaid gross sales and pending payouts are excluded "
                "from available cash and deployable headroom. All deployment actions require explicit human approval."
            ),
        }
    )
    return updated


def run_capital_allocator(
    repo_root: Path | None = None,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    root = repo_root or resolve_project_root()
    ledgers_dir = root / "data" / "ledgers"

    financial_overview = read_json_safe(ledgers_dir / "financial_overview.json", default={}) or {}
    cash_ledger = read_json_safe(ledgers_dir / "cash_ledger.json", default={}) or {}
    asset_portfolio = read_json_safe(ledgers_dir / "asset_portfolio.json", default={"assets": []})
    opportunity_ledger = read_json_safe(ledgers_dir / "opportunity_ledger.json", default={}) or {}
    capital_path = ledgers_dir / "capital_ledger.json"
    existing_capital_ledger = read_json_safe(capital_path, default={}) or {}

    updated_ledger = evaluate_capital_state(
        financial_overview=financial_overview,
        cash_ledger=cash_ledger,
        asset_portfolio=asset_portfolio,
        opportunity_ledger=opportunity_ledger,
        existing_capital_ledger=existing_capital_ledger,
        reference_now=reference_now,
    )
    atomic_write_json(capital_path, updated_ledger)
    return updated_ledger


def main() -> int:
    result = run_capital_allocator()
    baseline = result.get("baseline", {})
    print(
        json.dumps(
            {
                "status": "OK",
                "last_updated_aedt": result.get("last_updated_aedt"),
                "available_cash_aud": baseline.get("available_cash_aud"),
                "deployable_headroom_aud": baseline.get("deployable_headroom_aud"),
                "reserve_target_aud": baseline.get("reserve_target_aud"),
                "monthly_opex_aud": baseline.get("monthly_opex_aud"),
                "runway_months": baseline.get("runway_months"),
                "runway_status": baseline.get("runway_status"),
                "top_asset_concentration_pct": baseline.get("top_asset_concentration_pct"),
                "concentration_alert": baseline.get("concentration_alert"),
                "scenarios_evaluated": len(result.get("scenarios", [])),
                "human_approval_required": result.get("human_approval_required"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Division V — Acquisition Due-Diligence & Valuation Engine.

Reads:
  - data/ledgers/acquisition_pipeline.json
  - data/ledgers/capital_ledger.json (optional, for deployable funding headroom)

Writes:
  - data/ledgers/acquisition_pipeline.json

Strict invariants:
  - Deterministic Decimal valuation math; never fabricates missing financial inputs.
  - Enforces strict evidence provenance classification:
      INDEPENDENTLY_VERIFIED, PARTIALLY_VERIFIED, SELLER_REPORTED, ESTIMATED, UNKNOWN.
  - Uses core.llm_router only for qualitative due_diligence_checklist & key_risks enrichment
    when API keys are available, with deterministic fallback otherwise.
  - Strictly advisory: autonomous_execution_allowed is always false.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from core.llm_router import parse_json_response, route_llm_call
except ImportError:
    parse_json_response = None
    route_llm_call = None

AEDT = timezone(timedelta(hours=11), name="AEDT")
CENT = Decimal("0.01")
TWELVE = Decimal("12")
HUNDRED = Decimal("100")

VALID_PROVENANCE_TIERS = [
    "INDEPENDENTLY_VERIFIED",
    "PARTIALLY_VERIFIED",
    "SELLER_REPORTED",
    "ESTIMATED",
    "UNKNOWN",
]
VALID_PROVENANCE_SET = set(VALID_PROVENANCE_TIERS)

STATIC_FX_TO_AUD: dict[str, Decimal] = {
    "AUD": Decimal("1.0000"),
    "USD": Decimal("1.5400"),
    "EUR": Decimal("1.6600"),
    "GBP": Decimal("1.9500"),
    "CAD": Decimal("1.1000"),
    "NZD": Decimal("0.9100"),
    "SGD": Decimal("1.1400"),
}

MAX_ACCEPTABLE_PROFIT_MULTIPLE = Decimal("4.50")
MAX_ACCEPTABLE_REVENUE_MULTIPLE = Decimal("6.00")
MAX_ACCEPTABLE_PAYBACK_MONTHS = Decimal("48.00")


def now_aedt_iso() -> str:
    return datetime.now(AEDT).isoformat(timespec="seconds")


def d_opt(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "")
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text or text in {"-", ".", "-."}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def q_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def q_str(value: Decimal) -> str:
    return f"{q_money(value):.2f}"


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


def _extract_aud_value(
    target: dict[str, Any],
    aud_keys: tuple[str, ...],
    generic_keys: tuple[str, ...],
    default_currency: str,
) -> tuple[Decimal | None, str]:
    for k in aud_keys:
        val = d_opt(target.get(k))
        if val is not None:
            return q_money(val), "AUD"
    for k in generic_keys:
        val = d_opt(target.get(k))
        if val is not None:
            cur = str(target.get("currency") or default_currency or "AUD").strip().upper()
            rate = STATIC_FX_TO_AUD.get(cur, Decimal("1.0000"))
            return q_money(val * rate), cur
    return None, default_currency


def classify_evidence_quality(target: dict[str, Any], has_any_financials: bool) -> str:
    verified_sources = target.get("verified_sources")
    verified_list = (
        [str(s).strip() for s in verified_sources if str(s).strip()]
        if isinstance(verified_sources, list)
        else []
    )
    revenue_verified = bool(target.get("revenue_independently_verified"))
    traffic_verified = bool(target.get("traffic_independently_verified"))
    seller_claims_present = bool(
        target.get("seller_reported")
        or any(
            target.get(k) is not None
            for k in (
                "asking_price_aud",
                "asking_price",
                "annual_revenue_aud",
                "monthly_revenue_aud",
                "annual_profit_aud",
                "monthly_profit_aud",
            )
        )
    )

    explicit = str(
        target.get("evidence_quality")
        or target.get("provenance")
        or target.get("verification_status")
        or ""
    ).strip().upper()

    if revenue_verified and (traffic_verified or len(verified_list) >= 2):
        return "INDEPENDENTLY_VERIFIED"
    if explicit == "INDEPENDENTLY_VERIFIED" and (len(verified_list) >= 1 or revenue_verified):
        return "INDEPENDENTLY_VERIFIED"
    if revenue_verified or traffic_verified or len(verified_list) >= 1:
        return "PARTIALLY_VERIFIED"
    if explicit in VALID_PROVENANCE_SET:
        if explicit == "INDEPENDENTLY_VERIFIED" and not verified_list and not revenue_verified:
            return "PARTIALLY_VERIFIED" if seller_claims_present else "UNKNOWN"
        return explicit
    if seller_claims_present or has_any_financials:
        return "SELLER_REPORTED"
    return "UNKNOWN"


def _deterministic_diligence_and_risks(
    target: dict[str, Any],
    evidence_quality: str,
    valuation: dict[str, Any],
    missing_inputs: list[str],
    status: str,
) -> dict[str, Any]:
    title = str(target.get("name") or target.get("title") or target.get("target_id") or "Target Asset")
    checklist: list[str] = []
    risks: list[str] = []

    if evidence_quality in {"UNKNOWN", "ESTIMATED", "SELLER_REPORTED"}:
        checklist.append(
            "Obtain read-only payment processor access (Stripe/Gumroad/Paddle) and raw 12-month payout statements."
        )
        checklist.append(
            "Verify trailing 12-month organic search and referral telemetry via read-only Google Search Console / GA4."
        )
    elif evidence_quality == "PARTIALLY_VERIFIED":
        checklist.append(
            "Reconcile partially verified metrics against bank/payout deposits and refund/chargeback logs."
        )

    checklist.extend(
        [
            f"Confirm full IP ownership, domain transfer mechanics, and absence of licensed/restricted assets for {title}.",
            "Audit customer concentration, churn/refund rates, and hidden recurring SaaS/API hosting dependencies.",
            "Validate post-acquisition operator hours per week and technical handoff documentation.",
        ]
    )

    if missing_inputs:
        risks.append(f"Incomplete financial disclosure; missing inputs: {', '.join(missing_inputs)}.")
    if evidence_quality in {"SELLER_REPORTED", "ESTIMATED", "UNKNOWN"}:
        risks.append(
            f"Evidence quality is {evidence_quality}; reported economics are unverified against primary APIs."
        )
    if valuation.get("profit_multiple") is not None:
        pm = Decimal(valuation["profit_multiple"])
        if pm > MAX_ACCEPTABLE_PROFIT_MULTIPLE:
            risks.append(
                f"Profit multiple of {pm:.2f}x exceeds conservative {MAX_ACCEPTABLE_PROFIT_MULTIPLE:.2f}x ceiling."
            )
    if valuation.get("estimated_payback_months") is not None:
        pb = Decimal(valuation["estimated_payback_months"])
        if pb > MAX_ACCEPTABLE_PAYBACK_MONTHS:
            risks.append(
                f"Estimated payback period of {pb:.2f} months exceeds {MAX_ACCEPTABLE_PAYBACK_MONTHS:.0f}-month threshold."
            )
    if valuation.get("funding_gap_vs_deployable_aud") is not None:
        gap = Decimal(valuation["funding_gap_vs_deployable_aud"])
        if gap > Decimal("0.00"):
            risks.append(
                f"Asking price exceeds current deployable headroom by ${gap:.2f} AUD; requires external capital or price reduction."
            )
    if status == "PASS_ON_ECONOMICS" and not risks:
        risks.append("Deterministic acquisition economics fail minimum return/payback thresholds.")
    if not risks:
        risks.append("Platform dependency and post-handoff traffic/conversion decay must be monitored.")

    return {
        "due_diligence_checklist": checklist[:6],
        "key_risks": risks[:6],
        "qualitative_epistemic_tier": "DETERMINISTIC_FALLBACK",
    }


def _has_any_llm_key() -> bool:
    return any(
        os.getenv(k, "").strip()
        for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")
    )


def _enrich_target_with_llm(
    target: dict[str, Any],
    evidence_quality: str,
    valuation: dict[str, Any],
    missing_inputs: list[str],
    status: str,
) -> dict[str, Any]:
    fallback = _deterministic_diligence_and_risks(
        target, evidence_quality, valuation, missing_inputs, status
    )
    if route_llm_call is None or parse_json_response is None or not _has_any_llm_key():
        return fallback

    sanitized_context = {
        "name": str(target.get("name") or target.get("title") or "Unnamed Target"),
        "asset_type": str(target.get("asset_type") or target.get("category") or "digital_asset"),
        "url": str(target.get("url") or ""),
        "evidence_quality": evidence_quality,
        "deterministic_status": status,
        "valuation": valuation,
        "missing_inputs": missing_inputs,
        "seller_notes": str(target.get("notes") or target.get("description") or "")[:400],
    }

    system_prompt = (
        "You are a conservative M&A financial diligence analyst. Return strict JSON only with keys "
        "'due_diligence_checklist' (list of 4-6 concrete verification steps) and "
        "'key_risks' (list of 3-5 concise risk bullets). Never invent or modify financial figures."
    )
    user_prompt = (
        "Generate structured qualitative due diligence checklist and key risks for this acquisition target:\n"
        + json.dumps(sanitized_context, ensure_ascii=False)
    )

    try:
        resp = route_llm_call(
            task_name="acquisition_deal_diligence",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            preferred_tier="gemini",
            json_mode=True,
            temperature=0.2,
            max_tokens=900,
        )
        parsed = parse_json_response(resp["text"])
        if not isinstance(parsed, dict):
            return fallback

        checklist_raw = parsed.get("due_diligence_checklist")
        risks_raw = parsed.get("key_risks")
        checklist = [
            str(item).strip()
            for item in (checklist_raw if isinstance(checklist_raw, list) else [])
            if str(item).strip()
        ]
        risks = [
            str(item).strip()
            for item in (risks_raw if isinstance(risks_raw, list) else [])
            if str(item).strip()
        ]
        if not checklist or not risks:
            return fallback

        return {
            "due_diligence_checklist": checklist[:6],
            "key_risks": risks[:6],
            "qualitative_epistemic_tier": "AI_HYPOTHESIS",
            "llm_provider": resp.get("provider"),
            "llm_model": resp.get("model"),
        }
    except Exception:
        return fallback


def evaluate_target(
    raw_target: dict[str, Any],
    deployable_headroom_aud: Decimal,
) -> dict[str, Any]:
    target = dict(raw_target)
    default_cur = str(target.get("currency") or "AUD").strip().upper()

    asking_price_aud, asking_cur = _extract_aud_value(
        target,
        ("asking_price_aud",),
        ("asking_price", "list_price"),
        default_cur,
    )
    annual_rev_aud, rev_cur = _extract_aud_value(
        target,
        ("annual_revenue_aud", "ttm_revenue_aud"),
        ("annual_revenue", "ttm_revenue"),
        default_cur,
    )
    monthly_rev_aud, _ = _extract_aud_value(
        target,
        ("monthly_revenue_aud",),
        ("monthly_revenue",),
        default_cur,
    )
    if annual_rev_aud is None and monthly_rev_aud is not None:
        annual_rev_aud = q_money(monthly_rev_aud * TWELVE)
    if monthly_rev_aud is None and annual_rev_aud is not None:
        monthly_rev_aud = q_money(annual_rev_aud / TWELVE)

    annual_profit_aud, _ = _extract_aud_value(
        target,
        ("annual_profit_aud", "annual_sde_aud", "annual_noi_aud", "ttm_profit_aud"),
        ("annual_profit", "annual_sde", "annual_noi", "ttm_profit"),
        default_cur,
    )
    monthly_profit_aud, _ = _extract_aud_value(
        target,
        ("monthly_profit_aud", "monthly_sde_aud", "monthly_noi_aud"),
        ("monthly_profit", "monthly_sde", "monthly_noi"),
        default_cur,
    )
    monthly_opex_aud, _ = _extract_aud_value(
        target,
        ("monthly_opex_aud", "monthly_cost_aud"),
        ("monthly_opex", "monthly_cost"),
        default_cur,
    )

    if monthly_profit_aud is None and monthly_rev_aud is not None and monthly_opex_aud is not None:
        monthly_profit_aud = q_money(monthly_rev_aud - monthly_opex_aud)
    if annual_profit_aud is None and monthly_profit_aud is not None:
        annual_profit_aud = q_money(monthly_profit_aud * TWELVE)
    if monthly_profit_aud is None and annual_profit_aud is not None:
        monthly_profit_aud = q_money(annual_profit_aud / TWELVE)

    has_any_financials = any(
        v is not None
        for v in (asking_price_aud, annual_rev_aud, monthly_rev_aud, annual_profit_aud, monthly_profit_aud)
    )
    evidence_quality = classify_evidence_quality(target, has_any_financials)

    missing_inputs: list[str] = []
    valuation_notes: list[str] = []

    if asking_price_aud is None:
        missing_inputs.append("asking_price_aud")
    if annual_rev_aud is None:
        missing_inputs.append("annual_revenue_aud")
    if annual_profit_aud is None:
        missing_inputs.append("annual_profit_aud")

    if asking_cur != "AUD" or rev_cur != "AUD":
        valuation_notes.append(
            f"Converted non-AUD inputs using conservative static FX table (source currency: {default_cur})."
        )

    revenue_multiple: Decimal | None = None
    if asking_price_aud is not None and annual_rev_aud is not None and annual_rev_aud > Decimal("0.00"):
        revenue_multiple = q_money(asking_price_aud / annual_rev_aud)
    else:
        valuation_notes.append("revenue_multiple unavailable (missing asking_price_aud or positive annual_revenue_aud).")

    profit_multiple: Decimal | None = None
    if asking_price_aud is not None and annual_profit_aud is not None and annual_profit_aud > Decimal("0.00"):
        profit_multiple = q_money(asking_price_aud / annual_profit_aud)
    else:
        valuation_notes.append("profit_multiple unavailable (missing asking_price_aud or positive annual_profit_aud).")

    monthly_net_cash_flow_aud = monthly_profit_aud
    if monthly_net_cash_flow_aud is None:
        valuation_notes.append("monthly_net_cash_flow_aud unavailable (missing profit/OpEx inputs).")

    estimated_payback_months: Decimal | None = None
    if (
        asking_price_aud is not None
        and monthly_net_cash_flow_aud is not None
        and monthly_net_cash_flow_aud > Decimal("0.00")
    ):
        estimated_payback_months = q_money(asking_price_aud / monthly_net_cash_flow_aud)
    else:
        valuation_notes.append("estimated_payback_months unavailable (requires asking_price_aud and positive monthly cash flow).")

    cash_on_cash_yield_pct: Decimal | None = None
    if (
        asking_price_aud is not None
        and asking_price_aud > Decimal("0.00")
        and annual_profit_aud is not None
    ):
        cash_on_cash_yield_pct = q_money((annual_profit_aud / asking_price_aud) * HUNDRED)

    funding_gap_vs_deployable_aud: Decimal | None = None
    if asking_price_aud is not None:
        funding_gap_vs_deployable_aud = max(
            Decimal("0.00"),
            q_money(asking_price_aud - deployable_headroom_aud),
        )

    economics_fail = False
    if annual_profit_aud is not None and annual_profit_aud <= Decimal("0.00"):
        economics_fail = True
    elif monthly_net_cash_flow_aud is not None and monthly_net_cash_flow_aud <= Decimal("0.00"):
        economics_fail = True
    elif profit_multiple is not None and profit_multiple > MAX_ACCEPTABLE_PROFIT_MULTIPLE:
        economics_fail = True
    elif estimated_payback_months is not None and estimated_payback_months > MAX_ACCEPTABLE_PAYBACK_MONTHS:
        economics_fail = True
    elif (
        profit_multiple is None
        and revenue_multiple is not None
        and revenue_multiple > MAX_ACCEPTABLE_REVENUE_MULTIPLE
    ):
        economics_fail = True

    if economics_fail:
        status = "PASS_ON_ECONOMICS"
    elif (
        evidence_quality in {"INDEPENDENTLY_VERIFIED", "PARTIALLY_VERIFIED"}
        and asking_price_aud is not None
        and annual_profit_aud is not None
        and annual_profit_aud > Decimal("0.00")
    ):
        status = "READY_FOR_HUMAN_REVIEW"
    else:
        status = "NEEDS_VERIFICATION"

    valuation = {
        "asking_price_aud": q_str(asking_price_aud) if asking_price_aud is not None else None,
        "annual_revenue_aud": q_str(annual_rev_aud) if annual_rev_aud is not None else None,
        "annual_profit_aud": q_str(annual_profit_aud) if annual_profit_aud is not None else None,
        "revenue_multiple": q_str(revenue_multiple) if revenue_multiple is not None else None,
        "profit_multiple": q_str(profit_multiple) if profit_multiple is not None else None,
        "monthly_net_cash_flow_aud": (
            q_str(monthly_net_cash_flow_aud) if monthly_net_cash_flow_aud is not None else None
        ),
        "estimated_payback_months": (
            q_str(estimated_payback_months) if estimated_payback_months is not None else None
        ),
        "cash_on_cash_yield_pct": (
            q_str(cash_on_cash_yield_pct) if cash_on_cash_yield_pct is not None else None
        ),
        "deployable_headroom_context_aud": q_str(deployable_headroom_aud),
        "funding_gap_vs_deployable_aud": (
            q_str(funding_gap_vs_deployable_aud) if funding_gap_vs_deployable_aud is not None else None
        ),
        "missing_inputs": missing_inputs,
        "notes": valuation_notes,
        "epistemic_tier": evidence_quality,
    }

    qualitative = _enrich_target_with_llm(
        target=target,
        evidence_quality=evidence_quality,
        valuation=valuation,
        missing_inputs=missing_inputs,
        status=status,
    )

    target["evidence_quality"] = evidence_quality
    target["status"] = status
    target["valuation"] = valuation
    target["due_diligence_checklist"] = qualitative["due_diligence_checklist"]
    target["key_risks"] = qualitative["key_risks"]
    target["qualitative_epistemic_tier"] = qualitative["qualitative_epistemic_tier"]
    if qualitative.get("llm_provider"):
        target["qualitative_llm_provider"] = qualitative["llm_provider"]
        target["qualitative_llm_model"] = qualitative["llm_model"]
    target["autonomous_execution_allowed"] = False
    target["requires_human_approval"] = True
    target["evaluated_at_aedt"] = now_aedt_iso()
    return target


def evaluate_pipeline(
    pipeline_raw: dict[str, Any],
    capital_ledger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base = dict(pipeline_raw) if isinstance(pipeline_raw, dict) else {}
    raw_targets = base.get("targets") if isinstance(base.get("targets"), list) else []

    deployable_headroom_aud = Decimal("0.00")
    if isinstance(capital_ledger, dict):
        baseline = capital_ledger.get("baseline")
        if isinstance(baseline, dict):
            val = d_opt(baseline.get("deployable_headroom_aud") or baseline.get("available_cash_aud"))
            if val is not None:
                deployable_headroom_aud = max(Decimal("0.00"), q_money(val))

    evaluated_targets = [
        evaluate_target(t, deployable_headroom_aud)
        for t in raw_targets
        if isinstance(t, dict)
    ]

    status_counts = {
        "READY_FOR_HUMAN_REVIEW": 0,
        "NEEDS_VERIFICATION": 0,
        "PASS_ON_ECONOMICS": 0,
    }
    provenance_counts = {tier: 0 for tier in VALID_PROVENANCE_TIERS}

    for t in evaluated_targets:
        st = str(t.get("status") or "NEEDS_VERIFICATION")
        status_counts[st] = status_counts.get(st, 0) + 1
        eq = str(t.get("evidence_quality") or "UNKNOWN")
        provenance_counts[eq] = provenance_counts.get(eq, 0) + 1

    updated = dict(base)
    updated.update(
        {
            "schema_version": str(base.get("schema_version") or "1.0.0"),
            "timezone": "AEDT (UTC+11)",
            "last_updated_aedt": now_aedt_iso(),
            "provenance_tiers": VALID_PROVENANCE_TIERS,
            "autonomous_execution_allowed": False,
            "requires_human_approval": True,
            "capital_context": {
                "deployable_headroom_aud": q_str(deployable_headroom_aud),
                "source": "data/ledgers/capital_ledger.json",
            },
            "summary": {
                "total_targets": len(evaluated_targets),
                "status_counts": status_counts,
                "provenance_counts": provenance_counts,
            },
            "targets": evaluated_targets,
        }
    )
    return updated


def run_deal_evaluator(repo_root: Path | None = None) -> dict[str, Any]:
    root = repo_root or PROJECT_ROOT
    ledgers_dir = root / "data" / "ledgers"
    pipeline_path = ledgers_dir / "acquisition_pipeline.json"
    capital_path = ledgers_dir / "capital_ledger.json"

    pipeline_raw = read_json_safe(pipeline_path, default={"targets": []}) or {"targets": []}
    capital_ledger = read_json_safe(capital_path, default=None)

    updated = evaluate_pipeline(pipeline_raw, capital_ledger=capital_ledger)
    atomic_write_json(pipeline_path, updated)
    return updated


def main() -> int:
    result = run_deal_evaluator()
    print(
        json.dumps(
            {
                "status": "OK",
                "last_updated_aedt": result.get("last_updated_aedt"),
                "total_targets": result.get("summary", {}).get("total_targets", 0),
                "status_counts": result.get("summary", {}).get("status_counts", {}),
                "autonomous_execution_allowed": result.get("autonomous_execution_allowed"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

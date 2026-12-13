#!/usr/bin/env python3
"""Division 01 — 11-Factor Opportunity Scoring & Velocity Engine.

Fuses:
  1. validated_demand.json (`utilities`, `gsc_page_metrics`, `gsc_opportunities`)
  2. data/ledgers/market_signals.json (live-query pain, desire, pricing & momentum)
  3. data/ledgers/opportunity_seeds.json (optional manual seeds)

Outputs deterministic 11-factor scores, routing recommendations, score velocity deltas,
and strictly tagged epistemic provenance into `data/ledgers/opportunity_ledger.json`.
"""

from __future__ import annotations

import json
import math
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

AEDT = timezone(timedelta(hours=11))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from core.llm_router import parse_json_response, route_llm_call  # noqa: E402

VALIDATED_DEMAND_PATH = PROJECT_ROOT / "validated_demand.json"
MARKET_SIGNALS_PATH = PROJECT_ROOT / "data" / "ledgers" / "market_signals.json"
SEEDS_PATH = PROJECT_ROOT / "data" / "ledgers" / "opportunity_seeds.json"
LEDGER_PATH = PROJECT_ROOT / "data" / "ledgers" / "opportunity_ledger.json"

CRITERIA_WEIGHTS: dict[str, int] = {
    "demonstrated_demand": 18,
    "revenue_potential": 14,
    "automation_potential": 14,
    "operating_cost_efficiency": 10,
    "entry_barriers_advantage": 8,
    "initial_capital_efficiency": 8,
    "time_to_market": 8,
    "strategic_fit": 8,
    "competition_headroom": 5,
    "scalability": 4,
    "ownership_potential": 3,
}

BATCH_SIZE = 4
MAX_BATCHES_PER_RUN = 6


def now_aedt_iso() -> str:
    return datetime.now(AEDT).isoformat(timespec="seconds")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:80] or "unnamed-opportunity"


def _read_json_safe(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _clamp_10(value: float) -> float:
    return round(max(0.0, min(10.0, float(value))), 2)


def _extract_slug_from_url(url_or_path: str) -> tuple[str, str]:
    """Normalize URL like '.../tools/gumroad-price-optimizer/index.html' -> ('tools', 'gumroad-price-optimizer')."""
    raw = url_or_path.strip()
    if raw.startswith("http"):
        raw = urllib.parse.urlparse(raw).path
    if "/FMMediaEnterprises-Hub/" in raw:
        raw = "/" + raw.split("/FMMediaEnterprises-Hub/", 1)[1]
    raw = re.sub(r"/index\.html$", "/", raw, flags=re.IGNORECASE)
    parts = [p for p in raw.strip("/").split("/") if p]
    if len(parts) >= 2 and parts[0] in ("tools", "wiki"):
        return parts[0], parts[1]
    return "", ""


def _build_gsc_slug_lookup(vd: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    if not isinstance(vd, dict):
        return lookup

    raw_metrics = vd.get("gsc_page_metrics") or {}
    if isinstance(raw_metrics, dict):
        for url, metrics in raw_metrics.items():
            if not isinstance(metrics, dict):
                continue
            section, slug = _extract_slug_from_url(str(url))
            if not slug:
                continue
            clicks = int(metrics.get("clicks", 0) or 0)
            impr = int(metrics.get("impressions", 0) or 0)
            pos = float(metrics.get("position", 0.0) or 0.0)
            prev = lookup.get(slug)
            if prev is None or (impr + clicks * 10) > (prev["impressions"] + prev["clicks"] * 10):
                lookup[slug] = {
                    "section": section,
                    "clicks": clicks,
                    "impressions": impr,
                    "position": round(pos, 2),
                }
    return lookup


def _extract_candidates() -> list[dict[str, Any]]:
    candidates_by_slug: dict[str, dict[str, Any]] = {}

    vd = _read_json_safe(VALIDATED_DEMAND_PATH)
    gsc_by_slug = _build_gsc_slug_lookup(vd if isinstance(vd, dict) else None)

    vd_items: list[dict[str, Any]] = []
    if isinstance(vd, list):
        vd_items = [x for x in vd if isinstance(x, dict)]
    elif isinstance(vd, dict):
        for key in ("utilities", "gsc_opportunities", "opportunities", "validated_opportunities", "items"):
            val = vd.get(key)
            if isinstance(val, list) and val:
                vd_items.extend(x for x in val if isinstance(x, dict))

    for item in vd_items:
        title = str(
            item.get("title")
            or item.get("target_query")
            or item.get("keyword")
            or item.get("query")
            or item.get("name")
            or item.get("slug")
            or ""
        ).strip()
        if not title:
            continue
        slug = str(item.get("slug") or _slugify(title)).strip()
        gsc_hit = gsc_by_slug.get(slug, {})
        clicks = int(item.get("gsc_clicks", item.get("clicks_28d", gsc_hit.get("clicks", 0))) or 0)
        impr = int(item.get("gsc_impressions", item.get("impressions_28d", gsc_hit.get("impressions", 0))) or 0)
        pos = float(item.get("position", gsc_hit.get("position", 0.0)) or 0.0)
        ac_hits = int(item.get("autocomplete_count", len(item.get("autocomplete", []) or [])) or 0)
        if ac_hits == 0 and item.get("target_query"):
            ac_hits = 1
        proof_raw = item.get("marketplace_proof") or item.get("proof") or []
        proof_count = len(proof_raw) if isinstance(proof_raw, list) else int(bool(proof_raw))

        candidates_by_slug[slug] = {
            "slug": slug,
            "title": title,
            "target_query": str(item.get("target_query") or title),
            "source": "validated_demand.json",
            "category": str(item.get("archetype") or item.get("category") or "Programmatic Utility"),
            "bridge_offer": str(item.get("bridge_offer") or ""),
            "target_type": str(item.get("target_type") or "utility").lower(),
            "gsc_clicks_28d": clicks,
            "gsc_impressions_28d": impr,
            "gsc_position": pos,
            "autocomplete_hits": ac_hits,
            "marketplace_proof_count": proof_count,
            "raw_notes": str(item.get("meta_description") or item.get("description") or "").strip(),
            "buyer_intelligence": None,
            "momentum_delta": 0.0,
            "demand_epistemic_tier": "VERIFIED_API"
            if (clicks > 0 or impr > 0)
            else ("ESTIMATE" if (ac_hits > 0 or proof_count > 0) else "AI_HYPOTHESIS"),
        }

    for slug, gsc in gsc_by_slug.items():
        if slug not in candidates_by_slug and gsc.get("section") == "tools":
            title = " ".join(w.capitalize() for w in slug.split("-"))
            candidates_by_slug[slug] = {
                "slug": slug,
                "title": title,
                "target_query": slug.replace("-", " "),
                "source": "validated_demand.json:gsc_page_metrics",
                "category": "GSC Indexed Tool",
                "bridge_offer": "",
                "target_type": "utility",
                "gsc_clicks_28d": gsc["clicks"],
                "gsc_impressions_28d": gsc["impressions"],
                "gsc_position": gsc["position"],
                "autocomplete_hits": 0,
                "marketplace_proof_count": 0,
                "raw_notes": "",
                "buyer_intelligence": None,
                "momentum_delta": 0.0,
                "demand_epistemic_tier": "VERIFIED_API",
            }

    ms = _read_json_safe(MARKET_SIGNALS_PATH)
    if isinstance(ms, dict) and isinstance(ms.get("signals"), dict):
        for slug, sig in ms["signals"].items():
            if not isinstance(sig, dict):
                continue
            topic = str(sig.get("topic") or slug.replace("-", " ")).strip()
            existing = candidates_by_slug.get(slug, {})
            bi = sig.get("buyer_intelligence") if isinstance(sig.get("buyer_intelligence"), dict) else {}
            prices = sig.get("observed_prices") if isinstance(sig.get("observed_prices"), list) else []

            candidates_by_slug[slug] = {
                "slug": slug,
                "title": existing.get("title") or topic.title(),
                "target_query": existing.get("target_query") or topic,
                "source": (
                    f"{existing['source']}+market_signals.json"
                    if existing.get("source")
                    else "market_signals.json"
                ),
                "category": str(bi.get("core_human_desire") or existing.get("category") or "Live Market Signal"),
                "bridge_offer": existing.get("bridge_offer") or "",
                "target_type": existing.get("target_type") or ("product" if prices else "utility"),
                "gsc_clicks_28d": int(existing.get("gsc_clicks_28d", 0)),
                "gsc_impressions_28d": int(existing.get("gsc_impressions_28d", 0)),
                "gsc_position": float(existing.get("gsc_position", 0.0)),
                "autocomplete_hits": max(
                    int(existing.get("autocomplete_hits", 0)),
                    int(sig.get("autocomplete_count", 0) or 0),
                ),
                "marketplace_proof_count": max(
                    int(existing.get("marketplace_proof_count", 0)),
                    int(sig.get("marketplace_proof_count", 0) or 0),
                ),
                "observed_prices": prices,
                "raw_notes": existing.get("raw_notes")
                or "; ".join(str(x) for x in bi.get("buyer_pain_triggers", [])[:2] if x),
                "buyer_intelligence": bi,
                "momentum_delta": float(sig.get("momentum_delta", 0.0) or 0.0),
                "demand_epistemic_tier": (
                    "VERIFIED_API"
                    if int(existing.get("gsc_impressions_28d", 0)) > 0
                    else str(sig.get("signal_epistemic_tier") or "ESTIMATE")
                ),
            }

    seeds = _read_json_safe(SEEDS_PATH)
    seed_items: list[dict[str, Any]] = []
    if isinstance(seeds, list):
        seed_items = [x for x in seeds if isinstance(x, dict)]
    elif isinstance(seeds, dict) and isinstance(seeds.get("seeds"), list):
        seed_items = [x for x in seeds["seeds"] if isinstance(x, dict)]

    for item in seed_items:
        title = str(item.get("title") or item.get("name") or item.get("keyword") or "").strip()
        if not title:
            continue
        slug = str(item.get("slug") or _slugify(title)).strip()
        existing = candidates_by_slug.get(slug, {})
        candidates_by_slug[slug] = {
            "slug": slug,
            "title": title,
            "target_query": str(item.get("keyword") or existing.get("target_query") or title),
            "source": (
                f"{existing['source']}+opportunity_seeds.json"
                if existing.get("source")
                else "opportunity_seeds.json"
            ),
            "category": str(item.get("category") or existing.get("category") or "Digital Product"),
            "bridge_offer": str(item.get("bridge_offer") or existing.get("bridge_offer") or ""),
            "target_type": str(item.get("target_type") or existing.get("target_type") or "product").lower(),
            "gsc_clicks_28d": int(existing.get("gsc_clicks_28d", 0)),
            "gsc_impressions_28d": int(existing.get("gsc_impressions_28d", 0)),
            "gsc_position": float(existing.get("gsc_position", 0.0)),
            "autocomplete_hits": int(existing.get("autocomplete_hits", 0)),
            "marketplace_proof_count": int(existing.get("marketplace_proof_count", 0))
            + int(bool(item.get("seller_claim_revenue_aud"))),
            "observed_prices": existing.get("observed_prices")
            or ([float(item["price_aud"])] if item.get("price_aud") else []),
            "raw_notes": str(item.get("notes") or existing.get("raw_notes") or "").strip(),
            "buyer_intelligence": existing.get("buyer_intelligence"),
            "momentum_delta": float(existing.get("momentum_delta", 0.0)),
            "demand_epistemic_tier": existing.get("demand_epistemic_tier")
            or ("SELLER_CLAIM" if item.get("seller_claim_revenue_aud") else "AI_HYPOTHESIS"),
        }

    return list(candidates_by_slug.values())


def _deterministic_demand_score(cand: dict[str, Any]) -> tuple[float, str]:
    clicks = int(cand.get("gsc_clicks_28d", 0))
    impr = int(cand.get("gsc_impressions_28d", 0))
    ac_hits = int(cand.get("autocomplete_hits", 0))
    proof = int(cand.get("marketplace_proof_count", 0))

    if clicks > 0 or impr > 0:
        impr_pts = min(6.0, math.log10(impr + 1.0) * 2.4)
        click_pts = min(4.0, math.log10(clicks + 1.0) * 2.4)
        return _clamp_10(max(5.2, impr_pts + click_pts)), "VERIFIED_API"

    if ac_hits > 1 or proof > 0:
        score = 4.2 + min(2.8, ac_hits * 0.35) + min(2.0, proof * 0.45)
        return _clamp_10(score), "ESTIMATE"

    if ac_hits == 1:
        return 3.6, "ESTIMATE"

    return 3.0, "AI_HYPOTHESIS"


def _heuristic_factor_baseline(cand: dict[str, Any]) -> dict[str, dict[str, Any]]:
    demand_val, demand_tier = _deterministic_demand_score(cand)
    is_product = cand.get("target_type") in ("product", "gumroad", "micro-product", "saas")
    has_bridge = bool(cand.get("bridge_offer"))
    prices = cand.get("observed_prices") or []
    title_lower = cand["title"].lower()

    high_intent_terms = (
        "calculator",
        "analyzer",
        "scorecard",
        "audit",
        "tracker",
        "pricing",
        "profit",
        "optimizer",
        "diagnostic",
    )
    fit_bonus = 1.0 if any(t in title_lower for t in high_intent_terms) else 0.0
    price_bonus = 0.8 if prices else (0.4 if has_bridge else 0.0)

    return {
        "demonstrated_demand": {"score": demand_val, "epistemic_tier": demand_tier},
        "revenue_potential": {
            "score": _clamp_10((6.8 if is_product else 5.2) + price_bonus),
            "epistemic_tier": "SELLER_CLAIM" if prices else "ESTIMATE",
        },
        "automation_potential": {"score": 8.0 if not is_product else 7.0, "epistemic_tier": "ESTIMATE"},
        "operating_cost_efficiency": {"score": 9.2, "epistemic_tier": "ESTIMATE"},
        "entry_barriers_advantage": {"score": _clamp_10(5.5 + fit_bonus * 0.5), "epistemic_tier": "AI_HYPOTHESIS"},
        "initial_capital_efficiency": {"score": 9.2, "epistemic_tier": "ESTIMATE"},
        "time_to_market": {"score": 8.0 if not is_product else 6.4, "epistemic_tier": "ESTIMATE"},
        "strategic_fit": {"score": _clamp_10(6.4 + fit_bonus + (0.6 if has_bridge else 0.0)), "epistemic_tier": "ESTIMATE"},
        "competition_headroom": {"score": 5.6, "epistemic_tier": "AI_HYPOTHESIS"},
        "scalability": {"score": 7.4, "epistemic_tier": "AI_HYPOTHESIS"},
        "ownership_potential": {"score": 8.8, "epistemic_tier": "ESTIMATE"},
    }


def _normalize_llm_evaluations(parsed: Any, batch: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    batch_slugs = {c["slug"] for c in batch}
    title_to_slug = {c["title"].lower(): c["slug"] for c in batch}
    slugified_title_to_slug = {_slugify(c["title"]): c["slug"] for c in batch}

    raw_container: Any = parsed
    if isinstance(parsed, dict) and "evaluations" in parsed:
        raw_container = parsed["evaluations"]

    normalized: dict[str, dict[str, Any]] = {}

    if isinstance(raw_container, dict):
        for k, v in raw_container.items():
            if not isinstance(v, dict):
                continue
            key_str = str(k).strip()
            target_slug = None
            if key_str in batch_slugs:
                target_slug = key_str
            elif key_str.lower() in title_to_slug:
                target_slug = title_to_slug[key_str.lower()]
            elif _slugify(key_str) in slugified_title_to_slug:
                target_slug = slugified_title_to_slug[_slugify(key_str)]
            elif _slugify(key_str) in batch_slugs:
                target_slug = _slugify(key_str)
            if target_slug:
                normalized[target_slug] = v
    elif isinstance(raw_container, list):
        for item in raw_container:
            if not isinstance(item, dict):
                continue
            cand_key = str(item.get("slug") or item.get("title") or "").strip()
            target_slug = None
            if cand_key in batch_slugs:
                target_slug = cand_key
            elif cand_key.lower() in title_to_slug:
                target_slug = title_to_slug[cand_key.lower()]
            elif _slugify(cand_key) in batch_slugs:
                target_slug = _slugify(cand_key)
            if target_slug:
                normalized[target_slug] = item

    return normalized


def _enrich_batch_with_llm(batch: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    compact_inputs = [
        {
            "slug": c["slug"],
            "title": c["title"],
            "category": c["category"],
            "bridge_offer": c["bridge_offer"],
            "target_type": c["target_type"],
            "gsc_impressions_28d": c["gsc_impressions_28d"],
            "gsc_clicks_28d": c["gsc_clicks_28d"],
            "autocomplete_hits": c["autocomplete_hits"],
            "observed_prices": c.get("observed_prices", []),
            "notes": c["raw_notes"][:160],
        }
        for c in batch
    ]

    system_prompt = (
        "You are a quantitative venture & digital-asset underwriter for FMMediaEnterprises-Hub. "
        "Differentiate scores realistically across candidates (do not assign identical flat scores). "
        "Never fabricate verified traffic. Respond with compact, valid JSON only."
    )
    user_prompt = (
        "Return strict JSON with top-level key 'evaluations' mapping each exact slug -> object with:\n"
        "- scores: {revenue_potential, automation_potential, entry_barriers_advantage, time_to_market, "
        "strategic_fit, competition_headroom, scalability, ownership_potential} (0-10 floats, realistic spread)\n"
        "- principal_risks: list of 2 concise specific risk strings\n"
        "- revenue_scenarios: {bear_monthly_aud: number, base_monthly_aud: number, bull_monthly_aud: number}\n"
        "- recommended_next_action: 1 concise specific sentence\n"
        "- product_or_utility_fit: 'utility' or 'product'\n\n"
        f"Candidates:\n{json.dumps(compact_inputs, ensure_ascii=False)}"
    )

    last_err: Exception | None = None
    for tier in ("gemini", "groq"):
        try:
            resp = route_llm_call(
                task_name="opportunity_scorer_batch",
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                preferred_tier=tier,
                json_mode=True,
                temperature=0.25,
                max_tokens=4096,
            )
            parsed = parse_json_response(resp["text"])
            mapped = _normalize_llm_evaluations(parsed, batch)
            if mapped:
                return mapped
            raise ValueError(f"Parsed JSON from {tier} contained 0 matching candidate slugs")
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Batch enrichment tier '{tier}' failed: {exc}")

    raise RuntimeError(f"All enrichment attempts failed: {last_err}")


def _determine_routing(score: float, factors: dict[str, dict[str, Any]], fit: str) -> str:
    if score < 55.0:
        return "REJECT"
    cap_eff = float(factors["initial_capital_efficiency"]["score"])
    op_eff = float(factors["operating_cost_efficiency"]["score"])
    rev_pot = float(factors["revenue_potential"]["score"])

    if score >= 75.0 and (fit == "product" or rev_pot >= 7.8):
        return "HUMAN_REVIEW_PRODUCT"
    if score >= 72.0 and cap_eff >= 8.0 and op_eff >= 8.0 and fit != "product":
        return "AUTO_BUILD_UTILITY"
    if score >= 75.0:
        return "HUMAN_REVIEW_PRODUCT"
    return "WATCHLIST"


def score_opportunities() -> dict[str, Any]:
    existing_ledger = _read_json_safe(LEDGER_PATH)
    prev_by_slug: dict[str, dict[str, Any]] = {}
    if isinstance(existing_ledger, dict):
        for rec in existing_ledger.get("opportunities", []):
            if isinstance(rec, dict) and rec.get("slug"):
                prev_by_slug[str(rec["slug"])] = rec

    candidates = _extract_candidates()
    candidates.sort(
        key=lambda c: (
            -(c["gsc_clicks_28d"] * 25 + c["gsc_impressions_28d"] * 5),
            -(1 if c.get("buyer_intelligence") else 0),
            -(1 if "opportunity_seeds.json" in c["source"] else 0),
            -c["autocomplete_hits"],
            c["slug"],
        )
    )

    llm_enrichments: dict[str, dict[str, Any]] = {}
    llm_used = False
    consecutive_failures = 0
    max_to_enrich = min(len(candidates), BATCH_SIZE * MAX_BATCHES_PER_RUN)

    for idx in range(0, max_to_enrich, BATCH_SIZE):
        batch = candidates[idx : idx + BATCH_SIZE]
        if not batch:
            break
        try:
            batch_res = _enrich_batch_with_llm(batch)
            if batch_res:
                llm_enrichments.update(batch_res)
                llm_used = True
                consecutive_failures = 0
        except Exception as exc:
            consecutive_failures += 1
            print(f"[WARN] Skipping LLM batch {idx // BATCH_SIZE + 1}: {exc}")
            if consecutive_failures >= 2:
                break

    now_iso = now_aedt_iso()
    scored_records: list[dict[str, Any]] = []

    for cand in candidates:
        slug = cand["slug"]
        factors = _heuristic_factor_baseline(cand)
        ai_data = llm_enrichments.get(slug) if isinstance(llm_enrichments.get(slug), dict) else {}

        ai_scores = ai_data.get("scores") if isinstance(ai_data.get("scores"), dict) else {}
        for key in (
            "revenue_potential",
            "automation_potential",
            "entry_barriers_advantage",
            "time_to_market",
            "strategic_fit",
            "competition_headroom",
            "scalability",
            "ownership_potential",
        ):
            if key in ai_scores:
                try:
                    factors[key] = {
                        "score": _clamp_10(float(ai_scores[key])),
                        "epistemic_tier": "AI_HYPOTHESIS",
                    }
                except (TypeError, ValueError):
                    pass

        weighted_total = 0.0
        for crit, weight in CRITERIA_WEIGHTS.items():
            s = float(factors[crit]["score"])
            weighted_total += (s / 10.0) * weight
        opportunity_score = round(weighted_total, 2)

        fit = str(ai_data.get("product_or_utility_fit") or cand["target_type"]).lower()
        if fit not in ("utility", "product"):
            fit = "product" if cand["target_type"] in ("product", "gumroad") else "utility"

        routing = _determine_routing(opportunity_score, factors, fit)

        raw_risks = ai_data.get("principal_risks")
        risks = [str(r).strip() for r in raw_risks if r is not None and str(r).strip()] if isinstance(raw_risks, list) else []
        if not risks:
            risks = [
                "Organic demand validation pending higher Search Console impression volume.",
                "Conversion relies on clear bridge-offer alignment and internal cluster linking.",
            ]

        scenarios = ai_data.get("revenue_scenarios")
        if not isinstance(scenarios, dict):
            base_rev = 55.0 if fit == "utility" else 220.0
            scenarios = {
                "bear_monthly_aud": round(base_rev * 0.25, 2),
                "base_monthly_aud": round(base_rev, 2),
                "bull_monthly_aud": round(base_rev * 3.5, 2),
            }

        next_action = str(
            ai_data.get("recommended_next_action")
            or (
                f"Approve '{slug}' for programmatic utility/wiki deployment via matrix_compiler.py."
                if routing == "AUTO_BUILD_UTILITY"
                else (
                    f"Prepare human-review digital product brief for '{cand['title']}'."
                    if routing == "HUMAN_REVIEW_PRODUCT"
                    else f"Track search impressions & Reddit pain velocity for '{cand['title']}'."
                )
            )
        )

        prev = prev_by_slug.get(slug, {})
        first_seen = str(prev.get("first_seen_aedt") or now_iso)
        prev_score = prev.get("opportunity_score")
        score_delta = round(opportunity_score - float(prev_score), 2) if prev_score is not None else 0.0
        score_history = list(prev.get("score_history", []))
        score_history.append({"scored_at_aedt": now_iso, "opportunity_score": opportunity_score})

        record_tier = (
            "VERIFIED_API"
            if factors["demonstrated_demand"]["epistemic_tier"] == "VERIFIED_API"
            else ("ESTIMATE" if (cand["autocomplete_hits"] > 0 or cand.get("observed_prices")) else "AI_HYPOTHESIS")
        )

        scored_records.append(
            {
                "slug": slug,
                "title": cand["title"],
                "category": cand["category"],
                "bridge_offer": cand.get("bridge_offer", ""),
                "source": cand["source"],
                "fit_classification": fit,
                "opportunity_score": opportunity_score,
                "score_delta": score_delta,
                "first_seen_aedt": first_seen,
                "scored_at_aedt": now_iso,
                "score_history": score_history[-14:],
                "routing_recommendation": routing,
                "epistemic_tier": record_tier,
                "telemetry": {
                    "gsc_impressions_28d": cand["gsc_impressions_28d"],
                    "gsc_clicks_28d": cand["gsc_clicks_28d"],
                    "gsc_position": cand.get("gsc_position", 0.0),
                    "autocomplete_hits": cand["autocomplete_hits"],
                    "marketplace_proof_count": cand["marketplace_proof_count"],
                    "momentum_delta": cand.get("momentum_delta", 0.0),
                    "epistemic_tier": cand["demand_epistemic_tier"],
                },
                "buyer_intelligence": cand.get("buyer_intelligence"),
                "criteria_breakdown": {
                    crit: {
                        "weight_pct": CRITERIA_WEIGHTS[crit],
                        "score": factors[crit]["score"],
                        "weighted_points": round((factors[crit]["score"] / 10.0) * CRITERIA_WEIGHTS[crit], 2),
                        "epistemic_tier": factors[crit]["epistemic_tier"],
                    }
                    for crit in CRITERIA_WEIGHTS
                },
                "qualitative_analysis": {
                    "principal_risks": risks[:4],
                    "revenue_scenarios": {
                        "bear_monthly_aud": float(scenarios.get("bear_monthly_aud") or 0.0),
                        "base_monthly_aud": float(scenarios.get("base_monthly_aud") or 0.0),
                        "bull_monthly_aud": float(scenarios.get("bull_monthly_aud") or 0.0),
                        "epistemic_tier": "AI_HYPOTHESIS",
                    },
                    "recommended_next_action": next_action,
                    "epistemic_tier": "AI_HYPOTHESIS",
                },
            }
        )

    scored_records.sort(key=lambda r: (-r["opportunity_score"], -r["telemetry"]["gsc_impressions_28d"], r["slug"]))

    routing_counts = {
        "AUTO_BUILD_UTILITY": sum(1 for r in scored_records if r["routing_recommendation"] == "AUTO_BUILD_UTILITY"),
        "HUMAN_REVIEW_PRODUCT": sum(1 for r in scored_records if r["routing_recommendation"] == "HUMAN_REVIEW_PRODUCT"),
        "WATCHLIST": sum(1 for r in scored_records if r["routing_recommendation"] == "WATCHLIST"),
        "REJECT": sum(1 for r in scored_records if r["routing_recommendation"] == "REJECT"),
    }

    ledger = {
        "schema_version": "1.0",
        "division": "01_INTELLIGENCE",
        "timezone": "AEDT (UTC+11)",
        "generated_at_aedt": now_iso,
        "llm_enriched": llm_used,
        "criteria_weights": CRITERIA_WEIGHTS,
        "summary": {
            "total_evaluated": len(scored_records),
            "top_opportunity_score": scored_records[0]["opportunity_score"] if scored_records else 0.0,
            "top_opportunity_title": scored_records[0]["title"] if scored_records else None,
            "routing_counts": routing_counts,
        },
        "opportunities": scored_records,
    }

    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return ledger


if __name__ == "__main__":
    out = score_opportunities()
    print(json.dumps(out["summary"], indent=2))

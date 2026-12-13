#!/usr/bin/env python3
"""Division 01 — Live-Query Web Intelligence Collector.

Relocated from root research_engine.py into scripts/intelligence/ and upgraded to treat
the live web as structured database tables:
  1. Search Demand & Long-Tail Intent (Multi-backend DDGS + Google Autocomplete)
  2. Buyer Psychology / Pain Triggers (DDGS Reddit + Reddit JSON + HN Algolia fallback)
  3. Commercial Reality / Pricing Proof (Marketplace & Gumroad price signals)
  4. Schema-on-Read Extraction (via core/llm_router.py -> desire, pain, pricing, gaps)

Preserves 100% backward compatibility with root `seed_topics.txt` and
`ResearchFactory/latest_research.md` for downstream publishing engines, while writing
longitudinal time-series signals to `data/ledgers/market_signals.json`.
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

AEDT = timezone(timedelta(hours=11))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from core.llm_router import parse_json_response, route_llm_call  # noqa: E402

SIGNALS_LEDGER_PATH = PROJECT_ROOT / "data" / "ledgers" / "market_signals.json"
RESEARCH_DIR = PROJECT_ROOT / "ResearchFactory"
DEFAULT_SEED_FILE = PROJECT_ROOT / "seed_topics.txt"

DEFAULT_SEEDS = [
    "paralyzed by choice productivity tools",
    "fear of failure starting side business 2026",
    "income control vs effort disconnect",
    "overwhelmed by too many productivity systems",
    "overthinking project launch perfectionism",
    "feeling stuck in career low agency",
]

PRICE_PATTERN = re.compile(r"(?:US\$|AU\$|\$)\s?(\d{1,4}(?:\.\d{1,2})?)", re.IGNORECASE)
DDGS_BACKENDS = ("auto", "bing", "brave", "yahoo", "mojeek", "duckduckgo")


def now_aedt() -> datetime:
    return datetime.now(AEDT)


def now_aedt_iso() -> str:
    return now_aedt().isoformat(timespec="seconds")


def slugify_topic(topic: str) -> str:
    """Create a clean underscore slug matching legacy ResearchFactory filenames."""
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", topic.strip().lower())
    return clean.strip("_") or "research_topic"


def hyphen_slug(topic: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", topic.strip().lower())
    return clean.strip("-")[:80] or "research-topic"


def _clean_str_list(val: Any) -> list[str]:
    if not isinstance(val, list):
        if isinstance(val, str) and val.strip():
            return [val.strip()]
        return []
    cleaned: list[str] = []
    for item in val:
        if item is None:
            continue
        text = str(item).strip()
        if text and text.lower() not in ("none", "null", "n/a"):
            cleaned.append(text)
    return cleaned


def _resolve_seed_path(seed_file: str | Path) -> Path:
    p = Path(seed_file)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p


def get_random_seed(seed_file: str | Path = "seed_topics.txt") -> str:
    """Ensure seed_topics.txt exists at project root, read it, and return 1 random topic."""
    seed_path = _resolve_seed_path(seed_file)
    if not seed_path.exists():
        print(f"[INFO] '{seed_path}' not found. Creating default seed file...")
        seed_path.write_text("\n".join(DEFAULT_SEEDS) + "\n", encoding="utf-8")
        seeds = list(DEFAULT_SEEDS)
    else:
        seeds = [
            line.strip()
            for line in seed_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        if not seeds:
            print(f"[WARN] '{seed_path}' was empty. Populating defaults...")
            seed_path.write_text("\n".join(DEFAULT_SEEDS) + "\n", encoding="utf-8")
            seeds = list(DEFAULT_SEEDS)

    selected = random.choice(seeds)
    print(f"[SUCCESS] Selected Random Seed Topic: '{selected}'")
    return selected


def fetch_autocomplete_suggestions(query: str, timeout: int = 10) -> list[str]:
    """Query Google Autocomplete suggest endpoint for live long-tail search intent."""
    suggestions: list[str] = []
    seen: set[str] = set()

    queries = [query, f"{query} reddit", f"{query} template"]
    for q in queries:
        url = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode(
            {"client": "firefox", "q": q}
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; SovereignIntel/1.0)"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list):
                for item in payload[1]:
                    s = str(item).strip()
                    if s and s.lower() not in seen:
                        seen.add(s.lower())
                        suggestions.append(s)
        except Exception:
            continue
    return suggestions[:15]


def _ddgs_text_resilient(query: str, max_results: int = 5) -> list[dict[str, Any]]:
    """Run DDGS text search across single backends to avoid ddgs multi-backend race failures."""
    if DDGS is None:
        return []

    last_err: Exception | None = None
    for idx, backend in enumerate(DDGS_BACKENDS):
        try:
            with DDGS() as ddgs:
                try:
                    hits = list(ddgs.text(query, max_results=max_results, backend=backend))
                except TypeError:
                    hits = list(ddgs.text(query, max_results=max_results))
                if hits:
                    return hits
        except Exception as exc:
            last_err = exc
        if idx < len(DDGS_BACKENDS) - 1:
            time.sleep(0.6)

    if last_err:
        print(f"[WARN] DDGS backends exhausted for '{query[:60]}': {last_err}")
    return []


def _fetch_reddit_json_fallback(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Direct Reddit search JSON fallback when SERP metasearch returns empty."""
    url = "https://www.reddit.com/search.json?" + urllib.parse.urlencode(
        {"q": query, "limit": limit, "sort": "relevance", "t": "year"}
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SovereignIntelBot/1.0 (+https://github.com/samsivaji1297-byte)"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        children = data.get("data", {}).get("children", [])
        results: list[dict[str, Any]] = []
        for child in children[:limit]:
            post = child.get("data", {})
            title = str(post.get("title") or "").strip()
            permalink = str(post.get("permalink") or "").strip()
            selftext = str(post.get("selftext") or "").strip().replace("\n", " ")
            if title:
                results.append(
                    {
                        "title": title,
                        "href": f"https://www.reddit.com{permalink}" if permalink else "",
                        "body": selftext[:320] or f"r/{post.get('subreddit', 'reddit')} discussion",
                    }
                )
        return results
    except Exception:
        return []


def _fetch_hn_algolia_fallback(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Free, zero-auth Hacker News Algolia API fallback for discussion/tool signals."""
    url = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
        {"query": query, "tags": "story", "hitsPerPage": limit}
    )
    req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        results: list[dict[str, Any]] = []
        for hit in data.get("hits", [])[:limit]:
            title = str(hit.get("title") or "").strip()
            href = str(hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}")
            if title:
                results.append(
                    {
                        "title": title,
                        "href": href,
                        "body": f"HN points={hit.get('points', 0)}, comments={hit.get('num_comments', 0)}",
                    }
                )
        return results
    except Exception:
        return []


def _extract_price_mentions(items: list[dict[str, Any]]) -> list[float]:
    prices: list[float] = []
    for item in items:
        blob = f"{item.get('title', '')} {item.get('body', item.get('snippet', ''))}"
        for match in PRICE_PATTERN.findall(blob):
            try:
                val = float(match)
                if 1.0 <= val <= 5000.0:
                    prices.append(round(val, 2))
            except ValueError:
                continue
    return sorted(set(prices))


def _infer_desire_heuristic(topic: str, context_blob: str) -> str:
    text = f"{topic} {context_blob}".lower()
    if any(w in text for w in ("income", "money", "profit", "pricing", "revenue", "side business", "sales")):
        return "WEALTH_MONEY"
    if any(w in text for w in ("status", "authority", "recognition", "career", "agency", "respect")):
        return "STATUS_AGENCY"
    if any(w in text for w in ("automation", "workflow", "90 minute", "system", "compression", "fast", "template")):
        return "LEVERAGE_SPEED"
    if any(w in text for w in ("overwhelmed", "paralyzed", "fear", "overthinking", "burnout", "stuck")):
        return "PAIN_ESCAPE"
    return "CONTROL_AGENCY"


def _synthesize_buyer_intelligence(
    topic: str,
    autocomplete: list[str],
    web_results: list[dict[str, Any]],
    forum_results: list[dict[str, Any]],
    market_results: list[dict[str, Any]],
    extracted_prices: list[float],
) -> dict[str, Any]:
    """Use llm_router (Groq primary for fast JSON extraction) with sanitized deterministic fallback."""
    has_live_context = bool(autocomplete or web_results or forum_results or market_results)

    if has_live_context:
        compact_context = {
            "topic": topic,
            "autocomplete_queries": autocomplete[:8],
            "web_serp": [
                {"title": r.get("title", ""), "snippet": str(r.get("body", ""))[:180]}
                for r in web_results[:4]
            ],
            "reddit_pain_threads": [
                {"title": r.get("title", ""), "snippet": str(r.get("body", ""))[:220]}
                for r in forum_results[:5]
            ],
            "marketplace_offers": [
                {"title": r.get("title", ""), "href": r.get("href", ""), "snippet": str(r.get("body", ""))[:180]}
                for r in market_results[:5]
            ],
            "observed_price_mentions": extracted_prices[:10],
        }

        system_prompt = (
            "You are a Market & Buyer-Psychology Analyst. Convert live web, Reddit, and marketplace "
            "snippets into strict JSON buyer intelligence. Ground pain triggers and prices in the "
            "supplied context; always return non-null string lists."
        )
        user_prompt = (
            "Extract structured JSON with exact keys:\n"
            "- core_human_desire: one of ['STATUS_AGENCY', 'WEALTH_MONEY', 'LEVERAGE_SPEED', 'PAIN_ESCAPE', 'CONTROL_AGENCY']\n"
            "- buyer_pain_triggers: list of 3 concise non-empty strings explaining WHY buyers are frustrated or buying\n"
            "- exact_buyer_language: list of 3 short non-empty phrases from the context\n"
            "- competitor_flaws_and_gaps: list of 2 concise non-empty gaps in existing tools/offers\n"
            "- price_band: {min_observed: number|null, max_observed: number|null, suggested_anchor_aud: number, rationale: string}\n"
            "- suggested_angles: list of 2 actionable non-empty tool or digital-product concepts\n\n"
            f"Live Context:\n{json.dumps(compact_context, ensure_ascii=False)}"
        )

        try:
            resp = route_llm_call(
                task_name="research_live_query_extract",
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                preferred_tier="groq",
                json_mode=True,
                temperature=0.2,
                max_tokens=1100,
            )
            parsed = parse_json_response(resp["text"])
            if isinstance(parsed, dict):
                price_band = parsed.get("price_band")
                if not isinstance(price_band, dict):
                    price_band = {}
                return {
                    "core_human_desire": str(
                        parsed.get("core_human_desire") or _infer_desire_heuristic(topic, "")
                    ),
                    "buyer_pain_triggers": _clean_str_list(parsed.get("buyer_pain_triggers"))
                    or [f"Friction and unmet demand around {topic}"],
                    "exact_buyer_language": _clean_str_list(parsed.get("exact_buyer_language"))
                    or autocomplete[:3]
                    or [topic],
                    "competitor_flaws_and_gaps": _clean_str_list(parsed.get("competitor_flaws_and_gaps"))
                    or ["Existing solutions are fragmented and lack clear execution steps."],
                    "price_band": {
                        "min_observed": price_band.get("min_observed"),
                        "max_observed": price_band.get("max_observed"),
                        "suggested_anchor_aud": float(price_band.get("suggested_anchor_aud") or 29.0),
                        "rationale": str(price_band.get("rationale") or "Synthesized from live context"),
                    },
                    "suggested_angles": _clean_str_list(parsed.get("suggested_angles"))
                    or [f"{topic.title()} Interactive Diagnostic"],
                    "epistemic_tier": "AI_HYPOTHESIS",
                    "extractor_provider": resp.get("provider"),
                }
        except Exception:
            pass

    combined_text = " ".join(
        f"{r.get('title', '')} {r.get('body', '')}" for r in (forum_results + market_results)
    )
    min_p = min(extracted_prices) if extracted_prices else None
    max_p = max(extracted_prices) if extracted_prices else None
    anchor = round(sum(extracted_prices) / len(extracted_prices), 2) if extracted_prices else 29.0

    fallback_triggers = _clean_str_list([r.get("title") for r in forum_results[:3]]) or [
        f"Friction and decision paralysis around {topic}"
    ]

    return {
        "core_human_desire": _infer_desire_heuristic(topic, combined_text),
        "buyer_pain_triggers": fallback_triggers,
        "exact_buyer_language": _clean_str_list(autocomplete[:3]) or [topic],
        "competitor_flaws_and_gaps": [
            "Existing tools add complexity instead of a 1-step operational protocol."
        ],
        "price_band": {
            "min_observed": min_p,
            "max_observed": max_p,
            "suggested_anchor_aud": anchor,
            "rationale": "Derived from live marketplace price mentions"
            if extracted_prices
            else "Baseline micro-product anchor (no live price tag extracted)",
        },
        "suggested_angles": [
            f"{topic.title()} Interactive Diagnostic",
            f"{topic.title()} Execution Protocol",
        ],
        "epistemic_tier": "ESTIMATE" if extracted_prices else "AI_HYPOTHESIS",
        "extractor_provider": "deterministic_fallback",
    }


def _load_signals_ledger() -> dict[str, Any]:
    if SIGNALS_LEDGER_PATH.exists():
        try:
            data = json.loads(SIGNALS_LEDGER_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("signals"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {
        "schema_version": "1.0",
        "division": "01_INTELLIGENCE",
        "timezone": "AEDT (UTC+11)",
        "updated_at_aedt": now_aedt_iso(),
        "total_signals": 0,
        "signals": {},
    }


def _update_signals_ledger(signal_record: dict[str, Any]) -> dict[str, Any]:
    ledger = _load_signals_ledger()
    slug = signal_record["slug"]
    prev = ledger["signals"].get(slug)

    if isinstance(prev, dict):
        first_seen = prev.get("first_seen_aedt") or signal_record["last_verified_aedt"]
        obs_count = int(prev.get("observation_count", 1)) + 1
        prev_strength = float(prev.get("signal_strength", signal_record["signal_strength"]))
        momentum_delta = round(signal_record["signal_strength"] - prev_strength, 2)
        history = list(prev.get("history", []))
    else:
        first_seen = signal_record["last_verified_aedt"]
        obs_count = 1
        momentum_delta = 0.0
        history = []

    history.append(
        {
            "timestamp_aedt": signal_record["last_verified_aedt"],
            "signal_strength": signal_record["signal_strength"],
            "autocomplete_count": signal_record["autocomplete_count"],
            "marketplace_proof_count": signal_record["marketplace_proof_count"],
        }
    )

    signal_record["first_seen_aedt"] = first_seen
    signal_record["observation_count"] = obs_count
    signal_record["momentum_delta"] = momentum_delta
    signal_record["history"] = history[-20:]

    ledger["signals"][slug] = signal_record
    ledger["total_signals"] = len(ledger["signals"])
    ledger["updated_at_aedt"] = now_aedt_iso()

    SIGNALS_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    SIGNALS_LEDGER_PATH.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return signal_record


def run_seo_research(topic: str | None = None) -> dict[str, Any]:
    """Run multi-table live-query market collection for a topic and update ledgers + markdown."""
    if not topic:
        topic = get_random_seed()

    clean_topic = topic.replace('"', "").strip()
    print(f"[INFO] Running live-query intelligence harvest for: '{clean_topic}'")

    autocomplete = fetch_autocomplete_suggestions(clean_topic)

    print("[*] Querying Intent Table (General Web SERP)...")
    web_results = _ddgs_text_resilient(clean_topic, max_results=5)
    if not web_results:
        web_results = _fetch_hn_algolia_fallback(clean_topic, limit=5)

    print("[*] Querying Psychology/Pain Table (Reddit Friction)...")
    pain_query = (
        f'{clean_topic} site:reddit.com '
        '("struggling" OR "overwhelmed" OR "waste of money" OR "wish" OR "help")'
    )
    forum_results = _ddgs_text_resilient(pain_query, max_results=5)
    if not forum_results:
        forum_results = _ddgs_text_resilient(f"{clean_topic} site:reddit.com", max_results=5)
    if not forum_results:
        forum_results = _fetch_reddit_json_fallback(clean_topic, limit=5)

    print("[*] Querying Transaction/Pricing Table (Marketplace Proof)...")
    market_query = (
        f'{clean_topic} (site:gumroad.com OR "template" OR "tracker" OR "system" OR "$")'
    )
    market_results = _ddgs_text_resilient(market_query, max_results=5)
    if not market_results:
        market_results = _ddgs_text_resilient(f"{clean_topic} template OR toolkit OR course", max_results=5)

    extracted_prices = _extract_price_mentions(market_results + web_results)
    buyer_intel = _synthesize_buyer_intelligence(
        topic=clean_topic,
        autocomplete=autocomplete,
        web_results=web_results,
        forum_results=forum_results,
        market_results=market_results,
        extracted_prices=extracted_prices,
    )

    signal_strength = round(
        min(
            10.0,
            2.5
            + min(3.0, len(autocomplete) * 0.25)
            + min(2.0, len(forum_results) * 0.4)
            + min(1.5, len(market_results) * 0.3)
            + (1.0 if extracted_prices else 0.0),
        ),
        2,
    )

    h_slug = hyphen_slug(clean_topic)
    aedt_now = now_aedt()
    aedt_iso = aedt_now.isoformat(timespec="seconds")

    signal_record = {
        "slug": h_slug,
        "topic": clean_topic,
        "last_verified_aedt": aedt_iso,
        "autocomplete_count": len(autocomplete),
        "autocomplete_queries": autocomplete,
        "web_result_count": len(web_results),
        "forum_result_count": len(forum_results),
        "marketplace_proof_count": len(market_results),
        "observed_prices": extracted_prices,
        "pricing_epistemic_tier": "SELLER_CLAIM" if extracted_prices else "ESTIMATE",
        "signal_strength": signal_strength,
        "signal_epistemic_tier": "ESTIMATE" if (autocomplete or web_results or forum_results) else "AI_HYPOTHESIS",
        "buyer_intelligence": buyer_intel,
        "sample_sources": {
            "web": [str(r.get("href") or "") for r in web_results[:3] if r.get("href")],
            "reddit": [str(r.get("href") or "") for r in forum_results[:3] if r.get("href")],
            "marketplace": [str(r.get("href") or "") for r in market_results[:3] if r.get("href")],
        },
    }
    persisted = _update_signals_ledger(signal_record)

    utc_now = datetime.now(timezone.utc)
    timestamp_str = f"{aedt_now.strftime('%Y-%m-%d %H:%M:%S AEDT')} ({utc_now.strftime('%H:%M:%S UTC')})"

    pain_list = _clean_str_list(buyer_intel.get("buyer_pain_triggers"))
    lang_list = _clean_str_list(buyer_intel.get("exact_buyer_language"))
    gaps_list = _clean_str_list(buyer_intel.get("competitor_flaws_and_gaps"))
    anchor_aud = (buyer_intel.get("price_band") or {}).get("suggested_anchor_aud", 29.0)

    md_lines = [
        f"# SEO & Market Intelligence Signal: {clean_topic}",
        f"**Generated:** {timestamp_str}",
        "**Engine:** Project Sovereign Live-Query Collector (Web + Autocomplete + Reddit Pain + Marketplace)",
        f"**Core Human Desire:** {buyer_intel.get('core_human_desire', 'CONTROL_AGENCY')}",
        f"**Signal Strength:** {signal_strength}/10 (Obs #{persisted['observation_count']}, Delta {persisted['momentum_delta']:+.2f})",
        "---",
        "",
        "## 0. Structured Buyer Intelligence (Schema-on-Read)",
        f"- **Pain Triggers:** {'; '.join(pain_list) or 'Pending signal validation'}",
        f"- **Exact Buyer Language:** {'; '.join(lang_list) or clean_topic}",
        f"- **Competitor Gaps:** {'; '.join(gaps_list) or 'Pending competitor analysis'}",
        f"- **Observed Prices:** {extracted_prices or 'None extracted'} | **Anchor:** ${anchor_aud} AUD",
        "",
        "## 1. Web SERP Articles & Insights",
        "",
    ]

    if web_results:
        for idx, item in enumerate(web_results, start=1):
            md_lines.extend(
                [
                    f"### {idx}. {item.get('title', 'No Title')}",
                    f"- **URL:** {item.get('href', item.get('url', 'N/A'))}",
                    f"- **Snippet:** {item.get('body', item.get('snippet', 'No Snippet'))}",
                    "",
                ]
            )
    else:
        md_lines.append("> No web SERP results captured.\n")

    md_lines.extend(["---", "## 2. Reddit Community Friction Signals", ""])
    if forum_results:
        for idx, item in enumerate(forum_results, start=1):
            md_lines.extend(
                [
                    f"### {idx}. {item.get('title', 'No Title')}",
                    f"- **URL:** {item.get('href', item.get('url', 'N/A'))}",
                    f"- **Snippet:** {item.get('body', item.get('snippet', 'No Snippet'))}",
                    "",
                ]
            )
    else:
        md_lines.append("> No Reddit community results captured.\n")

    md_lines.extend(["---", "## 3. Commercial & Marketplace Signals", ""])
    if market_results:
        for idx, item in enumerate(market_results, start=1):
            md_lines.extend(
                [
                    f"### {idx}. {item.get('title', 'No Title')}",
                    f"- **URL:** {item.get('href', item.get('url', 'N/A'))}",
                    f"- **Snippet:** {item.get('body', item.get('snippet', 'No Snippet'))}",
                    "",
                ]
            )
    else:
        md_lines.append("> No marketplace results captured.\n")

    md_lines.extend(["---", "## Raw Intelligence Context", "```text", "=== AUTOCOMPLETE ==="])
    md_lines.extend(autocomplete or ["(none)"])
    md_lines.append("\n=== GENERAL WEB CONTEXT ===")
    for item in web_results:
        md_lines.append(f"Title: {item.get('title', '')}\nURL: {item.get('href', '')}\nBody: {item.get('body', '')}\n")
    md_lines.append("=== REDDIT FRICTION CONTEXT ===")
    for item in forum_results:
        md_lines.append(f"Title: {item.get('title', '')}\nURL: {item.get('href', '')}\nBody: {item.get('body', '')}\n")
    md_lines.append("```")

    markdown_content = "\n".join(md_lines)

    RESEARCH_DIR.mkdir(parents=True, exist_ok=True)
    datetime_prefix = utc_now.strftime("%Y-%m-%d_%H%M%S")
    filename = f"{datetime_prefix}_{slugify_topic(clean_topic)}.md"
    filepath = RESEARCH_DIR / filename
    latest_filepath = RESEARCH_DIR / "latest_research.md"

    filepath.write_text(markdown_content, encoding="utf-8")
    latest_filepath.write_text(markdown_content, encoding="utf-8")

    print(f"[SUCCESS] Historical research saved to '{filepath}'")
    print(f"[SUCCESS] Downstream pointer updated at '{latest_filepath}'")
    print(f"[SUCCESS] Market signals ledger updated at '{SIGNALS_LEDGER_PATH}'")
    return persisted


if __name__ == "__main__":
    cli_topic = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else ""
    env_topic = os.getenv("RESEARCH_TOPIC", "").strip()
    explicit_topic = cli_topic or env_topic

    if explicit_topic:
        run_seo_research(explicit_topic)
    else:
        batch_count = max(1, min(5, int(os.getenv("RESEARCH_BATCH_SIZE", "1") or "1")))
        for _ in range(batch_count):
            run_seo_research(None)

#!/usr/bin/env python3
"""Division 04 — Asset Ownership Engine.

Auto-discovers and reconciles all owned digital assets into data/ledgers/asset_portfolio.json:
  1. Programmatic Utilities (/tools/*/index.html + tools/registry.json)
  2. Canonical Knowledge Pages (/wiki/*/index.html)
  3. Gumroad Digital Products (live Gumroad v2 API if GUMROAD_ACCESS_TOKEN set,
     else preserves manually recorded figures without overwriting)

Cross-references 28-day GSC clicks/impressions/position via live Search Console API
(when GSC_CREDENTIALS_JSON is set) or validated_demand.json (`gsc_page_metrics` / `utilities`),
normalizing trailing `/index.html` paths deterministically.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

AEDT = timezone(timedelta(hours=11))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PORTFOLIO_PATH = PROJECT_ROOT / "data" / "ledgers" / "asset_portfolio.json"
TOOLS_REGISTRY_PATH = PROJECT_ROOT / "tools" / "registry.json"
VALIDATED_DEMAND_PATH = PROJECT_ROOT / "validated_demand.json"

DEFAULT_BASE_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub"

CORE_GUMROAD_SKUS: list[dict[str, Any]] = [
    {
        "slug": "CompressionSystem",
        "title": "CompressionSystem",
        "price_aud": 197.0,
        "url": "https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true",
        "category": "Execution Systems",
        "bridge_keys": ["compression", "compressionsystem"],
    },
    {
        "slug": "90Minute-ProtocolTracker",
        "title": "90Minute-ProtocolTracker",
        "price_aud": 27.0,
        "url": "https://fmframeworks.gumroad.com/l/90Minute-ProtocolTracker?wanted=true",
        "category": "Productivity Trackers",
        "bridge_keys": ["90minute", "protocol", "tracker"],
    },
    {
        "slug": "Operator-Mindset-Kit",
        "title": "Operator Mindset Kit",
        "price_aud": 97.0,
        "url": "https://fmframeworks.gumroad.com/l/Operator-Mindset-Kit?wanted=true",
        "category": "Operator Systems",
        "bridge_keys": ["mindset", "operator"],
    },
    {
        "slug": "Ghost-Protocol",
        "title": "Ghost Protocol",
        "price_aud": 247.0,
        "url": "https://fmframeworks.gumroad.com/l/Ghost-Protocol?wanted=true",
        "category": "Deep Work & Focus",
        "bridge_keys": ["ghost", "deep-work"],
    },
    {
        "slug": "ClauseVault",
        "title": "ClauseVault",
        "price_aud": 29.0,
        "url": "https://fmframeworks.gumroad.com/l/ClauseVault?wanted=true",
        "category": "Templates & Vaults",
        "bridge_keys": ["clause", "vault"],
    },
    {
        "slug": "Internal-Decision",
        "title": "Internal Decision",
        "price_aud": 47.0,
        "url": "https://fmframeworks.gumroad.com/l/Internal-Decision?wanted=true",
        "category": "Decision Frameworks",
        "bridge_keys": ["decision", "internal-decision"],
    },
]


def now_aedt_iso() -> str:
    return datetime.now(AEDT).isoformat(timespec="seconds")


def file_mtime_aedt(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=AEDT).isoformat(timespec="seconds")


def resolve_base_url() -> str:
    raw = os.getenv("GSC_SITE_URL", "").strip().rstrip("/")
    if raw.startswith("http://") or raw.startswith("https://"):
        if "FMMediaEnterprises-Hub" in raw:
            return raw
    return DEFAULT_BASE_URL


def _read_json_safe(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _extract_html_title(html_text: str, fallback: str) -> str:
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.IGNORECASE | re.DOTALL)
    if title_match:
        cleaned = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip()
        if cleaned:
            return cleaned.split("|")[0].strip()
    h1_match = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.IGNORECASE | re.DOTALL)
    if h1_match:
        cleaned = html.unescape(re.sub(r"<[^>]+>", "", h1_match.group(1))).strip()
        if cleaned:
            return cleaned
    return fallback


def _slug_to_title(slug: str) -> str:
    return " ".join(part.capitalize() for part in re.split(r"[-_]+", slug) if part)


def _normalize_path_key(url_or_path: str) -> str:
    """Normalize full URLs or paths (including trailing /index.html) to '/section/slug/'."""
    cleaned = url_or_path.strip()
    if cleaned.startswith("http"):
        cleaned = urllib.parse.urlparse(cleaned).path
    if "/FMMediaEnterprises-Hub/" in cleaned:
        cleaned = "/" + cleaned.split("/FMMediaEnterprises-Hub/", 1)[1]
    cleaned = re.sub(r"/index\.html$", "/", cleaned, flags=re.IGNORECASE)
    cleaned = "/" + cleaned.strip("/")
    return cleaned + "/" if cleaned != "/" else "/"


def fetch_gsc_page_metrics() -> tuple[dict[str, dict[str, Any]], str]:
    """Return {normalized_path: {clicks_28d, impressions_28d, position, epistemic_tier}}."""
    metrics: dict[str, dict[str, Any]] = {}

    creds_raw = os.getenv("GSC_CREDENTIALS_JSON", "").strip()
    site_url = os.getenv("GSC_SITE_URL", "").strip()
    if creds_raw and site_url:
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            info = json.loads(creds_raw)
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/webmasters.readonly"]
            )
            service = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
            end_date = datetime.now(AEDT).date()
            start_date = end_date - timedelta(days=28)
            resp = (
                service.searchanalytics()
                .query(
                    siteUrl=site_url,
                    body={
                        "startDate": start_date.isoformat(),
                        "endDate": end_date.isoformat(),
                        "dimensions": ["page"],
                        "rowLimit": 1000,
                    },
                )
                .execute()
            )
            for row in resp.get("rows", []):
                keys = row.get("keys") or []
                if not keys:
                    continue
                norm = _normalize_path_key(str(keys[0]))
                existing = metrics.get(norm)
                clicks = int(round(float(row.get("clicks", 0) or 0)))
                impr = int(round(float(row.get("impressions", 0) or 0)))
                pos = round(float(row.get("position", 0.0) or 0.0), 2)
                if existing:
                    existing["clicks_28d"] += clicks
                    existing["impressions_28d"] += impr
                else:
                    metrics[norm] = {
                        "clicks_28d": clicks,
                        "impressions_28d": impr,
                        "position": pos,
                        "epistemic_tier": "VERIFIED_API",
                    }
            if metrics:
                return metrics, "VERIFIED_API"
        except Exception:
            pass

    vd = _read_json_safe(VALIDATED_DEMAND_PATH)
    if isinstance(vd, dict):
        raw_page_metrics = vd.get("gsc_page_metrics") or vd.get("page_metrics") or {}
        if isinstance(raw_page_metrics, dict):
            for key, val in raw_page_metrics.items():
                if not isinstance(val, dict):
                    continue
                norm = _normalize_path_key(str(key))
                clicks = int(val.get("clicks", val.get("clicks_28d", 0)) or 0)
                impr = int(val.get("impressions", val.get("impressions_28d", 0)) or 0)
                pos = round(float(val.get("position", 0.0) or 0.0), 2)
                existing = metrics.get(norm)
                if existing:
                    existing["clicks_28d"] += clicks
                    existing["impressions_28d"] += impr
                else:
                    metrics[norm] = {
                        "clicks_28d": clicks,
                        "impressions_28d": impr,
                        "position": pos,
                        "epistemic_tier": "VERIFIED_API",
                    }

    return metrics, "VERIFIED_API" if metrics else "ESTIMATE"


def _load_tools_metadata_map() -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}

    vd = _read_json_safe(VALIDATED_DEMAND_PATH)
    if isinstance(vd, dict) and isinstance(vd.get("utilities"), list):
        for entry in vd["utilities"]:
            if isinstance(entry, dict) and entry.get("slug"):
                mapping[str(entry["slug"]).strip()] = dict(entry)

    raw_reg = _read_json_safe(TOOLS_REGISTRY_PATH)
    reg_entries: list[dict[str, Any]] = []
    if isinstance(raw_reg, list):
        reg_entries = [e for e in raw_reg if isinstance(e, dict)]
    elif isinstance(raw_reg, dict):
        for key in ("utilities", "tools", "items", "registry"):
            if isinstance(raw_reg.get(key), list):
                reg_entries = [e for e in raw_reg[key] if isinstance(e, dict)]
                break

    for entry in reg_entries:
        slug = str(entry.get("slug") or "").strip()
        if not slug:
            continue
        merged = mapping.get(slug, {})
        merged.update(entry)
        mapping[slug] = merged

    return mapping


def discover_utilities(
    base_url: str,
    gsc_metrics: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    meta_map = _load_tools_metadata_map()
    tools_dir = PROJECT_ROOT / "tools"
    discovered_slugs: set[str] = set(meta_map.keys())

    if tools_dir.exists():
        for child in tools_dir.iterdir():
            if child.is_dir() and (child / "index.html").exists():
                discovered_slugs.add(child.name)

    utilities: list[dict[str, Any]] = []
    for slug in sorted(discovered_slugs):
        html_path = tools_dir / slug / "index.html"
        reg = meta_map.get(slug, {})
        html_text = ""
        if html_path.exists():
            try:
                html_text = html_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                html_text = ""

        # Skip tools that exist only in validated_demand.json without live HTML or registry entry
        if not html_path.exists() and not (TOOLS_REGISTRY_PATH.exists() and slug in meta_map):
            continue

        title = str(reg.get("title") or "").strip() or (
            _extract_html_title(html_text, _slug_to_title(slug))
            if html_text
            else _slug_to_title(slug)
        )
        category = str(reg.get("category") or reg.get("archetype") or "Programmatic Utility")
        bridge_offer = str(reg.get("bridge_offer") or "").strip()
        created_at = str(
            reg.get("created_at")
            or reg.get("first_seen")
            or (file_mtime_aedt(html_path) if html_path.exists() else now_aedt_iso())
        )
        modified_at = str(
            reg.get("updated_at")
            or reg.get("last_updated")
            or (file_mtime_aedt(html_path) if html_path.exists() else now_aedt_iso())
        )

        norm_path = f"/tools/{slug}/"
        gsc = gsc_metrics.get(norm_path, {})
        clicks = int(gsc.get("clicks_28d", 0))
        impressions = int(gsc.get("impressions_28d", 0))
        position = float(gsc.get("position", 0.0) or 0.0)
        traffic_tier = str(gsc.get("epistemic_tier") or ("VERIFIED_API" if gsc else "ESTIMATE"))

        utilities.append(
            {
                "asset_id": f"utility:{slug}",
                "asset_type": "utility",
                "slug": slug,
                "title": title,
                "category": category,
                "bridge_offer": bridge_offer,
                "url": f"{base_url}{norm_path}",
                "path": norm_path,
                "status": "LIVE" if html_path.exists() else "REGISTERED_NO_HTML",
                "created_at_aedt": created_at,
                "modified_at_aedt": modified_at,
                "clicks_28d": clicks,
                "impressions_28d": impressions,
                "gsc_position": position,
                "traffic_epistemic_tier": traffic_tier,
                "revenue_aud": 0.0,
                "operating_cost_aud": 0.0,
                "noi_aud": 0.0,
                "financial_epistemic_tier": "ESTIMATE",
                "cluster_links": [],
            }
        )

    return utilities


def discover_wiki_pages(
    base_url: str,
    gsc_metrics: dict[str, dict[str, Any]],
    utility_slugs: set[str],
) -> list[dict[str, Any]]:
    wiki_dir = PROJECT_ROOT / "wiki"
    if not wiki_dir.exists():
        return []

    pages: list[dict[str, Any]] = []
    for child in sorted(wiki_dir.iterdir(), key=lambda p: p.name):
        html_path = child / "index.html"
        if not child.is_dir() or not html_path.exists():
            continue

        slug = child.name
        html_text = html_path.read_text(encoding="utf-8", errors="replace")
        title = _extract_html_title(html_text, _slug_to_title(slug))

        linked_tools = sorted(
            {m.group(1) for m in re.finditer(r"/tools/([a-zA-Z0-9_-]+)/", html_text)}
        )
        if not linked_tools:
            slug_tokens = {t for t in slug.split("-") if len(t) > 3}
            linked_tools = sorted(
                u for u in utility_slugs if len(slug_tokens.intersection(u.split("-"))) >= 2
            )

        norm_path = f"/wiki/{slug}/"
        gsc = gsc_metrics.get(norm_path, {})
        clicks = int(gsc.get("clicks_28d", 0))
        impressions = int(gsc.get("impressions_28d", 0))
        position = float(gsc.get("position", 0.0) or 0.0)
        traffic_tier = str(gsc.get("epistemic_tier") or ("VERIFIED_API" if gsc else "ESTIMATE"))
        mtime = file_mtime_aedt(html_path)

        pages.append(
            {
                "asset_id": f"wiki:{slug}",
                "asset_type": "wiki",
                "slug": slug,
                "title": title,
                "category": "Canonical Knowledge",
                "bridge_offer": "",
                "url": f"{base_url}{norm_path}",
                "path": norm_path,
                "status": "LIVE",
                "created_at_aedt": mtime,
                "modified_at_aedt": mtime,
                "clicks_28d": clicks,
                "impressions_28d": impressions,
                "gsc_position": position,
                "traffic_epistemic_tier": traffic_tier,
                "revenue_aud": 0.0,
                "operating_cost_aud": 0.0,
                "noi_aud": 0.0,
                "financial_epistemic_tier": "ESTIMATE",
                "cluster_links": linked_tools,
            }
        )

    return pages


def _fetch_live_gumroad_products(token: str) -> dict[str, dict[str, Any]]:
    url = "https://api.gumroad.com/v2/products?" + urllib.parse.urlencode({"access_token": token})
    req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    with urllib.request.urlopen(req, timeout=25) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not payload.get("success"):
        raise RuntimeError(f"Gumroad API error: {payload}")

    by_key: dict[str, dict[str, Any]] = {}
    for prod in payload.get("products", []):
        if not isinstance(prod, dict):
            continue
        name = str(prod.get("name") or "").strip()
        short_url = str(prod.get("short_url") or prod.get("url") or "").strip()
        permalink = short_url.rstrip("/").split("/")[-1].split("?")[0] if short_url else ""
        sales_cents = float(prod.get("sales_cents") or 0.0)
        sales_count = int(prod.get("sales_count") or 0)
        price_cents = float(prod.get("price") or 0.0)
        record = {
            "title": name,
            "gumroad_id": prod.get("id"),
            "url": short_url,
            "price_aud": round(price_cents / 100.0, 2) if price_cents else None,
            "sales_count": sales_count,
            "revenue_aud": round(sales_cents / 100.0, 2),
            "published": bool(prod.get("published", True)),
        }
        if permalink:
            by_key[permalink.lower()] = record
        if name:
            by_key[re.sub(r"[^a-z0-9]+", "", name.lower())] = record
    return by_key


def reconcile_gumroad_products(
    existing_portfolio: dict[str, Any] | None,
    utilities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    existing_by_slug: dict[str, dict[str, Any]] = {}
    if isinstance(existing_portfolio, dict):
        for asset in existing_portfolio.get("assets", []):
            if isinstance(asset, dict) and asset.get("asset_type") == "gumroad":
                existing_by_slug[str(asset.get("slug", "")).lower()] = asset

    live_map: dict[str, dict[str, Any]] = {}
    token = os.getenv("GUMROAD_ACCESS_TOKEN", "").strip()
    if token:
        try:
            live_map = _fetch_live_gumroad_products(token)
        except Exception:
            live_map = {}

    results: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    now_iso = now_aedt_iso()

    for sku in CORE_GUMROAD_SKUS:
        slug = sku["slug"]
        slug_lower = slug.lower()
        norm_title = re.sub(r"[^a-z0-9]+", "", sku["title"].lower())
        seen_keys.add(slug_lower)
        seen_keys.add(norm_title)

        prev = existing_by_slug.get(slug_lower, {})
        live = live_map.get(slug_lower) or live_map.get(norm_title)

        if live:
            revenue = float(live["revenue_aud"])
            price_aud = float(live["price_aud"] or sku["price_aud"])
            sales_count = int(live["sales_count"])
            url = live["url"] or sku["url"]
            if "wanted=true" not in url:
                sep = "&" if "?" in url else "?"
                url = f"{url}{sep}wanted=true"
            fin_tier = "VERIFIED_API"
            status = "LIVE" if live.get("published", True) else "UNPUBLISHED"
        else:
            revenue = float(prev.get("revenue_aud", 0.0) or 0.0)
            price_aud = float(prev.get("price_aud", sku["price_aud"]) or sku["price_aud"])
            sales_count = int(prev.get("sales_count", 0) or 0)
            url = str(prev.get("url") or sku["url"])
            fin_tier = str(prev.get("financial_epistemic_tier") or "ESTIMATE")
            status = str(prev.get("status") or "CATALOG_SEEDED")

        opex = float(prev.get("operating_cost_aud", 0.0) or 0.0)
        bridge_keys = tuple(sku.get("bridge_keys", []))
        feeder_tools = sorted(
            u["slug"]
            for u in utilities
            if any(k in (u.get("bridge_offer", "").lower() + " " + u["slug"].lower()) for k in bridge_keys)
        )

        results.append(
            {
                "asset_id": f"gumroad:{slug}",
                "asset_type": "gumroad",
                "slug": slug,
                "title": sku["title"],
                "category": sku["category"],
                "bridge_offer": slug,
                "url": url,
                "path": f"/gumroad/{slug}",
                "status": status,
                "price_aud": round(price_aud, 2),
                "sales_count": sales_count,
                "created_at_aedt": str(prev.get("created_at_aedt") or now_iso),
                "modified_at_aedt": now_iso,
                "clicks_28d": int(prev.get("clicks_28d", 0) or 0),
                "impressions_28d": int(prev.get("impressions_28d", 0) or 0),
                "gsc_position": 0.0,
                "traffic_epistemic_tier": str(prev.get("traffic_epistemic_tier") or "ESTIMATE"),
                "revenue_aud": round(revenue, 2),
                "operating_cost_aud": round(opex, 2),
                "noi_aud": round(revenue - opex, 2),
                "financial_epistemic_tier": fin_tier,
                "cluster_links": feeder_tools or prev.get("cluster_links", []),
            }
        )

    for key, live in live_map.items():
        if key in seen_keys:
            continue
        title = live.get("title") or key
        slug = re.sub(r"[^a-zA-Z0-9-]+", "-", title).strip("-") or key
        revenue = float(live.get("revenue_aud", 0.0))
        url = str(live.get("url") or "")
        if url and "wanted=true" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}wanted=true"
        results.append(
            {
                "asset_id": f"gumroad:{slug}",
                "asset_type": "gumroad",
                "slug": slug,
                "title": title,
                "category": "Gumroad Product",
                "bridge_offer": slug,
                "url": url,
                "path": f"/gumroad/{slug}",
                "status": "LIVE" if live.get("published", True) else "UNPUBLISHED",
                "price_aud": round(float(live.get("price_aud") or 0.0), 2),
                "sales_count": int(live.get("sales_count") or 0),
                "created_at_aedt": now_iso,
                "modified_at_aedt": now_iso,
                "clicks_28d": 0,
                "impressions_28d": 0,
                "gsc_position": 0.0,
                "traffic_epistemic_tier": "ESTIMATE",
                "revenue_aud": round(revenue, 2),
                "operating_cost_aud": 0.0,
                "noi_aud": round(revenue, 2),
                "financial_epistemic_tier": "VERIFIED_API",
                "cluster_links": [],
            }
        )

    return results


def sync_portfolio() -> dict[str, Any]:
    existing = _read_json_safe(PORTFOLIO_PATH)
    base_url = resolve_base_url()
    gsc_metrics, gsc_tier = fetch_gsc_page_metrics()

    utilities = discover_utilities(base_url, gsc_metrics)
    utility_slugs = {u["slug"] for u in utilities}
    wiki_pages = discover_wiki_pages(base_url, gsc_metrics, utility_slugs)
    gumroad_products = reconcile_gumroad_products(existing, utilities)

    wiki_by_tool: dict[str, list[str]] = {}
    for w in wiki_pages:
        for t_slug in w.get("cluster_links", []):
            wiki_by_tool.setdefault(t_slug, []).append(w["slug"])
    for u in utilities:
        u["cluster_links"] = sorted(set(wiki_by_tool.get(u["slug"], [])))

    assets = utilities + wiki_pages + gumroad_products

    total_impressions = sum(int(a["impressions_28d"]) for a in assets)
    total_clicks = sum(int(a["clicks_28d"]) for a in assets)
    gross_revenue = round(sum(float(a["revenue_aud"]) for a in assets), 2)
    total_opex = round(sum(float(a["operating_cost_aud"]) for a in assets), 2)
    noi = round(gross_revenue - total_opex, 2)

    gumroad_verified = any(
        g["financial_epistemic_tier"] == "VERIFIED_API" for g in gumroad_products
    )

    portfolio = {
        "schema_version": "1.0",
        "division": "04_ASSET_OWNERSHIP",
        "timezone": "AEDT (UTC+11)",
        "generated_at_aedt": now_aedt_iso(),
        "base_url": base_url,
        "summary": {
            "total_assets": len(assets),
            "utilities_count": len(utilities),
            "wiki_count": len(wiki_pages),
            "gumroad_count": len(gumroad_products),
            "total_28d_impressions": total_impressions,
            "total_28d_clicks": total_clicks,
            "gross_revenue_aud": gross_revenue,
            "operating_cost_aud": total_opex,
            "net_operating_income_aud": noi,
            "infrastructure_baseline_aud": 0.0,
            "traffic_epistemic_tier": gsc_tier,
            "financial_epistemic_tier": "VERIFIED_API" if gumroad_verified else "ESTIMATE",
        },
        "assets": assets,
    }

    PORTFOLIO_PATH.parent.mkdir(parents=True, exist_ok=True)
    PORTFOLIO_PATH.write_text(
        json.dumps(portfolio, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return portfolio


if __name__ == "__main__":
    result = sync_portfolio()
    print(json.dumps(result["summary"], indent=2))

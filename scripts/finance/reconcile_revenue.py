#!/usr/bin/env python3
"""
Division II & III — Gumroad Ingestion, Financial Reconciliation & Asset Economics.

Manages canonical ledgers in data/ledgers/:
  - transactions_ledger.json  (append-only deduplicated sales/refunds/chargebacks)
  - cash_ledger.json          (settled payouts, opex, reserves, deployable cash)
  - financial_overview.json   (daily/weekly/monthly/all-time AUD rollups & alerts)
  - asset_portfolio.json      (updates asset-level verified economics & classification)

Strict invariants:
  - Python 3.12 standard library only.
  - Decimal arithmetic quantized to 0.01 for all monetary values.
  - Epistemic provenance tagging: VERIFIED_API, MANUAL_VERIFIED, ESTIMATE, HYPOTHESIS.
  - Zero PII persisted (buyer emails/names/addresses are never stored).
  - Unpaid gross sales are never treated as available_deployable_cash_aud.
  - Existing historical records are preserved if API credentials are missing or fail.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

AEDT = timezone(timedelta(hours=11), name="AEDT")
CENT = Decimal("0.01")
RATE_QUANT = Decimal("0.0001")
HUNDRED = Decimal("100")

GUMROAD_API_BASE = "https://api.gumroad.com/v2"
FRANKFURTER_FX_URL = "https://api.frankfurter.app/latest"

# Conservative static fallback FX rates to AUD (used only when live ECB fetch is unavailable)
STATIC_FX_TO_AUD: dict[str, Decimal] = {
    "AUD": Decimal("1.0000"),
    "USD": Decimal("1.5400"),
    "EUR": Decimal("1.6600"),
    "GBP": Decimal("1.9500"),
    "CAD": Decimal("1.1000"),
    "NZD": Decimal("0.9100"),
    "SGD": Decimal("1.1400"),
    "JPY": Decimal("0.0102"),
}

CURRENCY_SYMBOL_MAP: dict[str, str] = {
    "A$": "AUD",
    "AU$": "AUD",
    "$": "USD",
    "US$": "USD",
    "€": "EUR",
    "£": "GBP",
    "CA$": "CAD",
    "C$": "CAD",
    "NZ$": "NZD",
    "S$": "SGD",
    "¥": "JPY",
}

ATTENTION_CLICKS_THRESHOLD = 20
ATTENTION_IMPRESSIONS_THRESHOLD = 250
MODERATE_TRAFFIC_IMPRESSIONS_THRESHOLD = 50
MAX_HEALTHY_REFUND_RATE_PCT = Decimal("20.00")

VALID_EPISTEMIC_TIERS = {
    "VERIFIED_API",
    "MANUAL_VERIFIED",
    "ESTIMATE",
    "HYPOTHESIS",
}


def now_aedt() -> datetime:
    return datetime.now(AEDT)


def now_aedt_iso() -> str:
    return now_aedt().isoformat(timespec="seconds")


def to_aedt_iso(timestamp_str: str | None) -> str:
    if not timestamp_str:
        return now_aedt_iso()
    cleaned = timestamp_str.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(AEDT).isoformat(timespec="seconds")
    except ValueError:
        return now_aedt_iso()


def parse_iso_aedt(timestamp_str: str | None) -> datetime | None:
    if not timestamp_str:
        return None
    cleaned = timestamp_str.strip()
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
    if value is None:
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(default)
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


def q_rate(value: Decimal) -> Decimal:
    return value.quantize(RATE_QUANT, rounding=ROUND_HALF_UP)


def q_str(value: Decimal) -> str:
    return f"{q_money(value):.2f}"


def r_str(value: Decimal) -> str:
    return f"{q_rate(value):.4f}"


def cents_to_decimal(cents_value: Any) -> Decimal:
    return q_money(d(cents_value, "0") / HUNDRED)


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


def normalize_currency(sale_or_payout: dict[str, Any]) -> str:
    raw_cur = sale_or_payout.get("currency") or sale_or_payout.get("price_currency_type")
    if isinstance(raw_cur, str) and raw_cur.strip():
        code = raw_cur.strip().upper()
        if len(code) == 3 and code.isalpha():
            return code
    symbol = sale_or_payout.get("currency_symbol")
    if isinstance(symbol, str) and symbol.strip():
        mapped = CURRENCY_SYMBOL_MAP.get(symbol.strip())
        if mapped:
            return mapped
    return "USD"


def fetch_fx_rates_to_aud(
    currencies: set[str],
    timeout_seconds: int = 6,
) -> dict[str, tuple[Decimal, str]]:
    """
    Resolve conversion rates to AUD using zero-key ECB rates (Frankfurter)
    with deterministic static fallback so offline runs never fail.
    """
    needed = {c.upper() for c in currencies if c and c.upper() != "AUD"}
    resolved: dict[str, tuple[Decimal, str]] = {
        "AUD": (Decimal("1.0000"), "NATIVE_AUD")
    }
    if not needed:
        return resolved

    try:
        req = urllib.request.Request(
            f"{FRANKFURTER_FX_URL}?from=AUD&to={urllib.parse.quote(','.join(sorted(needed)))}",
            headers={"User-Agent": "ProjectSovereign-Finance/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                rates = data.get("rates") or {}
                for code in needed:
                    aud_to_foreign = d(rates.get(code), "0")
                    if aud_to_foreign > Decimal("0"):
                        foreign_to_aud = q_rate(Decimal("1") / aud_to_foreign)
                        resolved[code] = (foreign_to_aud, "LIVE_FRANKFURTER_ECB")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, OSError):
        pass

    for code in needed:
        if code not in resolved:
            fallback = STATIC_FX_TO_AUD.get(code, STATIC_FX_TO_AUD["USD"])
            source = (
                "STATIC_FALLBACK_RATE"
                if code in STATIC_FX_TO_AUD
                else "STATIC_FALLBACK_USD_PROXY"
            )
            resolved[code] = (q_rate(fallback), source)

    return resolved


class GumroadClient:
    """Zero-dependency Gumroad v2 API client using Bearer header auth (never logs secrets)."""

    def __init__(
        self,
        access_token: str,
        timeout_seconds: int = 20,
        max_pages: int = 200,
        http_get_fn: Callable[[str, dict[str, str], int], tuple[int, dict[str, str], bytes]] | None = None,
    ) -> None:
        self._token = access_token.strip()
        self.timeout_seconds = timeout_seconds
        self.max_pages = max_pages
        self._http_get_fn = http_get_fn or self._default_http_get

    @staticmethod
    def _default_http_get(
        url: str,
        headers: dict[str, str],
        timeout: int,
    ) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, resp_headers, resp.read()
        except urllib.error.HTTPError as err:
            err_headers = {k.lower(): v for k, v in (err.headers.items() if err.headers else [])}
            body = err.read() if hasattr(err, "read") else b""
            return err.code, err_headers, body

    def _get_json(self, path: str, params: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
        url = f"{GUMROAD_API_BASE}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
            "User-Agent": "ProjectSovereign-Finance/1.0",
        }

        attempts = 0
        while attempts < 2:
            attempts += 1
            try:
                status, resp_headers, body = self._http_get_fn(url, headers, self.timeout_seconds)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                return 0, {"success": False, "message": f"Network error: {type(exc).__name__}"}

            if status == 429 and attempts < 2:
                retry_after = min(5, max(1, int(d(resp_headers.get("retry-after"), "2"))))
                time.sleep(retry_after)
                continue

            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = {"success": False, "message": f"Non-JSON response (HTTP {status})"}
            return status, payload

        return 429, {"success": False, "message": "Rate limited (HTTP 429)"}

    def fetch_sales(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        sales: list[dict[str, Any]] = []
        page_key: str | None = None
        seen_keys: set[str] = set()

        for _ in range(self.max_pages):
            params = {"page_key": page_key} if page_key else None
            status, payload = self._get_json("/sales", params=params)
            if status != 200 or not payload.get("success"):
                return [], {
                    "status": "ERROR",
                    "http_status": status,
                    "message": str(payload.get("message") or f"HTTP {status}"),
                    "records_fetched": 0,
                }
            batch = payload.get("sales") or []
            if isinstance(batch, list):
                sales.extend(batch)
            next_key = payload.get("next_page_key")
            if not next_key or str(next_key) in seen_keys:
                break
            seen_keys.add(str(next_key))
            page_key = str(next_key)

        return sales, {
            "status": "OK",
            "http_status": 200,
            "message": "Synced sales successfully",
            "records_fetched": len(sales),
        }

    def fetch_products(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        status, payload = self._get_json("/products")
        if status != 200 or not payload.get("success"):
            return [], {
                "status": "ERROR",
                "http_status": status,
                "message": str(payload.get("message") or f"HTTP {status}"),
                "records_fetched": 0,
            }
        products = payload.get("products") or []
        return (products if isinstance(products, list) else []), {
            "status": "OK",
            "http_status": 200,
            "message": "Synced products successfully",
            "records_fetched": len(products) if isinstance(products, list) else 0,
        }

    def fetch_payouts(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        payouts: list[dict[str, Any]] = []
        page_key: str | None = None
        seen_keys: set[str] = set()

        for _ in range(self.max_pages):
            params = {"page_key": page_key} if page_key else None
            status, payload = self._get_json("/payouts", params=params)
            if status in (401, 403, 404):
                return [], {
                    "status": "SCOPE_UNAVAILABLE",
                    "http_status": status,
                    "message": str(
                        payload.get("message")
                        or f"Payouts endpoint unavailable (HTTP {status}; check view_payouts scope)"
                    ),
                    "records_fetched": 0,
                }
            if status != 200 or not payload.get("success"):
                return [], {
                    "status": "ERROR",
                    "http_status": status,
                    "message": str(payload.get("message") or f"HTTP {status}"),
                    "records_fetched": 0,
                }
            batch = payload.get("payouts") or []
            if isinstance(batch, list):
                payouts.extend(batch)
            next_key = payload.get("next_page_key")
            if not next_key or str(next_key) in seen_keys:
                break
            seen_keys.add(str(next_key))
            page_key = str(next_key)

        return payouts, {
            "status": "OK",
            "http_status": 200,
            "message": "Synced payouts successfully",
            "records_fetched": len(payouts),
        }


def _normalize_text_key(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _extract_permalink_slug(url_or_slug: str | None) -> str:
    if not url_or_slug:
        return ""
    raw = str(url_or_slug).strip()
    if not raw:
        return ""
    if "://" in raw:
        parsed = urllib.parse.urlparse(raw)
        path_parts = [p for p in parsed.path.split("/") if p]
        if not path_parts:
            return ""
        if path_parts[0] == "l" and len(path_parts) >= 2:
            return path_parts[1].lower()
        return path_parts[-1].lower()
    return raw.strip("/").lower()


def _extract_asset_id(asset: dict[str, Any]) -> str:
    for key in ("asset_id", "id", "slug", "url", "title", "name"):
        val = asset.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return hashlib.sha256(json.dumps(asset, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _extract_asset_title(asset: dict[str, Any]) -> str:
    for key in ("title", "name", "product_name", "slug", "asset_id", "id"):
        val = asset.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return "Unnamed Asset"


def _extract_asset_traffic(asset: dict[str, Any]) -> tuple[int, int]:
    clicks = 0
    impressions = 0
    for key in ("gsc_clicks", "clicks", "organic_clicks"):
        if asset.get(key) is not None:
            clicks = int(d(asset.get(key), "0"))
            break
    for key in ("gsc_impressions", "impressions", "organic_impressions"):
        if asset.get(key) is not None:
            impressions = int(d(asset.get(key), "0"))
            break

    for nested_key in ("gsc", "metrics", "traffic"):
        nested = asset.get(nested_key)
        if isinstance(nested, dict):
            if clicks == 0 and nested.get("clicks") is not None:
                clicks = int(d(nested.get("clicks"), "0"))
            if impressions == 0 and nested.get("impressions") is not None:
                impressions = int(d(nested.get("impressions"), "0"))
    return max(0, clicks), max(0, impressions)


def build_asset_matcher(
    portfolio_assets: list[dict[str, Any]],
    gumroad_products: list[dict[str, Any]],
) -> Callable[[str, str], str | None]:
    """
    Build deterministic resolver mapping (gumroad_product_id, product_name) -> asset_id.
    """
    product_id_to_asset: dict[str, str] = {}
    permalink_to_asset: dict[str, str] = {}
    name_to_asset: dict[str, str] = {}

    # Prefer explicit Gumroad product assets first so revenue isn't misattributed to secondary links
    ordered_assets = sorted(
        portfolio_assets,
        key=lambda a: (
            0
            if str(a.get("asset_type") or a.get("type") or "").lower()
            in {"gumroad_product", "digital_product", "product"}
            else 1
        ),
    )

    for asset in ordered_assets:
        aid = _extract_asset_id(asset)
        for pid_key in ("gumroad_product_id", "product_id", "external_id"):
            pid = asset.get(pid_key)
            if isinstance(pid, str) and pid.strip() and pid.strip() not in product_id_to_asset:
                product_id_to_asset[pid.strip()] = aid

        for url_key in ("gumroad_url", "checkout_url", "monetization_url", "permalink", "short_url", "url", "slug"):
            uval = asset.get(url_key)
            if isinstance(uval, str) and uval.strip():
                slug = _extract_permalink_slug(uval)
                if slug and slug not in permalink_to_asset:
                    permalink_to_asset[slug] = aid

        for name_key in ("title", "name", "product_name"):
            nval = asset.get(name_key)
            if isinstance(nval, str) and nval.strip():
                norm = _normalize_text_key(nval)
                if norm and norm not in name_to_asset:
                    name_to_asset[norm] = aid

    # Enrich product_id_to_asset using live /v2/products metadata
    gumroad_product_by_id: dict[str, dict[str, Any]] = {}
    for prod in gumroad_products:
        pid = str(prod.get("id") or "").strip()
        if not pid:
            continue
        gumroad_product_by_id[pid] = prod
        if pid in product_id_to_asset:
            continue
        for p_url_key in ("custom_permalink", "short_url", "url"):
            slug = _extract_permalink_slug(prod.get(p_url_key))
            if slug and slug in permalink_to_asset:
                product_id_to_asset[pid] = permalink_to_asset[slug]
                break
        if pid not in product_id_to_asset:
            norm_pname = _normalize_text_key(prod.get("name"))
            if norm_pname and norm_pname in name_to_asset:
                product_id_to_asset[pid] = name_to_asset[norm_pname]

    def resolve_asset_id(product_id: str, product_name: str) -> str | None:
        pid = (product_id or "").strip()
        if pid and pid in product_id_to_asset:
            return product_id_to_asset[pid]
        prod_meta = gumroad_product_by_id.get(pid, {})
        for p_url_key in ("custom_permalink", "short_url", "url"):
            slug = _extract_permalink_slug(prod_meta.get(p_url_key))
            if slug and slug in permalink_to_asset:
                return permalink_to_asset[slug]
        norm_name = _normalize_text_key(product_name or prod_meta.get("name"))
        if norm_name and norm_name in name_to_asset:
            return name_to_asset[norm_name]
        return None

    return resolve_asset_id


def normalize_gumroad_sale(
    sale: dict[str, Any],
    fx_rates: dict[str, tuple[Decimal, str]],
    resolve_asset_id: Callable[[str, str], str | None],
) -> dict[str, Any]:
    """
    Convert a raw Gumroad sale payload into a PII-free canonical Decimal transaction record.
    Invariant: gross_amount - platform_fee - refund_amount == net_amount
    and gross_amount_aud - platform_fee_aud - refund_amount_aud == net_amount_aud.
    """
    external_tx_id = str(sale.get("id") or sale.get("sale_id") or "").strip()
    if not external_tx_id:
        fallback_seed = json.dumps(
            {
                "product_id": sale.get("product_id"),
                "created_at": sale.get("created_at"),
                "order_id": sale.get("order_id"),
                "price": sale.get("price"),
            },
            sort_keys=True,
        )
        external_tx_id = "synth_" + hashlib.sha256(fallback_seed.encode("utf-8")).hexdigest()[:16]

    product_id = str(sale.get("product_id") or "").strip()
    product_name = str(sale.get("product_name") or "Unknown Product").strip()
    currency = normalize_currency(sale)

    gross_amount = cents_to_decimal(sale.get("price", 0))
    platform_fee = cents_to_decimal(sale.get("gumroad_fee", 0))

    is_chargeback = bool(
        (sale.get("chargedback") or sale.get("chargebacked") or sale.get("disputed"))
        and not sale.get("dispute_won")
    )
    is_refunded = bool(sale.get("refunded"))
    is_partially_refunded = bool(sale.get("partially_refunded"))

    if is_chargeback:
        status = "chargeback"
        refund_amount = gross_amount
    elif is_refunded:
        status = "refunded"
        refund_amount = gross_amount
    elif is_partially_refunded:
        status = "partially_refunded"
        if sale.get("amount_refunded_in_currency") is not None:
            refund_amount = cents_to_decimal(sale.get("amount_refunded_in_currency"))
        elif sale.get("refunded_amount_cents") is not None:
            refund_amount = cents_to_decimal(sale.get("refunded_amount_cents"))
        elif sale.get("amount_refundable_in_currency") is not None:
            refundable = cents_to_decimal(sale.get("amount_refundable_in_currency"))
            refund_amount = max(Decimal("0.00"), q_money(gross_amount - refundable))
        else:
            refund_amount = Decimal("0.00")
    else:
        status = "completed"
        refund_amount = Decimal("0.00")

    refund_amount = min(gross_amount, max(Decimal("0.00"), q_money(refund_amount)))
    net_amount = q_money(gross_amount - platform_fee - refund_amount)

    fx_rate, fx_source = fx_rates.get(
        currency,
        (STATIC_FX_TO_AUD.get(currency, STATIC_FX_TO_AUD["USD"]), "STATIC_FALLBACK_RATE"),
    )
    gross_aud = q_money(gross_amount * fx_rate)
    fee_aud = q_money(platform_fee * fx_rate)
    refund_aud = q_money(refund_amount * fx_rate)
    net_aud = q_money(gross_aud - fee_aud - refund_aud)

    tx_ts_aedt = to_aedt_iso(sale.get("created_at") or sale.get("sale_timestamp"))
    asset_id = resolve_asset_id(product_id, product_name)

    return {
        "tx_id": f"tx_gumroad_{external_tx_id}",
        "source": "gumroad",
        "external_tx_id": external_tx_id,
        "product_id": product_id,
        "product_name": product_name,
        "asset_id": asset_id,
        "transaction_timestamp_aedt": tx_ts_aedt,
        "currency": currency,
        "gross_amount": q_str(gross_amount),
        "platform_fee": q_str(platform_fee),
        "refund_amount": q_str(refund_amount),
        "net_amount": q_str(net_amount),
        "fx_rate_to_aud": r_str(fx_rate),
        "fx_source": fx_source,
        "gross_amount_aud": q_str(gross_aud),
        "platform_fee_aud": q_str(fee_aud),
        "refund_amount_aud": q_str(refund_aud),
        "net_amount_aud": q_str(net_aud),
        "status": status,
        "epistemic_tier": "VERIFIED_API",
    }


def merge_transactions_ledger(
    existing_ledger: dict[str, Any] | None,
    incoming_transactions: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, int]]:
    """
    Append-only deduplicated merge keyed strictly by external_tx_id.
    Preserves all historical records; only updates existing VERIFIED_API records
    when refund/chargeback status or asset mapping transitions.
    """
    existing_rows = []
    if isinstance(existing_ledger, dict) and isinstance(existing_ledger.get("transactions"), list):
        existing_rows = list(existing_ledger["transactions"])

    by_external_id: dict[str, dict[str, Any]] = {}
    ordered_rows: list[dict[str, Any]] = []

    for row in existing_rows:
        if not isinstance(row, dict):
            continue
        ext_id = str(row.get("external_tx_id") or "").strip()
        if not ext_id:
            ordered_rows.append(row)
            continue
        if ext_id not in by_external_id:
            by_external_id[ext_id] = dict(row)
            ordered_rows.append(by_external_id[ext_id])

    inserted = 0
    updated = 0
    deduplicated_skipped = 0

    for tx in incoming_transactions:
        ext_id = str(tx.get("external_tx_id") or "").strip()
        if not ext_id:
            continue
        if ext_id not in by_external_id:
            new_row = dict(tx)
            by_external_id[ext_id] = new_row
            ordered_rows.append(new_row)
            inserted += 1
        else:
            existing_row = by_external_id[ext_id]
            changed = False
            # Preserve historical fx_rate_to_aud and amounts unless status/refund changed
            if (
                existing_row.get("epistemic_tier") == "VERIFIED_API"
                and (
                    existing_row.get("status") != tx.get("status")
                    or existing_row.get("refund_amount") != tx.get("refund_amount")
                )
            ):
                rate = d(existing_row.get("fx_rate_to_aud"), tx["fx_rate_to_aud"])
                gross_orig = d(existing_row.get("gross_amount"), tx["gross_amount"])
                fee_orig = d(existing_row.get("platform_fee"), tx["platform_fee"])
                refund_orig = d(tx["refund_amount"])
                net_orig = q_money(gross_orig - fee_orig - refund_orig)

                gross_aud = q_money(gross_orig * rate)
                fee_aud = q_money(fee_orig * rate)
                refund_aud = q_money(refund_orig * rate)
                net_aud = q_money(gross_aud - fee_aud - refund_aud)

                existing_row["status"] = tx["status"]
                existing_row["refund_amount"] = q_str(refund_orig)
                existing_row["net_amount"] = q_str(net_orig)
                existing_row["gross_amount_aud"] = q_str(gross_aud)
                existing_row["platform_fee_aud"] = q_str(fee_aud)
                existing_row["refund_amount_aud"] = q_str(refund_aud)
                existing_row["net_amount_aud"] = q_str(net_aud)
                existing_row["updated_at_aedt"] = now_aedt_iso()
                changed = True

            if not existing_row.get("asset_id") and tx.get("asset_id"):
                existing_row["asset_id"] = tx["asset_id"]
                changed = True

            if changed:
                updated += 1
            else:
                deduplicated_skipped += 1

    ordered_rows.sort(
        key=lambda r: (str(r.get("transaction_timestamp_aedt") or ""), str(r.get("external_tx_id") or "")),
        reverse=True,
    )

    tier_counts: dict[str, int] = {}
    for row in ordered_rows:
        tier = str(row.get("epistemic_tier") or "VERIFIED_API")
        if tier not in VALID_EPISTEMIC_TIERS:
            tier = "ESTIMATE"
        tier_counts[tier] = tier_counts.get(tier, 0) + 1

    merged = {
        "schema_version": "1.0.0",
        "timezone": "AEDT (UTC+11)",
        "last_updated_aedt": now_aedt_iso(),
        "summary": {
            "total_records": len(ordered_rows),
            "verified_api_count": tier_counts.get("VERIFIED_API", 0),
            "manual_verified_count": tier_counts.get("MANUAL_VERIFIED", 0),
            "estimate_count": tier_counts.get("ESTIMATE", 0),
            "hypothesis_count": tier_counts.get("HYPOTHESIS", 0),
        },
        "transactions": ordered_rows,
    }
    return merged, {
        "inserted": inserted,
        "updated": updated,
        "deduplicated_skipped": deduplicated_skipped,
    }


def reconcile_cash_ledger(
    existing_cash_ledger: dict[str, Any] | None,
    raw_payouts: list[dict[str, Any]],
    fx_rates: dict[str, tuple[Decimal, str]],
    capital_ledger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Reconcile cash_ledger.json strictly from settled payouts and verified expenses.
    NEVER treats unpaid gross sales or pending/payable Gumroad balances as deployable cash.
    """
    base = dict(existing_cash_ledger) if isinstance(existing_cash_ledger, dict) else {}
    existing_payouts = (
        list(base.get("payouts_received")) if isinstance(base.get("payouts_received"), list) else []
    )
    operating_expenses = (
        list(base.get("operating_expenses")) if isinstance(base.get("operating_expenses"), list) else []
    )
    cash_reserves = q_money(d(base.get("cash_reserves"), "0.00"))

    # Compute committed capital from existing cash ledger or active allocations in capital_ledger
    committed_capital = q_money(d(base.get("committed_capital"), "0.00"))
    if isinstance(capital_ledger, dict) and isinstance(capital_ledger.get("allocations"), list):
        active_allocs = [
            d(a.get("committed_amount_aud") or a.get("amount_aud"), "0.00")
            for a in capital_ledger["allocations"]
            if isinstance(a, dict) and str(a.get("status") or "").lower() in {"active", "committed"}
        ]
        if active_allocs:
            committed_capital = q_money(sum(active_allocs, Decimal("0.00")))

    payouts_by_id: dict[str, dict[str, Any]] = {}
    ordered_payouts: list[dict[str, Any]] = []
    for p in existing_payouts:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("external_payout_id") or p.get("payout_id") or "").strip()
        if pid and pid not in payouts_by_id:
            payouts_by_id[pid] = dict(p)
            ordered_payouts.append(payouts_by_id[pid])

    pending_payouts_aud = Decimal("0.00")
    for raw in raw_payouts:
        if not isinstance(raw, dict):
            continue
        status = str(raw.get("status") or "").strip().lower()
        currency = normalize_currency(raw)
        amount = q_money(d(raw.get("amount"), "0.00"))
        fx_rate, fx_source = fx_rates.get(
            currency,
            (STATIC_FX_TO_AUD.get(currency, STATIC_FX_TO_AUD["USD"]), "STATIC_FALLBACK_RATE"),
        )
        amount_aud = q_money(amount * fx_rate)

        if status in {"payable", "pending"}:
            pending_payouts_aud = q_money(pending_payouts_aud + amount_aud)
            continue
        if status not in {"completed", "paid"}:
            continue

        ext_pid = str(raw.get("id") or "").strip()
        if not ext_pid:
            # Completed payouts from Gumroad always carry an id; guard just in case
            seed = f"{raw.get('created_at')}_{raw.get('processed_at')}_{amount}_{currency}"
            ext_pid = "payout_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]

        if ext_pid not in payouts_by_id:
            record = {
                "payout_id": f"pay_gumroad_{ext_pid}",
                "source": "gumroad",
                "external_payout_id": ext_pid,
                "status": "completed",
                "currency": currency,
                "amount": q_str(amount),
                "fx_rate_to_aud": r_str(fx_rate),
                "fx_source": fx_source,
                "amount_aud": q_str(amount_aud),
                "payment_processor": str(raw.get("payment_processor") or "unknown"),
                "created_at_aedt": to_aedt_iso(raw.get("created_at")),
                "processed_at_aedt": to_aedt_iso(raw.get("processed_at") or raw.get("created_at")),
                "epistemic_tier": "VERIFIED_API",
            }
            payouts_by_id[ext_pid] = record
            ordered_payouts.append(record)

    ordered_payouts.sort(
        key=lambda r: str(r.get("processed_at_aedt") or r.get("created_at_aedt") or ""),
        reverse=True,
    )

    total_payouts_received_aud = q_money(
        sum((d(p.get("amount_aud"), "0.00") for p in ordered_payouts), Decimal("0.00"))
    )
    total_operating_expenses_aud = q_money(
        sum(
            (d(e.get("amount_aud"), "0.00") for e in operating_expenses if isinstance(e, dict)),
            Decimal("0.00"),
        )
    )
    net_cash_balance_aud = q_money(total_payouts_received_aud - total_operating_expenses_aud)
    available_deployable_cash_aud = max(
        Decimal("0.00"),
        q_money(net_cash_balance_aud - cash_reserves - committed_capital),
    )

    return {
        "schema_version": "1.0.0",
        "timezone": "AEDT (UTC+11)",
        "last_updated_aedt": now_aedt_iso(),
        "payouts_received": ordered_payouts,
        "operating_expenses": operating_expenses,
        "cash_reserves": q_str(cash_reserves),
        "committed_capital": q_str(committed_capital),
        "total_payouts_received_aud": q_str(total_payouts_received_aud),
        "total_operating_expenses_aud": q_str(total_operating_expenses_aud),
        "net_cash_balance_aud": q_str(net_cash_balance_aud),
        "pending_payouts_aud": q_str(pending_payouts_aud),
        "available_deployable_cash_aud": q_str(available_deployable_cash_aud),
        "epistemic_notes": (
            "available_deployable_cash_aud reflects settled payouts_received minus "
            "operating_expenses, cash_reserves, and committed_capital. Unpaid gross sales "
            "and pending/payable balances are excluded."
        ),
    }


def classify_asset_economics(
    verified_revenue_aud: Decimal,
    verified_gross_aud: Decimal,
    verified_sales_count: int,
    refund_rate_pct: Decimal,
    net_operating_contribution_aud: Decimal,
    clicks: int,
    impressions: int,
) -> str:
    """
    Deterministic economic state classification:
      - ATTENTION_NO_CONVERSION: High organic traffic with 0 verified sales
      - PRODUCTIVE: Positive verified net revenue & contribution with healthy refund rate
      - UNDERPERFORMING: Sales with negative/zero contribution or excessive refunds, or low traffic with 0 sales
      - DORMANT: Zero sales and negligible traffic
    """
    if verified_sales_count == 0 and (
        clicks >= ATTENTION_CLICKS_THRESHOLD or impressions >= ATTENTION_IMPRESSIONS_THRESHOLD
    ):
        return "ATTENTION_NO_CONVERSION"

    if (
        verified_revenue_aud > Decimal("0.00")
        and net_operating_contribution_aud > Decimal("0.00")
        and refund_rate_pct <= MAX_HEALTHY_REFUND_RATE_PCT
    ):
        return "PRODUCTIVE"

    if verified_sales_count > 0 or verified_gross_aud > Decimal("0.00"):
        return "UNDERPERFORMING"

    if clicks > 0 or impressions >= MODERATE_TRAFFIC_IMPRESSIONS_THRESHOLD:
        return "UNDERPERFORMING"

    return "DORMANT"


def update_asset_portfolio_economics(
    portfolio_raw: Any,
    transactions: list[dict[str, Any]],
    cash_ledger: dict[str, Any],
    gumroad_products: list[dict[str, Any]],
) -> tuple[Any, list[dict[str, Any]]]:
    """
    Recompute verified revenue, sales count, refund rate, net contribution, and
    economic classification for every asset in asset_portfolio.json without
    destroying existing portfolio schema fields.
    """
    if isinstance(portfolio_raw, dict):
        if isinstance(portfolio_raw.get("assets"), list):
            assets = portfolio_raw["assets"]
            container_mode = "dict_assets"
        elif isinstance(portfolio_raw.get("items"), list):
            assets = portfolio_raw["items"]
            container_mode = "dict_items"
        else:
            assets = []
            container_mode = "dict_assets"
    elif isinstance(portfolio_raw, list):
        assets = portfolio_raw
        container_mode = "list"
    else:
        assets = []
        container_mode = "dict_assets"

    resolve_asset_id = build_asset_matcher(assets, gumroad_products)

    # Aggregate verified transactions by asset_id
    asset_tx_stats: dict[str, dict[str, Any]] = {}
    for tx in transactions:
        if not isinstance(tx, dict):
            continue
        tier = str(tx.get("epistemic_tier") or "")
        if tier not in {"VERIFIED_API", "MANUAL_VERIFIED"}:
            continue
        aid = tx.get("asset_id") or resolve_asset_id(
            str(tx.get("product_id") or ""),
            str(tx.get("product_name") or ""),
        )
        if not aid:
            continue
        bucket = asset_tx_stats.setdefault(
            aid,
            {
                "gross_aud": Decimal("0.00"),
                "fees_aud": Decimal("0.00"),
                "refunds_aud": Decimal("0.00"),
                "net_aud": Decimal("0.00"),
                "paid_sales_count": 0,
                "refund_tx_count": 0,
                "total_tx_count": 0,
            },
        )
        bucket["gross_aud"] = q_money(bucket["gross_aud"] + d(tx.get("gross_amount_aud")))
        bucket["fees_aud"] = q_money(bucket["fees_aud"] + d(tx.get("platform_fee_aud")))
        bucket["refunds_aud"] = q_money(bucket["refunds_aud"] + d(tx.get("refund_amount_aud")))
        bucket["net_aud"] = q_money(bucket["net_aud"] + d(tx.get("net_amount_aud")))
        bucket["total_tx_count"] += 1
        status = str(tx.get("status") or "").lower()
        if status in {"refunded", "chargeback"}:
            bucket["refund_tx_count"] += 1
        else:
            bucket["paid_sales_count"] += 1
            if status == "partially_refunded":
                bucket["refund_tx_count"] += 1

    # Map operating expenses explicitly attributed to an asset_id
    opex_by_asset: dict[str, Decimal] = {}
    for exp in cash_ledger.get("operating_expenses", []):
        if not isinstance(exp, dict):
            continue
        aid = exp.get("asset_id")
        if isinstance(aid, str) and aid.strip():
            opex_by_asset[aid.strip()] = q_money(
                opex_by_asset.get(aid.strip(), Decimal("0.00")) + d(exp.get("amount_aud"))
            )

    alerts: list[dict[str, Any]] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        aid = _extract_asset_id(asset)
        title = _extract_asset_title(asset)
        asset_type = str(asset.get("asset_type") or asset.get("type") or "unknown")
        clicks, impressions = _extract_asset_traffic(asset)

        stats = asset_tx_stats.get(
            aid,
            {
                "gross_aud": Decimal("0.00"),
                "fees_aud": Decimal("0.00"),
                "refunds_aud": Decimal("0.00"),
                "net_aud": Decimal("0.00"),
                "paid_sales_count": 0,
                "refund_tx_count": 0,
                "total_tx_count": 0,
            },
        )
        gross_aud = stats["gross_aud"]
        refunds_aud = stats["refunds_aud"]
        net_aud = stats["net_aud"]
        sales_count = int(stats["paid_sales_count"])

        if gross_aud > Decimal("0.00"):
            refund_rate_pct = q_money((refunds_aud / gross_aud) * HUNDRED)
        else:
            refund_rate_pct = Decimal("0.00")

        allocated_opex = opex_by_asset.get(aid, Decimal("0.00"))
        net_contribution_aud = q_money(net_aud - allocated_opex)

        classification = classify_asset_economics(
            verified_revenue_aud=net_aud,
            verified_gross_aud=gross_aud,
            verified_sales_count=sales_count,
            refund_rate_pct=refund_rate_pct,
            net_operating_contribution_aud=net_contribution_aud,
            clicks=clicks,
            impressions=impressions,
        )

        asset["verified_revenue_aud"] = q_str(net_aud)
        asset["verified_gross_revenue_aud"] = q_str(gross_aud)
        asset["verified_sales_count"] = sales_count
        asset["refund_rate_pct"] = q_str(refund_rate_pct)
        asset["net_operating_contribution_aud"] = q_str(net_contribution_aud)
        asset["economic_classification"] = classification
        asset["economics_updated_aedt"] = now_aedt_iso()

        if classification == "ATTENTION_NO_CONVERSION":
            alerts.append(
                {
                    "asset_id": aid,
                    "title": title,
                    "asset_type": asset_type,
                    "clicks": clicks,
                    "impressions": impressions,
                    "verified_sales_count": 0,
                    "alert_reason": (
                        f"High organic attention ({clicks} clicks, {impressions} impressions) "
                        "with 0 verified sales"
                    ),
                    "recommended_action": (
                        "Audit offer CTA visibility, product-market fit, and checkout friction"
                    ),
                }
            )

    alerts.sort(key=lambda x: (x["clicks"], x["impressions"]), reverse=True)

    if container_mode == "list":
        return assets, alerts

    updated_portfolio = dict(portfolio_raw) if isinstance(portfolio_raw, dict) else {}
    if container_mode == "dict_items":
        updated_portfolio["items"] = assets
    else:
        updated_portfolio["assets"] = assets
    updated_portfolio["economics_reconciled_aedt"] = now_aedt_iso()
    return updated_portfolio, alerts


def _compute_rollup_window(
    transactions: list[dict[str, Any]],
    start_date: Any | None,
    end_date: Any | None,
) -> dict[str, Any]:
    gross_aud = Decimal("0.00")
    fees_aud = Decimal("0.00")
    refunds_aud = Decimal("0.00")
    net_aud = Decimal("0.00")
    tx_count = 0
    paid_sales_count = 0
    refund_count = 0

    for tx in transactions:
        if not isinstance(tx, dict):
            continue
        if start_date is not None or end_date is not None:
            dt = parse_iso_aedt(tx.get("transaction_timestamp_aedt"))
            if dt is None:
                continue
            tx_d = dt.date()
            if start_date is not None and tx_d < start_date:
                continue
            if end_date is not None and tx_d > end_date:
                continue

        tx_count += 1
        status = str(tx.get("status") or "").lower()
        if status in {"refunded", "chargeback"}:
            refund_count += 1
        else:
            paid_sales_count += 1
            if status == "partially_refunded":
                refund_count += 1

        gross_aud = q_money(gross_aud + d(tx.get("gross_amount_aud")))
        fees_aud = q_money(fees_aud + d(tx.get("platform_fee_aud")))
        refunds_aud = q_money(refunds_aud + d(tx.get("refund_amount_aud")))
        net_aud = q_money(net_aud + d(tx.get("net_amount_aud")))

    return {
        "start_date_aedt": start_date.isoformat() if start_date else None,
        "end_date_aedt": end_date.isoformat() if end_date else None,
        "transaction_count": tx_count,
        "paid_sales_count": paid_sales_count,
        "refund_count": refund_count,
        "gross_aud": q_str(gross_aud),
        "fees_aud": q_str(fees_aud),
        "refunds_aud": q_str(refunds_aud),
        "net_revenue_aud": q_str(net_aud),
    }


def build_financial_overview(
    transactions_ledger: dict[str, Any],
    cash_ledger: dict[str, Any],
    alerts: list[dict[str, Any]],
    integration_health: dict[str, Any],
    previous_overview: dict[str, Any] | None = None,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    ref_now = (reference_now or now_aedt()).astimezone(AEDT)
    today = ref_now.date()
    txs = [t for t in transactions_ledger.get("transactions", []) if isinstance(t, dict)]

    # Revenue by product
    product_buckets: dict[str, dict[str, Any]] = {}
    epistemic_totals: dict[str, dict[str, Any]] = {}

    for tx in txs:
        tier = str(tx.get("epistemic_tier") or "VERIFIED_API")
        et = epistemic_totals.setdefault(
            tier,
            {"count": 0, "net_revenue_aud": Decimal("0.00")},
        )
        et["count"] += 1
        et["net_revenue_aud"] = q_money(et["net_revenue_aud"] + d(tx.get("net_amount_aud")))

        pid = str(tx.get("product_id") or tx.get("product_name") or "unknown")
        pb = product_buckets.setdefault(
            pid,
            {
                "product_id": str(tx.get("product_id") or ""),
                "product_name": str(tx.get("product_name") or "Unknown Product"),
                "asset_id": tx.get("asset_id"),
                "sales_count": 0,
                "refund_count": 0,
                "gross_aud": Decimal("0.00"),
                "fees_aud": Decimal("0.00"),
                "refunds_aud": Decimal("0.00"),
                "net_revenue_aud": Decimal("0.00"),
            },
        )
        if not pb["asset_id"] and tx.get("asset_id"):
            pb["asset_id"] = tx.get("asset_id")
        status = str(tx.get("status") or "").lower()
        if status in {"refunded", "chargeback"}:
            pb["refund_count"] += 1
        else:
            pb["sales_count"] += 1
            if status == "partially_refunded":
                pb["refund_count"] += 1

        pb["gross_aud"] = q_money(pb["gross_aud"] + d(tx.get("gross_amount_aud")))
        pb["fees_aud"] = q_money(pb["fees_aud"] + d(tx.get("platform_fee_aud")))
        pb["refunds_aud"] = q_money(pb["refunds_aud"] + d(tx.get("refund_amount_aud")))
        pb["net_revenue_aud"] = q_money(pb["net_revenue_aud"] + d(tx.get("net_amount_aud")))

    all_time_rollup = _compute_rollup_window(txs, None, None)
    total_net_aud = d(all_time_rollup["net_revenue_aud"])

    revenue_by_product: list[dict[str, Any]] = []
    for pb in product_buckets.values():
        gross_p = pb["gross_aud"]
        refund_rate = (
            q_money((pb["refunds_aud"] / gross_p) * HUNDRED)
            if gross_p > Decimal("0.00")
            else Decimal("0.00")
        )
        share_pct = (
            q_money((pb["net_revenue_aud"] / total_net_aud) * HUNDRED)
            if total_net_aud > Decimal("0.00") and pb["net_revenue_aud"] > Decimal("0.00")
            else Decimal("0.00")
        )
        revenue_by_product.append(
            {
                "product_id": pb["product_id"],
                "product_name": pb["product_name"],
                "asset_id": pb["asset_id"],
                "sales_count": pb["sales_count"],
                "refund_count": pb["refund_count"],
                "refund_rate_pct": q_str(refund_rate),
                "gross_aud": q_str(pb["gross_aud"]),
                "fees_aud": q_str(pb["fees_aud"]),
                "refunds_aud": q_str(pb["refunds_aud"]),
                "net_revenue_aud": q_str(pb["net_revenue_aud"]),
                "share_of_net_revenue_pct": q_str(share_pct),
            }
        )

    revenue_by_product.sort(key=lambda item: d(item["net_revenue_aud"]), reverse=True)
    top1_pct = (
        revenue_by_product[0]["share_of_net_revenue_pct"]
        if revenue_by_product and total_net_aud > Decimal("0.00")
        else "0.00"
    )

    sales_ok = integration_health.get("sales_api", {}).get("status") == "OK"
    last_verified_sync_aedt = (
        ref_now.isoformat(timespec="seconds")
        if sales_ok
        else (
            previous_overview.get("last_verified_sync_aedt")
            if isinstance(previous_overview, dict)
            else None
        )
    )

    epistemic_summary = {
        tier: {
            "count": info["count"],
            "net_revenue_aud": q_str(info["net_revenue_aud"]),
        }
        for tier, info in sorted(epistemic_totals.items())
    }

    return {
        "schema_version": "1.0.0",
        "timezone": "AEDT (UTC+11)",
        "last_run_aedt": ref_now.isoformat(timespec="seconds"),
        "last_verified_sync_aedt": last_verified_sync_aedt,
        "integration_health": integration_health,
        "daily": _compute_rollup_window(txs, today, today),
        "weekly": _compute_rollup_window(txs, today - timedelta(days=6), today),
        "monthly": _compute_rollup_window(txs, today - timedelta(days=29), today),
        "all_time": all_time_rollup,
        "available_cash_aud": cash_ledger.get("available_deployable_cash_aud", "0.00"),
        "pending_payouts_aud": cash_ledger.get("pending_payouts_aud", "0.00"),
        "revenue_by_product": revenue_by_product,
        "revenue_concentration_top1_pct": top1_pct,
        "attention_without_purchase_alerts": alerts,
        "epistemic_summary": epistemic_summary,
    }


def run_reconciliation(
    repo_root: Path | None = None,
    gumroad_token: str | None = None,
    client: GumroadClient | None = None,
    fx_rates: dict[str, tuple[Decimal, str]] | None = None,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    root = repo_root or resolve_project_root()
    ledgers_dir = root / "data" / "ledgers"

    tx_ledger_path = ledgers_dir / "transactions_ledger.json"
    cash_ledger_path = ledgers_dir / "cash_ledger.json"
    overview_path = ledgers_dir / "financial_overview.json"
    portfolio_path = ledgers_dir / "asset_portfolio.json"
    capital_path = ledgers_dir / "capital_ledger.json"

    existing_tx_ledger = read_json_safe(tx_ledger_path)
    existing_cash_ledger = read_json_safe(cash_ledger_path)
    previous_overview = read_json_safe(overview_path)
    portfolio_raw = read_json_safe(portfolio_path, default={"assets": []})
    capital_ledger = read_json_safe(capital_path)

    token = (
        gumroad_token
        if gumroad_token is not None
        else os.getenv("GUMROAD_ACCESS_TOKEN", "")
    ).strip()

    raw_sales: list[dict[str, Any]] = []
    raw_products: list[dict[str, Any]] = []
    raw_payouts: list[dict[str, Any]] = []

    if not token and client is None:
        integration_health = {
            "gumroad_token_configured": False,
            "sales_api": {
                "status": "SKIPPED_NO_TOKEN",
                "http_status": None,
                "message": "GUMROAD_ACCESS_TOKEN not set; preserved existing ledgers",
                "records_fetched": 0,
            },
            "products_api": {
                "status": "SKIPPED_NO_TOKEN",
                "http_status": None,
                "message": "GUMROAD_ACCESS_TOKEN not set",
                "records_fetched": 0,
            },
            "payouts_api": {
                "status": "SKIPPED_NO_TOKEN",
                "http_status": None,
                "message": "GUMROAD_ACCESS_TOKEN not set",
                "records_fetched": 0,
            },
        }
    else:
        api_client = client or GumroadClient(token)
        raw_sales, sales_health = api_client.fetch_sales()
        raw_products, products_health = api_client.fetch_products()
        raw_payouts, payouts_health = api_client.fetch_payouts()
        integration_health = {
            "gumroad_token_configured": True,
            "sales_api": sales_health,
            "products_api": products_health,
            "payouts_api": payouts_health,
        }

    # Resolve FX rates for all currencies seen in sales & payouts
    currencies_needed: set[str] = {"AUD", "USD"}
    for item in raw_sales + raw_payouts:
        if isinstance(item, dict):
            currencies_needed.add(normalize_currency(item))

    resolved_fx = fx_rates or fetch_fx_rates_to_aud(currencies_needed)

    # Extract asset list for product-to-asset matching
    if isinstance(portfolio_raw, dict):
        portfolio_assets = (
            portfolio_raw.get("assets")
            if isinstance(portfolio_raw.get("assets"), list)
            else (
                portfolio_raw.get("items")
                if isinstance(portfolio_raw.get("items"), list)
                else []
            )
        )
    elif isinstance(portfolio_raw, list):
        portfolio_assets = portfolio_raw
    else:
        portfolio_assets = []

    resolve_asset_id = build_asset_matcher(portfolio_assets, raw_products)

    incoming_txs = [
        normalize_gumroad_sale(s, resolved_fx, resolve_asset_id)
        for s in raw_sales
        if isinstance(s, dict)
    ]

    merged_tx_ledger, merge_stats = merge_transactions_ledger(existing_tx_ledger, incoming_txs)
    reconciled_cash_ledger = reconcile_cash_ledger(
        existing_cash_ledger,
        raw_payouts,
        resolved_fx,
        capital_ledger=capital_ledger,
    )
    updated_portfolio, alerts = update_asset_portfolio_economics(
        portfolio_raw,
        merged_tx_ledger["transactions"],
        reconciled_cash_ledger,
        raw_products,
    )
    overview = build_financial_overview(
        merged_tx_ledger,
        reconciled_cash_ledger,
        alerts,
        integration_health,
        previous_overview=previous_overview,
        reference_now=reference_now,
    )

    atomic_write_json(tx_ledger_path, merged_tx_ledger)
    atomic_write_json(cash_ledger_path, reconciled_cash_ledger)
    atomic_write_json(overview_path, overview)
    if portfolio_path.exists() or portfolio_assets:
        atomic_write_json(portfolio_path, updated_portfolio)

    return {
        "merge_stats": merge_stats,
        "overview": overview,
        "transactions_count": len(merged_tx_ledger["transactions"]),
        "alerts_count": len(alerts),
    }


def main() -> int:
    summary = run_reconciliation()
    ov = summary["overview"]
    print(
        json.dumps(
            {
                "status": "OK",
                "last_run_aedt": ov["last_run_aedt"],
                "last_verified_sync_aedt": ov["last_verified_sync_aedt"],
                "transactions_count": summary["transactions_count"],
                "merge_stats": summary["merge_stats"],
                "all_time_net_revenue_aud": ov["all_time"]["net_revenue_aud"],
                "available_cash_aud": ov["available_cash_aud"],
                "alerts_count": summary["alerts_count"],
                "sales_api_status": ov["integration_health"]["sales_api"]["status"],
                "payouts_api_status": ov["integration_health"]["payouts_api"]["status"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

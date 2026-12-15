from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_extractor import extract_article, parse_llms_txt

LOG_PATH = Path("syndication_log.json")
DEVTO_ENDPOINT = "https://dev.to/api/articles"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def load_log() -> dict:
    if LOG_PATH.exists():
        try:
            data = json.loads(LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                published = data.get("published") if isinstance(data.get("published"), list) else []
                drafts = data.get("drafts") if isinstance(data.get("drafts"), list) else []
                return {"published": published, "drafts": drafts}
        except Exception:
            pass
    return {"published": [], "drafts": []}


def save_log(log_data: dict) -> None:
    payload = {
        "published": log_data.get("published", []),
        "drafts": log_data.get("drafts", []),
    }
    LOG_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _sanitize_tags(raw_tags: list[str]) -> list[str]:
    clean: list[str] = []
    for tag in raw_tags:
        norm = re.sub(r"[^a-z0-9]", "", tag.lower())[:30]
        if norm and norm not in clean:
            clean.append(norm)
        if len(clean) == 4:
            break
    return clean or ["webdev", "programming"]


def _latest_activity_timestamp(log_data: dict) -> datetime | None:
    timestamps: list[datetime] = []
    for bucket, field in (("published", "published_at"), ("drafts", "created_at")):
        for item in log_data.get(bucket, []):
            raw = item.get(field) or item.get("published_at") or item.get("created_at")
            if not raw:
                continue
            try:
                dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                timestamps.append(dt)
            except ValueError:
                continue
    return max(timestamps) if timestamps else None


def build_devto_payload(article: dict) -> dict:
    body = article["body_markdown"]
    if _env_bool("DEVTO_DISCLOSE_AI_ASSISTED", default=False):
        body += (
            "\n\n---\n\n"
            "*Disclosure: Portions of this reference material were drafted with AI assistance "
            "and verified against our static documentation.*"
        )

    publish_live = (
        os.environ.get("DEVTO_PUBLISH_MODE", "draft").strip().lower() == "live"
        and _env_bool("DEVTO_ALLOW_AUTO_PUBLISH", default=False)
    )

    return {
        "article": {
            "title": article["title"],
            "published": publish_live,
            "description": article["description"],
            "body_markdown": body,
            "tags": _sanitize_tags(article["tags"]),
            "canonical_url": article["canonical_url"],
        }
    }


def post_to_devto(api_key: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        DEVTO_ENDPOINT,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/vnd.forem.api-v1+json",
            "api-key": api_key,
            "User-Agent": "FMMediaEnterprises-DevtoAdapter/2.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(dry_run_override: bool | None = None) -> None:
    dry_run = _env_bool("DEVTO_DRY_RUN", default=False) if dry_run_override is None else dry_run_override
    if not dry_run and not _env_bool("DEVTO_SYNDICATION_ENABLED", default=False):
        print("Dev.to adapter disabled (set DEVTO_SYNDICATION_ENABLED=true to enable).")
        return

    api_key = os.environ.get("DEVTO_API_KEY", "").strip()
    if not dry_run and not api_key:
        print("DEVTO_API_KEY not configured; skipping cleanly.")
        return

    entries = parse_llms_txt()
    if not entries:
        print("No entries found in llms.txt; nothing to process.")
        return

    log_data = load_log()
    min_days = _env_int("DEVTO_MIN_DAYS_BETWEEN_POSTS", 7)
    latest_ts = _latest_activity_timestamp(log_data)
    if not dry_run and latest_ts is not None and min_days > 0:
        elapsed = datetime.now(timezone.utc) - latest_ts
        if elapsed < timedelta(days=min_days):
            remaining = timedelta(days=min_days) - elapsed
            print(
                f"Cooldown active ({elapsed.days}d elapsed; minimum {min_days}d). "
                f"Next eligible run in ~{remaining.days}d {remaining.seconds // 3600}h."
            )
            return

    seen_urls = {
        item["canonical_url"]
        for bucket in ("published", "drafts")
        for item in log_data.get(bucket, [])
        if isinstance(item, dict) and item.get("canonical_url")
    }

    allowed_sections = {
        s.strip().lower()
        for s in os.environ.get("DEVTO_ALLOWED_SECTIONS", "wiki").split(",")
        if s.strip()
    }
    eligible_entries = [e for e in entries if e["section"] in allowed_sections]
    ordered = (
        [e for e in eligible_entries if e["section"] == "wiki"]
        + [e for e in eligible_entries if e["section"] != "wiki"]
    )
    min_words = _env_int("DEVTO_MIN_BODY_WORDS", 150)

    chosen_article: dict | None = None
    for candidate in ordered:
        if candidate["url"] in seen_urls:
            continue
        extracted = extract_article(candidate, min_words=min_words)
        if extracted is not None:
            chosen_article = extracted
            break

    if not chosen_article:
        print("No eligible high-substance entries found for Dev.to.")
        return

    payload = build_devto_payload(chosen_article)

    if dry_run:
        art = payload["article"]
        print("=== DRY RUN (no Dev.to API call sent) ===")
        print(f"Title: {art['title']}")
        print(f"Published: {art['published']} | Tags: {art['tags']}")
        print(f"Canonical: {art['canonical_url']}")
        print(f"Word count: {chosen_article['word_count']}")
        print("--- Body Preview (first 800 chars) ---")
        print(art["body_markdown"][:800])
        return

    try:
        result = post_to_devto(api_key, payload)
        devto_url = result.get("url", "")
        article_id = result.get("id")
        is_live = bool(payload["article"]["published"])
        bucket = "published" if is_live else "drafts"
        ts_key = "published_at" if is_live else "created_at"

        log_data[bucket].append(
            {
                "id": article_id,
                "canonical_url": chosen_article["canonical_url"],
                "devto_url": devto_url,
                "title": chosen_article["title"],
                "status": "published" if is_live else "draft",
                ts_key: datetime.now(timezone.utc).isoformat(),
            }
        )
        save_log(log_data)
        action = "Published" if is_live else "Created draft"
        print(f"{action} '{chosen_article['title']}' -> {devto_url}")
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        print(f"Dev.to API HTTP {err.code}: {detail}")
        if err.code in {401, 403, 429}:
            print("Halting cleanly due to auth/moderation/rate-limit response.")
    except Exception as exc:
        print(f"Dev.to adapter skipped due to network/runtime error: {exc}")


if __name__ == "__main__":
    arg_parser = argparse.ArgumentParser(description="Standalone Dev.to draft adapter")
    arg_parser.add_argument("--dry-run", action="store_true", help="Preview extracted article without calling API")
    args = arg_parser.parse_args()
    main(dry_run_override=True if args.dry_run else None)

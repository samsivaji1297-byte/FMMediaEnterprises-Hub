import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub"
OFFER_URL = f"{BASE_URL}/go/compression/"
PARTNERS_URL = f"{BASE_URL}/partners/"
LLMS_TXT_PATH = Path("llms.txt")
LOG_PATH = Path("syndication_log.json")
DEVTO_ENDPOINT = "https://dev.to/api/articles"


def load_log() -> dict:
    if LOG_PATH.exists():
        try:
            data = json.loads(LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("published"), list):
                return data
        except Exception:
            pass
    return {"published": []}


def save_log(log_data: dict) -> None:
    LOG_PATH.write_text(json.dumps(log_data, indent=2) + "\n", encoding="utf-8")


def parse_llms_txt() -> list[dict]:
    if not LLMS_TXT_PATH.exists():
        return []
    content = LLMS_TXT_PATH.read_text(encoding="utf-8")
    section = "general"
    entries = []
    pattern = re.compile(r"^- \[([^\]]+)\]\((https?://[^\)]+)\):\s*(.+)$")

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            lower = line.lower()
            if "wiki" in lower:
                section = "wiki"
            elif "tool" in lower or "diagnostic" in lower:
                section = "tool"
            else:
                section = "general"
            continue

        match = pattern.match(line)
        if match:
            title, url, summary = match.groups()
            entries.append(
                {
                    "title": title.strip(),
                    "url": url.strip(),
                    "summary": summary.strip(),
                    "section": section,
                }
            )
    return entries


def build_article_payload(entry: dict) -> dict:
    title = entry["title"]
    url = entry["url"]
    summary = entry["summary"]
    is_wiki = entry["section"] == "wiki" or "/wiki/" in url

    if is_wiki:
        article_title = f"{title}: Canonical Specification & Execution Benchmarks"
        tags = ["productivity", "architecture", "automation", "webdev"]
        body_markdown = f"""## Overview

{summary}

This specification is part of the **FM Frameworks Canonical Reference Wiki**, designed for solo operators and builders running zero-overhead, high-leverage digital systems.

## Why It Matters in Practice

Most digital builders stall because they over-engineer infrastructure before validating execution velocity. Standardizing definitions, formulas, and operational benchmarks keeps every build sprint bounded and measurable.

- **Canonical Reference & Benchmarks:** [{title}]({url})
- **Interactive Execution Tools:** [Explore the FM Media Enterprises Hub]({BASE_URL}/)
- **Flagship Execution Protocol:** [The Compression System]({OFFER_URL}?utm_source=devto&utm_medium=syndication&utm_campaign=wiki)

---

*Originally published at [{url}]({url}).*
"""
    else:
        article_title = f"Free Interactive Utility: {title}"
        tags = ["webdev", "tools", "productivity", "javascript"]
        body_markdown = f"""## What This Utility Solves

{summary}

Built as a lightweight, zero-login browser utility inside the **FM Media Enterprises Hub**, it gives builders and creators an instant diagnostic without bloated dashboards.

## Key Capabilities

- **Instant Browser Execution:** Zero signups, zero paywalls, static HTML/JS speed.
- **Embeddable With Affiliate Pass-Through:** Creators can embed this calculator directly into their own sites or newsletters via the [Partner Syndicate]({PARTNERS_URL}).

### Launch the Live Tool

- **Direct Tool URL:** [{title}]({url})
- **Canonical Reference Wiki:** [FM Frameworks Specs]({BASE_URL}/wiki/)
- **Full 90-Minute Build System:** [The Compression System]({OFFER_URL}?utm_source=devto&utm_medium=syndication&utm_campaign=tool)

---

*Originally published at [{url}]({url}).*
"""

    return {
        "article": {
            "title": article_title[:120],
            "published": True,
            "body_markdown": body_markdown,
            "tags": tags[:4],
            "canonical_url": url,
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
            "User-Agent": "FMMediaEnterprises-Syndicator/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    api_key = os.environ.get("DEVTO_API_KEY", "").strip()
    if not api_key:
        print("DEVTO_API_KEY not configured; skipping syndication cleanly.")
        return

    entries = parse_llms_txt()
    if not entries:
        print("No entries found in llms.txt; nothing to syndicate.")
        return

    log_data = load_log()
    already_published = {item["canonical_url"] for item in log_data["published"] if "canonical_url" in item}

    # Prioritize canonical /wiki/ entries first, then /tools/
    ordered = [e for e in entries if e["section"] == "wiki"] + [e for e in entries if e["section"] != "wiki"]
    target = next((e for e in ordered if e["url"] not in already_published), None)

    if not target:
        print("All current llms.txt entries have already been syndicated to Dev.to.")
        return

    payload = build_article_payload(target)
    try:
        result = post_to_devto(api_key, payload)
        devto_url = result.get("url", "")
        log_data["published"].append(
            {
                "canonical_url": target["url"],
                "devto_url": devto_url,
                "title": target["title"],
                "published_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        save_log(log_data)
        print(f"Syndicated '{target['title']}' -> {devto_url} (canonical: {target['url']})")
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        print(f"Dev.to API HTTP {err.code}: {detail}")
    except Exception as exc:
        print(f"Syndication skipped due to network/runtime error: {exc}")


if __name__ == "__main__":
    main()

import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FMMediaAmbushBot/1.0)"}

TRENDS_FEEDS = [
    ("US", "https://trends.google.com/trending/rss?geo=US"),
    ("AU", "https://trends.google.com/trending/rss?geo=AU"),
]

SUBREDDITS = ["SaaS", "Entrepreneur", "AusFinance", "productivity"]


def fetch_url(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def harvest_google_trends():
    signals = []
    ns = {"ht": "https://trends.google.com/trending/rss"}
    for geo, url in TRENDS_FEEDS:
        try:
            raw = fetch_url(url)
            root = ET.fromstring(raw)
            for item in root.findall(".//item"):
                title = (item.findtext("title") or "").strip()
                traffic = (item.findtext("ht:approx_traffic", namespaces=ns) or "").strip()
                news_titles = [
                    n.text.strip()
                    for n in item.findall(".//ht:news_item_title", namespaces=ns)
                    if n.text
                ]
                if title:
                    signals.append({
                        "source": f"google_trends_{geo}",
                        "query": title,
                        "velocity": traffic,
                        "catalyst_context": " | ".join(news_titles[:3]),
                    })
        except Exception as e:
            print(f"[WARN] Trends {geo} failed: {e}")
    return signals


def harvest_reddit_rising():
    signals = []
    for sub in SUBREDDITS:
        url = f"https://www.reddit.com/r/{sub}/rising.json?limit=10"
        try:
            data = json.loads(fetch_url(url))
            for child in data.get("data", {}).get("children", []):
                post = child.get("data", {})
                title = post.get("title", "").strip()
                selftext = (post.get("selftext") or "")[:300].strip()
                score = post.get("score", 0)
                if title and score >= 5:
                    signals.append({
                        "source": f"reddit_r_{sub}",
                        "query": title,
                        "velocity": f"score:{score}",
                        "catalyst_context": selftext,
                    })
        except Exception as e:
            print(f"[WARN] Reddit r/{sub} failed: {e}")
    return signals


def harvest_hacker_news():
    signals = []
    url = "https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=points>25&hitsPerPage=15"
    try:
        data = json.loads(fetch_url(url))
        for hit in data.get("hits", []):
            title = (hit.get("title") or "").strip()
            points = hit.get("points", 0)
            if title:
                signals.append({
                    "source": "hacker_news",
                    "query": title,
                    "velocity": f"points:{points}",
                    "catalyst_context": hit.get("url") or "",
                })
    except Exception as e:
        print(f"[WARN] HN failed: {e}")
    return signals


def load_existing_slugs(registry_path="tools/registry.json"):
    if not os.path.exists(registry_path):
        return set()
    try:
        with open(registry_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data if isinstance(data, list) else data.get("tools", [])
        return {item.get("slug", "") for item in items}
    except Exception:
        return set()


def main():
    all_signals = []
    all_signals.extend(harvest_google_trends())
    all_signals.extend(harvest_reddit_rising())
    all_signals.extend(harvest_hacker_news())

    existing_slugs = load_existing_slugs()
    deduped = []
    seen = set()

    for s in all_signals:
        slug_guess = re.sub(r"[^a-z0-9]+", "-", s["query"].lower()).strip("-")[:60]
        if not slug_guess or slug_guess in seen or slug_guess in existing_slugs:
            continue
        seen.add(slug_guess)
        s["candidate_slug"] = slug_guess
        deduped.append(s)

    os.makedirs("data", exist_ok=True)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(deduped),
        "signals": deduped,
    }
    with open("data/ambush_candidates.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print(f"[OK] Saved {len(deduped)} unique ambush candidates.")


if __name__ == "__main__":
    main()

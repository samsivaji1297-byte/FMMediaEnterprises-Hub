import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "")
SITE_HOST = "samsivaji1297-byte.github.io"
BASE_URL = f"https://{SITE_HOST}/FMMediaEnterprises-Hub"
CTA_URL = f"{BASE_URL}/go/compression/?wanted=true&utm_source=ambush_tool"

AMBUSH_SUBDIR = "tools/ambush"
AMBUSH_URL_PREFIX = f"{BASE_URL}/{AMBUSH_SUBDIR}"

FAST_MODEL = "openai/gpt-oss-20b"
HEAVY_MODEL = "openai/gpt-oss-120b"
MAX_NEW_TOOLS_PER_RUN = 2
AMBUSH_MAX_AGE_DAYS = 21

USER_AGENT = "Mozilla/5.0 (compatible; FMMediaAmbushBot/1.0)"


def call_groq(model, system_prompt, user_prompt, json_mode=False, temperature=0.3, max_tokens=8192):
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Groq HTTP {e.code}: {err_body}") from e


def clean_html_output(raw_text):
    text = (raw_text or "").strip()
    text = re.sub(r"^```(?:html)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()
    idx = text.lower().find("<!doctype html")
    if idx == -1:
        idx = text.lower().find("<html")
    if idx > 0:
        text = text[idx:]
    return text


def gatekeeper_filter(signals):
    sys_prompt = (
        "You are a strict niche gatekeeper for FM Media Enterprises. "
        "ONLY approve signals directly within: mindset, personal productivity, focus/attention, "
        "habit/identity execution, daily routines, time/energy bottlenecks, or practical solo-operator "
        "workflows where an interactive browser calculator, diagnostic, or tracker helps. "
        "STRICTLY REJECT data breaches, cybersecurity news, tax/legislation/politics, crypto/stock price "
        "spikes, generic hardware/GPU specs, celebrity news, or broad news that lacks a clear "
        "mindset or productivity angle. Return an empty list if no signal fits well. "
        "Return valid JSON only: "
        '{"approved": [{"candidate_slug": "...", "tool_title": "...", "target_keyword": "...", "angle": "..."}]}'
    )
    raw = call_groq(FAST_MODEL, sys_prompt, json.dumps(signals[:25]), json_mode=True, temperature=0.1, max_tokens=2048)
    parsed = json.loads(raw)
    return parsed.get("approved", [])[:MAX_NEW_TOOLS_PER_RUN]


def build_metadata_and_threads(candidate, original_signal):
    sys_prompt = (
        "Generate concise metadata and a 4-post Meta Threads narrative for a mindset or productivity "
        "micro-utility landing page. "
        "Threads rules: NO hashtags, NO markdown asterisks or bold syntax, plain conversational text, "
        "post 1 opens with a sharp first-principles hook, posts 2-3 share practical mechanics, and "
        "post 4 sets up the diagnostic link. "
        "Return valid JSON only: "
        '{"meta_description": "...", "threads_posts": ["post 1", "post 2", "post 3", "post 4"]}'
    )
    raw = call_groq(
        FAST_MODEL,
        sys_prompt,
        json.dumps({"approved": candidate, "raw_signal": original_signal}),
        json_mode=True,
        temperature=0.35,
        max_tokens=2048,
    )
    return json.loads(raw)


def build_standalone_html(candidate, meta_description, tool_url, original_signal):
    sys_prompt = (
        "Output ONLY a complete, valid, standalone single-file HTML5 document (no markdown fences, no commentary). "
        "Theme: dark charcoal #121212 background, #1E1E1E cards, #F5F5F5 text, #0066FF electric blue "
        "accents, mobile-responsive layout, zero external JS libraries. "
        "Include: "
        "1) JSON-LD SoftwareApplication schema in <head> with exact 'url': '" + tool_url + "' (never use example.com). "
        "2) Interactive inputs/sliders with live JS calculation updates. "
        "3) Static semantic HTML explanation, formula/breakdown table, and FAQ readable without executing JS. "
        "4) Primary CTA button/link pointing to '" + CTA_URL + "' to upgrade with The Compression System."
    )
    user_prompt = json.dumps({
        "tool_title": candidate.get("tool_title"),
        "target_keyword": candidate.get("target_keyword"),
        "angle": candidate.get("angle"),
        "meta_description": meta_description,
        "tool_url": tool_url,
        "raw_signal": original_signal,
    })
    raw_html = call_groq(HEAVY_MODEL, sys_prompt, user_prompt, json_mode=False, temperature=0.3, max_tokens=8192)
    return clean_html_output(raw_html)


def load_registry(path="tools/registry.json"):
    if not os.path.exists(path):
        return [], "list"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data, "list"
        if isinstance(data, dict) and isinstance(data.get("tools"), list):
            return data["tools"], "dict"
    except Exception as e:
        print(f"[WARN] Could not parse {path}: {e}")
    return [], "list"


def save_registry(items, container_type, path="tools/registry.json"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    payload = {"tools": items} if container_type == "dict" else items
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def is_expired_ambush(item, now):
    if item.get("origin") != "ambush":
        return False
    created_str = item.get("created_at")
    if not created_str:
        return False
    try:
        created_dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)
        return (now - created_dt) > timedelta(days=AMBUSH_MAX_AGE_DAYS)
    except Exception:
        return False


def get_ambush_file_path(item):
    rel_path = item.get("path")
    if rel_path:
        return rel_path
    slug = item.get("slug", "")
    return f"{AMBUSH_SUBDIR}/{slug}.html" if slug else ""


def get_ambush_url(item):
    url = item.get("url")
    if url:
        return url
    slug = item.get("slug", "")
    return f"{AMBUSH_URL_PREFIX}/{slug}.html" if slug else ""


def merge_and_prune_registry(existing_items, new_ambush_items):
    now = datetime.now(timezone.utc)
    expired_items = []
    active_items = []

    for item in existing_items:
        if is_expired_ambush(item, now):
            expired_items.append(item)
            continue
        active_items.append(item)

    by_slug = {item.get("slug"): item for item in active_items if item.get("slug")}
    for new_item in new_ambush_items:
        by_slug[new_item["slug"]] = new_item

    merged = list(by_slug.values())

    expected_min = max(0, len(existing_items) - len(expired_items))
    if len(merged) < expected_min:
        print(f"[GUARD] Registry merge count ({len(merged)}) below expected min ({expected_min}); keeping existing items.")
        kept_slugs = {x.get("slug") for x in merged if x.get("slug")}
        for item in existing_items:
            s = item.get("slug")
            if s and s not in kept_slugs and item not in expired_items:
                merged.append(item)
                kept_slugs.add(s)

    expired_urls = []
    for item in expired_items:
        file_path = get_ambush_file_path(item)
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
            print(f"[PRUNE] Removed expired ambush tool: {file_path}")
        url = get_ambush_url(item)
        if url:
            expired_urls.append(url)

    return merged, expired_urls


def update_sitemap_additively(active_ambush_urls, expired_ambush_urls, sitemap_path="sitemap.xml"):
    ns_uri = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns_uri)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    entries = {}
    if os.path.exists(sitemap_path):
        try:
            tree = ET.parse(sitemap_path)
            root = tree.getroot()
            for url_el in root.findall(f"{{{ns_uri}}}url"):
                loc_el = url_el.find(f"{{{ns_uri}}}loc")
                lastmod_el = url_el.find(f"{{{ns_uri}}}lastmod")
                if loc_el is not None and loc_el.text:
                    loc = loc_el.text.strip()
                    lastmod = lastmod_el.text.strip() if (lastmod_el is not None and lastmod_el.text) else today
                    entries[loc] = lastmod
        except Exception as e:
            print(f"[WARN] Could not parse existing {sitemap_path}: {e}")

    prior_count = len(entries)
    entries.setdefault(f"{BASE_URL}/", today)
    entries.setdefault(f"{BASE_URL}/tools/", today)

    for url in expired_ambush_urls:
        entries.pop(url, None)

    for url in active_ambush_urls:
        entries[url] = today

    min_expected = max(0, prior_count - len(expired_ambush_urls))
    if len(entries) < min_expected:
        print(f"[GUARD] Sitemap URL count ({len(entries)}) dropped unexpectedly; aborting sitemap write.")
        return len(entries)

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="{ns_uri}">',
    ]
    for loc, lastmod in entries.items():
        lines.append(f"  <url><loc>{loc}</loc><lastmod>{lastmod}</lastmod></url>")
    lines.append("</urlset>")

    with open(sitemap_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(entries)


def ping_indexnow(urls):
    if not INDEXNOW_KEY or not urls:
        return "skipped"
    endpoint = "https://api.indexnow.org/indexnow"
    payload = {
        "host": SITE_HOST,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{BASE_URL}/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }
    try:
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": USER_AGENT,
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[OK] IndexNow status: {resp.status}")
            return str(resp.status)
    except Exception as e:
        print(f"[WARN] IndexNow ping failed: {e}")
        return f"failed ({e})"


def main():
    if not GROQ_API_KEY:
        print("[ERROR] Missing GROQ_API_KEY")
        return

    candidates_path = "data/ambush_candidates.json"
    if not os.path.exists(candidates_path):
        print(f"[INFO] No {candidates_path} found; nothing to compile.")
        return

    with open(candidates_path, "r", encoding="utf-8") as f:
        candidates = json.load(f).get("signals", [])

    existing_registry, container_type = load_registry("tools/registry.json")
    approved = gatekeeper_filter(candidates) if candidates else []
    print(f"[INFO] Gatekeeper approved {len(approved)} ambush targets.")

    signal_lookup = {s["candidate_slug"]: s for s in candidates}
    new_urls = []
    new_ambush_items = []
    now_iso = datetime.now(timezone.utc).isoformat()

    threads_queue = []
    queue_path = "data/ambush_threads_queue.json"
    if os.path.exists(queue_path):
        try:
            with open(queue_path, "r", encoding="utf-8") as f:
                threads_queue = json.load(f)
        except Exception:
            threads_queue = []

    os.makedirs(AMBUSH_SUBDIR, exist_ok=True)

    for item in approved:
        slug = re.sub(r"[^a-z0-9-]+", "-", item.get("candidate_slug", "").lower()).strip("-")[:65]
        if not slug:
            continue
        raw_sig = signal_lookup.get(item.get("candidate_slug"), {})
        rel_file = f"{AMBUSH_SUBDIR}/{slug}.html"
        tool_url = f"{AMBUSH_URL_PREFIX}/{slug}.html"

        try:
            meta = build_metadata_and_threads(item, raw_sig)
            meta_desc = meta.get("meta_description", item.get("angle", ""))
            html_code = build_standalone_html(item, meta_desc, tool_url, raw_sig)

            if "<!doctype html" not in html_code.lower() and "<html" not in html_code.lower():
                print(f"[WARN] Invalid HTML output for {slug}; skipping.")
                continue

            with open(rel_file, "w", encoding="utf-8") as f:
                f.write(html_code)

            new_urls.append(tool_url)
            new_ambush_items.append({
                "slug": slug,
                "path": rel_file,
                "url": tool_url,
                "title": item.get("tool_title", slug),
                "keyword": item.get("target_keyword", ""),
                "origin": "ambush",
                "created_at": now_iso,
            })

            posts = meta.get("threads_posts", [])
            if isinstance(posts, list) and posts:
                posts[-1] = f"{posts[-1].strip()}\n\nRun the interactive check here: {tool_url}"
                threads_queue.append({
                    "slug": slug,
                    "created_at": now_iso,
                    "posted": False,
                    "posts": posts,
                })

            print(f"[STRIKE] Compiled ambush tool: {tool_url}")
        except Exception as e:
            print(f"[WARN] Failed compiling {slug}: {e}")

    merged_registry, expired_urls = merge_and_prune_registry(existing_registry, new_ambush_items)
    save_registry(merged_registry, container_type, "tools/registry.json")

    active_ambush_urls = [
        get_ambush_url(x) for x in merged_registry if x.get("origin") == "ambush" and get_ambush_url(x)
    ]
    sitemap_total = update_sitemap_additively(active_ambush_urls, expired_urls, "sitemap.xml")

    os.makedirs("data", exist_ok=True)
    with open(queue_path, "w", encoding="utf-8") as f:
        json.dump(threads_queue, f, indent=2)

    indexnow_status = ping_indexnow(new_urls)

    print("=== AMBUSH RUN SUMMARY ===")
    print(f"Registry entries: {len(merged_registry)}")
    print(f"Sitemap URLs: {sitemap_total}")
    print(f"New ambush tools: {len(new_urls)}")
    print(f"IndexNow status: {indexnow_status}")


if __name__ == "__main__":
    main()

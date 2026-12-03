import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "")
SITE_HOST = "samsivaji1297-byte.github.io"
BASE_URL = f"https://{SITE_HOST}/FMMediaEnterprises-Hub"
CTA_URL = f"{BASE_URL}/go/compression/?wanted=true&utm_source=ambush_tool"

FAST_MODEL = "llama-3.1-8b-instant"
HEAVY_MODEL = "openai/gpt-oss-120b"
MAX_NEW_TOOLS_PER_RUN = 2  # Protects domain quality & crawl budget


def call_groq(model, system_prompt, user_prompt, json_mode=False, temperature=0.3):
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; FMMediaAmbushBot/1.0)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Groq HTTP {e.code}: {err_body}") from e


def gatekeeper_filter(signals):
    sys_prompt = (
        "You are a ruthless zero-to-one niche monopoly gatekeeper for a solo creator & automation "
        "brand (FM Media Enterprises). Review candidate signals and select ONLY those representing "
        "structural friction (pricing changes, new AI/software launches, tax/rate/rule shifts, "
        "execution bottlenecks) that can be solved by an interactive browser calculator, audit, or "
        "estimator AND logically bridge to a digital product execution system. Reject all sports, "
        "celebrity gossip, politics, and pure news. Return JSON: "
        '{"approved": [{"candidate_slug": "...", "tool_title": "...", "target_keyword": "...", "angle": "..."}]}'
    )
    user_prompt = json.dumps(signals[:25])
    raw = call_groq(FAST_MODEL, sys_prompt, user_prompt, json_mode=True, temperature=0.1)
    parsed = json.loads(raw)
    return parsed.get("approved", [])[:MAX_NEW_TOOLS_PER_RUN]


def build_tool_and_thread(candidate, original_signal):
    sys_prompt = (
        "You are an elite conversion engineer. Build a standalone, single-file HTML5 interactive "
        "micro-utility solving the user's exact breaking friction point. "
        "Design rules: dark charcoal background (#121212), card surface (#1E1E1E), crisp white text "
        "(#F5F5F5), vibrant electric blue accents (#0066FF), mobile-responsive CSS, zero external "
        "JS libraries. CRITICAL: Include rich static semantic HTML explanation, exact breakdown/formula "
        "table, and FAQ text so AI search crawlers (OAI-SearchBot) can index the full value without "
        "executing JS, alongside working interactive JS inputs/sliders. Include JSON-LD "
        "SoftwareApplication schema in <head>. Include a high-contrast CTA button linking to "
        f"'{CTA_URL}' framing The Compression System as the fast execution upgrade. "
        "Also generate a 4-post Meta Threads narrative sequence (no hashtags, no markdown asterisks) "
        "with a first-principles hook in post 1, tactical insight in posts 2-3, and the tool URL in post 4. "
        'Return strict JSON: {"html": "<!DOCTYPE html>...", "meta_description": "...", '
        '"threads_posts": ["post1", "post2", "post3", "post4"]}'
    )
    user_prompt = json.dumps({"approved": candidate, "raw_signal": original_signal})
    raw = call_groq(HEAVY_MODEL, sys_prompt, user_prompt, json_mode=True, temperature=0.35)
    return json.loads(raw)


def ping_indexnow(urls):
    if not INDEXNOW_KEY or not urls:
        return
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
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[OK] IndexNow status: {resp.status}")
    except Exception as e:
        print(f"[WARN] IndexNow ping failed: {e}")


def prune_and_save_registry(tools_list):
    now = datetime.now(timezone.utc)
    kept = []
    for item in tools_list:
        created_str = item.get("created_at")
        origin = item.get("origin", "evergreen")
        max_age_days = 21 if origin == "ambush" else 35

        if created_str:
            try:
                created_dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
                if (now - created_dt) > timedelta(days=max_age_days):
                    file_path = f"tools/{item['slug']}.html"
                    if os.path.exists(file_path):
                        os.remove(file_path)
                    print(f"[PRUNE] Removed expired {origin} tool: {item['slug']}")
                    continue
            except Exception:
                pass
        kept.append(item)

    os.makedirs("tools", exist_ok=True)
    with open("tools/registry.json", "w", encoding="utf-8") as f:
        json.dump(kept, f, indent=2)
    return kept


def rebuild_sitemap(kept_tools):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        f"  <url><loc>{BASE_URL}/</loc><lastmod>{today}</lastmod></url>",
        f"  <url><loc>{BASE_URL}/tools/</loc><lastmod>{today}</lastmod></url>",
    ]
    for t in kept_tools:
        lastmod = (t.get("created_at") or today)[:10]
        urls.append(
            f"  <url><loc>{BASE_URL}/tools/{t['slug']}.html</loc><lastmod>{lastmod}</lastmod></url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(xml)


def main():
    if not GROQ_API_KEY:
        print("[ERROR] Missing GROQ_API_KEY")
        return

    with open("data/ambush_candidates.json", "r", encoding="utf-8") as f:
        candidates = json.load(f).get("signals", [])

    registry = []
    if os.path.exists("tools/registry.json"):
        with open("tools/registry.json", "r", encoding="utf-8") as f:
            loaded = json.load(f)
            registry = loaded if isinstance(loaded, list) else loaded.get("tools", [])

    approved = gatekeeper_filter(candidates)
    print(f"[INFO] Gatekeeper approved {len(approved)} ambush targets.")

    signal_lookup = {s["candidate_slug"]: s for s in candidates}
    new_urls = []
    threads_queue = []

    if os.path.exists("data/ambush_threads_queue.json"):
        with open("data/ambush_threads_queue.json", "r", encoding="utf-8") as f:
            threads_queue = json.load(f)

    os.makedirs("tools", exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()

    for item in approved:
        slug = re.sub(r"[^a-z0-9-]+", "-", item["candidate_slug"].lower()).strip("-")
        raw_sig = signal_lookup.get(item["candidate_slug"], {})
        try:
            bundle = build_tool_and_thread(item, raw_sig)
            html_code = bundle.get("html", "")
            if "<html" not in html_code.lower():
                continue

            file_path = f"tools/{slug}.html"
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(html_code)

            tool_url = f"{BASE_URL}/tools/{slug}.html"
            new_urls.append(tool_url)

            registry.append({
                "slug": slug,
                "title": item["tool_title"],
                "keyword": item["target_keyword"],
                "origin": "ambush",
                "created_at": now_iso,
            })

            posts = bundle.get("threads_posts", [])
            if posts:
                posts[-1] = f"{posts[-1]}\n\nRun the free diagnostic here: {tool_url}"
                threads_queue.append({
                    "slug": slug,
                    "created_at": now_iso,
                    "posted": False,
                    "posts": posts,
                })
            print(f"[STRIKE] Compiled ambush tool: {tool_url}")
        except Exception as e:
            print(f"[WARN] Failed compiling {slug}: {e}")

    kept_tools = prune_and_save_registry(registry)
    rebuild_sitemap(kept_tools)

    with open("data/ambush_threads_queue.json", "w", encoding="utf-8") as f:
        json.dump(threads_queue, f, indent=2)

    ping_indexnow(new_urls)


if __name__ == "__main__":
    main()

from __future__ import annotations

import html
import json
import os
import random
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml
from google.auth.transport.requests import Request
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


def resolve_project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts" / "config.py").exists() or (parent / ".github").exists():
            return parent
    return current.parents[2] if len(current.parents) >= 3 else current.parent


# --- Resolve Project Root & Path Configuration ---
PROJECT_ROOT = resolve_project_root()
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

for p in (str(PROJECT_ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from config import get_client, get_groq_client, call_with_fallback

# ==============================================================================
# 1. Environment & Credentials Setup
# ==============================================================================
BLOG_ID = os.environ.get("BLOGGER_BLOG_ID")
CLIENT_ID = os.environ.get("BLOGGER_CLIENT_ID")
CLIENT_SECRET = os.environ.get("BLOGGER_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("BLOGGER_REFRESH_TOKEN")

LLMS_TXT_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/llms.txt"
BLOGGER_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Blogger"
LATEST_BLOGGER_FILE = BLOGGER_DIR / "latest_blogger.md"
ARCHIVE_LOG_FILE = BLOGGER_DIR / "published_articles.jsonl"


def get_blogger_service():
    """
    Builds and returns an authorized Blogger API v3 service instance using OAuth refresh tokens.
    """
    if not all([BLOG_ID, CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN]):
        print(
            "[!] Error: Missing required Blogger environment variables "
            "(BLOGGER_BLOG_ID, BLOGGER_CLIENT_ID, BLOGGER_CLIENT_SECRET, BLOGGER_REFRESH_TOKEN)."
        )
        sys.exit(1)

    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=["https://www.googleapis.com/auth/blogger"],
    )
    if not creds.valid:
        creds.refresh(Request())
    return build("blogger", "v3", credentials=creds)


# ==============================================================================
# 2. Markdown, Frontmatter, Citations & Schema Helpers
# ==============================================================================
def fetch_canonical_citations() -> tuple[list[dict], str]:
    """Fetches live llms.txt and returns parsed items + an HTML reference block."""
    try:
        req = urllib.request.Request(
            LLMS_TXT_URL,
            headers={"User-Agent": "FM-Blogger-CrossLinker/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            status_code = getattr(resp, "status", 200)
            if status_code != 200:
                print(f"[!] Warning: llms.txt returned HTTP {status_code}. Skipping canonical citations.")
                return [], ""
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[!] Warning: Could not fetch canonical citations from {LLMS_TXT_URL}: {e}")
        return [], ""

    items = []
    pattern = re.compile(r"^- \[([^\]]+)\]\((https?://[^\)]+)\):\s*(.+)$")
    try:
        for line in raw.splitlines():
            m = pattern.match(line.strip())
            if m:
                title, url, desc = m.groups()
                items.append({
                    "title": title.strip(),
                    "url": url.strip(),
                    "desc": desc.strip(),
                })
    except Exception as e:
        print(f"[!] Warning: Failed to parse llms.txt entries: {e}")
        return [], ""

    if not items:
        return [], ""

    wiki_items = [i for i in items if "/wiki/" in i["url"]]
    tool_items = [i for i in items if "/tools/" in i["url"]]

    selected = []
    if wiki_items:
        selected.append(random.choice(wiki_items))
    if tool_items:
        selected.append(random.choice(tool_items))
    if not selected:
        selected = random.sample(items, min(2, len(items)))

    list_html = "\n".join(
        f'<li><a href="{html.escape(item["url"], quote=True)}" target="_blank" rel="noopener"><strong>{html.escape(item["title"])}</strong></a> — {html.escape(item["desc"])}</li>'
        for item in selected
    )
    citation_box = (
        '<div style="margin:24px 0;padding:16px 20px;border-left:4px solid #38bdf8;'
        'background:#161b22;color:#e6edf3;border-radius:6px;">'
        '<p style="margin:0 0 8px;font-weight:700;">Canonical Reference &amp; Execution Tools (FM Frameworks)</p>'
        f'<ul style="margin:0;padding-left:18px;">{list_html}</ul>'
        "</div>"
    )
    return selected, citation_box


def parse_markdown_file(filepath: Path):
    """
    Extracts YAML frontmatter and content body from a Markdown file.
    """
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    frontmatter = {}
    body = content

    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            try:
                frontmatter = yaml.safe_load(parts[1]) or {}
                body = parts[2].strip()
            except yaml.YAMLError as e:
                print(f"[!] Warning: Failed to parse YAML frontmatter in {filepath}: {e}")

    return frontmatter, body


def strip_existing_json_ld(text: str) -> str:
    """Removes any pre-existing JSON-LD script blocks to prevent duplicate schema injection."""
    return re.sub(
        r'<script\s+type=["\']application/ld\+json["\']\s*>.*?</script>',
        "",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    ).strip()


def extract_description_from_body(body: str, title: str) -> str:
    """Builds a clean description from Direct Answer or Executive Summary if present."""
    direct_match = re.search(r"\*\*Direct Answer:\*\*\s*(.+)", body)
    exec_match = re.search(r">?\s*\*\*Executive Summary:\*\*\s*(.+)", body)

    parts = []
    if direct_match:
        parts.append(re.sub(r"<[^>]+>", "", direct_match.group(1)).strip())
    if exec_match:
        parts.append(re.sub(r"<[^>]+>", "", exec_match.group(1)).strip())

    summary = " ".join(parts).strip()
    if summary:
        return summary[:300]
    return f"Operational diagnostic and execution architecture on {title}."[:300]


def clean_html_output(raw_html: str) -> str:
    """Strips markdown code fences and cleans raw HTML output."""
    raw_html = raw_html.strip()
    match = re.search(r"```(?:html)?\s*(.*?)\s*```", raw_html, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return raw_html


def inject_json_ld_schema(title: str, html_body: str, tags: list, description: str) -> str:
    """Injects a single BlogPosting + Organization JSON-LD block for search and AI crawlers."""
    cleaned_body = strip_existing_json_ld(html_body)
    published_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean_tags = [str(t).strip() for t in tags if str(t).strip()] if isinstance(tags, list) else []

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "@id": "https://fmframeworks.gumroad.com/#organization",
                "name": "FM Media Enterprises",
                "url": "https://fmframeworks.gumroad.com/l/CompressionSystem",
            },
            {
                "@type": "BlogPosting",
                "headline": title[:110],
                "description": description[:300],
                "datePublished": published_iso,
                "dateModified": published_iso,
                "keywords": ", ".join(clean_tags),
                "author": {
                    "@type": "Organization",
                    "@id": "https://fmframeworks.gumroad.com/#organization",
                    "name": "FM Media Enterprises",
                },
                "publisher": {
                    "@type": "Organization",
                    "@id": "https://fmframeworks.gumroad.com/#organization",
                    "name": "FM Media Enterprises",
                },
                "mainEntityOfPage": {
                    "@type": "WebPage",
                },
            },
        ],
    }

    schema_script = f'<script type="application/ld+json">\n{json.dumps(schema, indent=2)}\n</script>'
    return schema_script + "\n" + cleaned_body


# ==============================================================================
# 3. Content Transformation (Model Cascade Integration)
# ==============================================================================
def transform_markdown_to_html(
    markdown_text: str,
    title: str,
    citations: list[dict] | None = None,
) -> str:
    """
    Converts raw Markdown into clean HTML using the config.py model cascade.
    Includes a lightweight local fallback if all API tiers fail.
    """
    clean_md = strip_existing_json_ld(markdown_text)

    citations_instruction = ""
    if citations:
        citation_lines = "\n".join(
            f"- Title: {item['title']} | URL: {item['url']} | Description: {item['desc']}"
            for item in citations
        )
        citations_instruction = (
            "5. Naturally reference and link to these canonical FM Frameworks resources inside the article body "
            "where contextually relevant using standard HTML <a href=\"...\"> anchor tags:\n"
            f"{citation_lines}\n"
        )

    prompt = f"""
You are an expert digital content editor converting Markdown into clean HTML for a Blogger post.

Target Title: {title}

Instructions:
1. Convert the provided Markdown body into modern, responsive, semantic HTML suitable for Blogger.
2. Maintain all original core points, links, tables, and voice, but polish readability, typography spacing, and inline layout where beneficial.
3. Wrap headers in standard HTML tags (<h2>, <h3>). Use <p>, <table>, <thead>, <tbody>, <tr>, <th>, <td>, <ul>, <ol>, <li>, <blockquote>, and <strong> tags appropriately.
4. DO NOT wrap the output in ```html ``` code fences or output any introductory/concluding conversational text. Output ONLY the raw HTML body.
{citations_instruction}
Markdown Body:
{clean_md}
"""

    def _gemini_func_builder(target_model: str):
        def _api_call():
            gemini_client = get_client()
            print(f"[*] Transforming Markdown to HTML using Gemini model: {target_model}")

            gen_config = types.GenerateContentConfig(
                automatic_function_calling=types.AutomaticFunctionCallingConfig(
                    disable=True
                )
            )

            response = gemini_client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=gen_config,
            )
            return response.text.strip()
        return _api_call

    def _groq_func_builder(target_model: str):
        def _api_call():
            groq_client = get_groq_client()
            print(f"[*] Transforming Markdown to HTML using Groq model: {target_model}")

            completion = groq_client.chat.completions.create(
                model=target_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert digital content editor converting Markdown into clean HTML for Blogger.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
            )
            return completion.choices[0].message.content.strip()
        return _api_call

    try:
        raw_response = call_with_fallback(_gemini_func_builder, _groq_func_builder)
        return clean_html_output(raw_response)
    except Exception as e:
        print(f"[!] Transformation cascade exhausted ({e}). Applying local markdown conversion fallback.")
        fallback_html = clean_md
        fallback_html = re.sub(r"^### (.*$)", r"<h3>\1</h3>", fallback_html, flags=re.MULTILINE)
        fallback_html = re.sub(r"^## (.*$)", r"<h2>\1</h2>", fallback_html, flags=re.MULTILINE)
        fallback_html = re.sub(r"^# (.*$)", r"<h1>\1</h1>", fallback_html, flags=re.MULTILINE)
        fallback_html = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", fallback_html)
        paragraphs = fallback_html.split("\n\n")
        return "".join([f"<p>{p.strip()}</p>" for p in paragraphs if p.strip()])


# ==============================================================================
# 4. Blogger API Distribution & JSONL Archival
# ==============================================================================
def load_published_titles() -> set[str]:
    """Loads previously logged titles from the append-only JSONL archive for idempotency."""
    if not ARCHIVE_LOG_FILE.exists():
        return set()
    titles: set[str] = set()
    for line_no, line in enumerate(ARCHIVE_LOG_FILE.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        if not isinstance(record, dict) or "title" not in record:
            raise ValueError(f"Invalid schema in {ARCHIVE_LOG_FILE} at line {line_no}")
        titles.add(record["title"].strip())
    return titles


def append_article_log(title: str, response: dict, tags: list, status: str, body_md: str) -> None:
    """Appends published post metadata and markdown content to a single rolling JSONL archive."""
    ARCHIVE_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "post_id": response.get("id"),
        "url": response.get("url"),
        "title": title,
        "status": status,
        "tags": tags if isinstance(tags, list) else [],
        "content_md": body_md,
    }
    with ARCHIVE_LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def publish_post(service, title: str, html_content: str, tags: list, status: str):
    """
    Posts the processed HTML to Google Blogger as a live post or a draft.
    """
    is_draft = True if str(status).lower() == "draft" else False

    body = {
        "kind": "blogger#post",
        "title": title,
        "content": html_content,
        "labels": tags if isinstance(tags, list) else [],
    }

    request = service.posts().insert(
        blogId=BLOG_ID,
        body=body,
        isDraft=is_draft,
    )
    response = request.execute()
    post_url = response.get("url", "Draft saved (no public URL yet)")
    status_label = "DRAFT" if is_draft else "PUBLISHED"
    print(f"[+] [{status_label}] Successfully created post: '{title}'")
    print(f"    URL: {post_url}\n")
    return response


# ==============================================================================
# 5. Main Execution Flow
# ==============================================================================
def main():
    target_input = Path(sys.argv[1]) if len(sys.argv) > 1 else LATEST_BLOGGER_FILE

    if not target_input.is_absolute():
        target_input = PROJECT_ROOT / target_input

    if target_input.is_file():
        md_files = [target_input]
    else:
        latest_target = target_input / "latest_blogger.md"
        if latest_target.is_file():
            md_files = [latest_target]
        else:
            print(f"[*] Searching for Markdown files in: {target_input}")
            raw_files = list(target_input.glob("**/*.md")) if target_input.exists() else []
            md_files = [f for f in set(raw_files) if "latest_blogger.md" in f.name]

    if not md_files:
        print(f"[!] No Markdown files found for target: {target_input}.")
        return

    print(f"[*] Found {len(md_files)} file(s) to process.\n")
    published_titles = load_published_titles()
    service = get_blogger_service()

    for filepath in md_files:
        print(
            f"--- Processing: "
            f"{filepath.relative_to(PROJECT_ROOT) if filepath.is_relative_to(PROJECT_ROOT) else filepath} ---"
        )
        frontmatter, body = parse_markdown_file(filepath)

        title = frontmatter.get("title", "Sovereign Operator Briefing: Execution & Leverage Architecture")
        tags = frontmatter.get("tags", ["Productivity", "Systems", "Sovereign Operator", "Execution"])
        status = frontmatter.get("status", "publish")
        description = extract_description_from_body(body, title)

        if title.strip() in published_titles:
            print(f"[=] Skipping already-published title: '{title}'")
            continue

        print(f"Title: {title}")
        print(f"Status: {status}")
        print(f"Tags: {tags}")

        citations, citation_box_html = fetch_canonical_citations()
        if citations:
            print(f"[*] Selected {len(citations)} canonical citation(s) from llms.txt.")
        else:
            print("[*] Proceeding without llms.txt canonical citations.")

        html_content = transform_markdown_to_html(body, title, citations=citations)

        if not html_content:
            print(f"[!] Skipping {filepath.name} due to transformation failure.\n")
            continue

        if citation_box_html:
            html_content = f"{html_content}\n{citation_box_html}"

        html_content = inject_json_ld_schema(title, html_content, tags, description)

        print("[*] Publishing to Blogger...")
        response = publish_post(service, title, html_content, tags, status)
        append_article_log(title, response, tags, status, body)
        published_titles.add(title.strip())
        time.sleep(2)


if __name__ == "__main__":
    main()

from __future__ import annotations

import html
import json
import re
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

LLMS_TXT_PATH = Path("llms.txt")
TOOLS_REGISTRY_PATH = Path("tools/registry.json")

BLOCKED_LINK_SUBSTRINGS = (
    "gumroad.com",
    "/go/",
    "/partners/",
    "utm_source=",
    "utm_medium=",
    "utm_campaign=",
)


def parse_llms_txt(path: Path = LLMS_TXT_PATH) -> list[dict]:
    if not path.exists():
        return []
    content = path.read_text(encoding="utf-8")
    section = "general"
    entries: list[dict] = []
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


def resolve_local_html_path(url: str) -> Path | None:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.strip("/")
    prefix = "FMMediaEnterprises-Hub/"
    if path.startswith(prefix):
        path = path[len(prefix):]
    elif path == "FMMediaEnterprises-Hub":
        path = ""

    if not path:
        candidate = Path("index.html")
        return candidate if candidate.is_file() else None

    rel = Path(path)
    if rel.is_absolute() or ".." in rel.parts:
        return None

    for candidate in (rel / "index.html", rel):
        if candidate.is_file() and candidate.suffix.lower() in {".html", ".htm"}:
            return candidate
    return None


def extract_slug(url: str) -> str:
    parts = [p for p in urllib.parse.urlparse(url).path.split("/") if p]
    return parts[-1] if parts else ""


def is_blocked_url(href: str) -> bool:
    lower = href.strip().lower()
    return any(token in lower for token in BLOCKED_LINK_SUBSTRINGS)


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text))


class _HtmlToMarkdownParser(HTMLParser):
    """Converts compiled static HTML pages into clean technical Markdown."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "button", "input", "select", "textarea"}
    SKIP_CLASS_TOKENS = (
        "topbar",
        "navbar",
        "nav-",
        "footer",
        "breadcrumb",
        "affiliate",
        "partner",
        "gumroad",
        "promo",
        "ad-",
        "cookie",
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._list_stack: list[str] = []
        self._in_pre = False
        self._in_code = False
        self._link_href: str | None = None
        self._link_text: list[str] = []
        self._chunks: list[str] = []
        self._in_jsonld = False
        self._jsonld_buf: list[str] = []
        self.jsonld_blocks: list[dict] = []
        self.h1_title = ""
        self._capturing_h1 = False
        self._h1_buf: list[str] = []

    def _should_skip_attrs(self, attrs: list[tuple[str, str | None]]) -> bool:
        for k, v in attrs:
            if k in {"class", "id", "role"} and v:
                val = v.lower()
                if any(tok in val for tok in self.SKIP_CLASS_TOKENS):
                    return True
                if k == "role" and val in {"navigation", "banner", "contentinfo"}:
                    return True
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag == "script" and attr_map.get("type", "").lower() == "application/ld+json":
            self._in_jsonld = True
            self._jsonld_buf = []
            return

        if self._skip_depth > 0:
            self._skip_depth += 1
            return

        if tag in self.SKIP_TAGS or self._should_skip_attrs(attrs):
            self._skip_depth = 1
            return

        if tag == "h1":
            self._capturing_h1 = True
            self._h1_buf = []
        elif tag in {"h2", "h3", "h4"}:
            self._chunks.append(f"\n\n{'#' * int(tag[1])} ")
        elif tag == "p":
            self._chunks.append("\n\n")
        elif tag == "br":
            self._chunks.append("\n")
        elif tag == "hr":
            self._chunks.append("\n\n---\n\n")
        elif tag in {"ul", "ol"}:
            self._list_stack.append(tag)
            self._chunks.append("\n")
        elif tag == "li":
            indent = "  " * max(0, len(self._list_stack) - 1)
            prefix = "1. " if (self._list_stack and self._list_stack[-1] == "ol") else "- "
            self._chunks.append(f"\n{indent}{prefix}")
        elif tag == "pre":
            self._in_pre = True
            self._chunks.append("\n\n```\n")
        elif tag == "code" and not self._in_pre:
            self._in_code = True
            self._chunks.append("`")
        elif tag in {"strong", "b"}:
            self._chunks.append("**")
        elif tag in {"em", "i"}:
            self._chunks.append("*")
        elif tag == "blockquote":
            self._chunks.append("\n\n> ")
        elif tag == "a":
            self._link_href = attr_map.get("href", "").strip()
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()

        if tag == "script" and self._in_jsonld:
            raw = "".join(self._jsonld_buf).strip()
            self._in_jsonld = False
            self._jsonld_buf = []
            if raw:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        self.jsonld_blocks.append(parsed)
                    elif isinstance(parsed, list):
                        self.jsonld_blocks.extend(item for item in parsed if isinstance(item, dict))
                except Exception:
                    pass
            return

        if self._skip_depth > 0:
            self._skip_depth -= 1
            return

        if tag == "h1":
            self._capturing_h1 = False
            if not self.h1_title:
                self.h1_title = " ".join("".join(self._h1_buf).split()).strip()
            self._h1_buf = []
        elif tag in {"h2", "h3", "h4", "p", "blockquote"}:
            self._chunks.append("\n\n")
        elif tag in {"ul", "ol"}:
            if self._list_stack:
                self._list_stack.pop()
            self._chunks.append("\n")
        elif tag == "pre":
            self._in_pre = False
            self._chunks.append("\n```\n\n")
        elif tag == "code" and not self._in_pre and self._in_code:
            self._in_code = False
            self._chunks.append("`")
        elif tag in {"strong", "b"}:
            self._chunks.append("**")
        elif tag in {"em", "i"}:
            self._chunks.append("*")
        elif tag == "a" and self._link_href is not None:
            label = " ".join("".join(self._link_text).split()).strip()
            href = self._link_href
            self._link_href = None
            self._link_text = []
            if label:
                if href.startswith(("http://", "https://")) and not is_blocked_url(href):
                    self._chunks.append(f"[{label}]({href})")
                else:
                    self._chunks.append(label)

    def handle_data(self, data: str) -> None:
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._skip_depth > 0:
            return
        if self._capturing_h1:
            self._h1_buf.append(data)
            return
        if self._link_href is not None:
            self._link_text.append(data)
            return

        text = data if self._in_pre else re.sub(r"[ \t\r\n]+", " ", data)
        if text:
            self._chunks.append(text)

    def get_markdown(self) -> str:
        raw = html.unescape("".join(self._chunks))
        raw = re.sub(r"[ \t]+\n", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        raw = re.sub(r"\*\*\s*\*\*", "", raw)
        return raw.strip()


def _extract_faqs_from_jsonld(blocks: list[dict]) -> list[tuple[str, str]]:
    faqs: list[tuple[str, str]] = []

    def _walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                _walk(item)
            return
        if not isinstance(node, dict):
            return
        if node.get("@type") == "FAQPage" and isinstance(node.get("mainEntity"), list):
            for q in node["mainEntity"]:
                if not isinstance(q, dict):
                    continue
                question = str(q.get("name", "")).strip()
                ans_obj = q.get("acceptedAnswer")
                answer = str(ans_obj.get("text", "")).strip() if isinstance(ans_obj, dict) else ""
                if question and answer:
                    faqs.append((question, answer))
        for val in node.values():
            if isinstance(val, (dict, list)):
                _walk(val)

    _walk(blocks)
    return faqs


def _load_tool_registry_entry(slug: str) -> dict | None:
    if not slug or not TOOLS_REGISTRY_PATH.is_file():
        return None
    try:
        data = json.loads(TOOLS_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None

    candidates: list[dict] = []
    if isinstance(data, list):
        candidates = [x for x in data if isinstance(x, dict)]
    elif isinstance(data, dict):
        if slug in data and isinstance(data[slug], dict):
            return data[slug]
        for key in ("tools", "utilities", "entries", "items"):
            val = data.get(key)
            if isinstance(val, list):
                candidates = [x for x in val if isinstance(x, dict)]
                break

    for item in candidates:
        item_slug = str(item.get("slug", "")).strip("/")
        if item_slug == slug or str(item.get("url", "")).rstrip("/").endswith(f"/{slug}"):
            return item
    return None


def _strip_markdown_promos(md: str) -> str:
    def _repl(match: re.Match) -> str:
        label, href = match.groups()
        return label if is_blocked_url(href) else match.group(0)

    cleaned = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)", _repl, md)
    lines = [
        line
        for line in cleaned.splitlines()
        if not any(tok in line.lower() for tok in ("gumroad.com", "/go/compression", "/partners/"))
    ]
    return "\n".join(lines).strip()


def extract_article(entry: dict, min_words: int = 300) -> dict | None:
    title = entry["title"]
    url = entry["url"]
    summary = entry["summary"]
    section = entry["section"]
    is_wiki = section == "wiki" or "/wiki/" in url
    slug = extract_slug(url)

    local_html = resolve_local_html_path(url)
    extracted_md = ""
    extracted_h1 = ""
    faqs: list[tuple[str, str]] = []

    if local_html is not None:
        parser = _HtmlToMarkdownParser()
        parser.feed(local_html.read_text(encoding="utf-8", errors="replace"))
        parser.close()
        extracted_md = parser.get_markdown()
        extracted_h1 = parser.h1_title
        faqs = _extract_faqs_from_jsonld(parser.jsonld_blocks)

    sections: list[str] = []
    if summary:
        sections.append(f"## Overview\n\n{summary}")
    if extracted_md:
        sections.append(extracted_md)

    if not is_wiki:
        reg = _load_tool_registry_entry(slug)
        if reg:
            reg_faqs = reg.get("faq") or reg.get("faqs")
            if isinstance(reg_faqs, list) and not faqs:
                for item in reg_faqs:
                    if isinstance(item, dict):
                        q = str(item.get("question") or item.get("q") or "").strip()
                        a = str(item.get("answer") or item.get("a") or "").strip()
                        if q and a:
                            faqs.append((q, a))

    if faqs:
        faq_lines = ["## Frequently Asked Questions"]
        for q, a in faqs[:5]:
            if q.lower() not in extracted_md.lower():
                faq_lines.append(f"### {q}\n\n{a}")
        if len(faq_lines) > 1:
            sections.append("\n\n".join(faq_lines))

    body_markdown = _strip_markdown_promos("\n\n".join(sections))
    wc = word_count(body_markdown)
    if wc < min_words:
        print(f"Skipping '{title}': {wc} words extracted (minimum required: {min_words}).")
        return None

    tags = (
        ["architecture", "automation", "productivity", "webdev"]
        if is_wiki
        else ["webdev", "javascript", "productivity", "tools"]
    )

    return {
        "title": (extracted_h1 or title).strip()[:120],
        "description": summary[:160],
        "body_markdown": body_markdown,
        "canonical_url": url,
        "section": "wiki" if is_wiki else "tool",
        "tags": tags,
        "word_count": wc,
    }

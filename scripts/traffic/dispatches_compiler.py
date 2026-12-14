#!/usr/bin/env python3
"""
Standalone Human Attention & Traffic Division Static Site Generator.
- Zero external dependencies (Python 3.12 standard library only).
- Strictly isolated to /dispatches/ plus safe, deduplicated append to sitemap.xml & llms.txt.
- Never modifies or deletes /wiki/, /tools/, /partners/, /sovereign/, or index.html.
"""

from __future__ import annotations

import html
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub"
DIVISION_SLUG = "dispatches"
DIVISION_TITLE = "Execution & Compression Dispatches"
DIVISION_SUBTITLE = (
    "Search-indexed contrarian breakdowns exposing SaaS bloat, stalled launches, "
    "and execution drift—paired with direct 90-minute countermeasures."
)

DATA_PATH = Path("dispatches_data.json")
OUT_DIR = Path(DIVISION_SLUG)
SITEMAP_PATH = Path("sitemap.xml")
LLMS_PATH = Path("llms.txt")
TOOLS_REGISTRY_PATH = Path("tools/registry.json")

LLMS_SECTION_HEADER = "## Attention Dispatches"
LLMS_WIKI_MARKER = "## Canonical Reference Wiki"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"

FALLBACK_TOOLS_AND_WIKI = [
    ("90-Minute Block Yield Scorecard", f"{BASE_URL}/tools/90-minute-block-yield-scorecard/", "Tool"),
    ("Digital Product Revenue Calculator", f"{BASE_URL}/tools/digital-product-revenue-calculator/", "Tool"),
    ("90-Minute Execution Compression", f"{BASE_URL}/wiki/90-minute-execution-compression/", "Wiki"),
    ("Compression Velocity Ratio", f"{BASE_URL}/wiki/compression-velocity-ratio/", "Wiki"),
    ("Zero-CAC Syndicate Distribution", f"{BASE_URL}/wiki/zero-cac-syndicate-distribution/", "Wiki"),
]

SHARED_CSS = """
:root {
  --bg: #0a0a0c;
  --surface: #141418;
  --surface-elevated: #1b1b21;
  --border: #27272f;
  --border-strong: #3a3a46;
  --text: #f4f4f6;
  --text-secondary: #b4b4c0;
  --text-muted: #7c7c8a;
  --accent: #38bdf8;
  --accent-dim: rgba(56, 189, 248, 0.12);
  --accent-border: rgba(56, 189, 248, 0.45);
  --emerald: #34d399;
  --emerald-dim: rgba(52, 211, 153, 0.12);
  --amber: #fbbf24;
  --amber-dim: rgba(251, 191, 36, 0.12);
  --font-sans: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
}

*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background-color: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

.topbar {
  border-bottom: 1px solid var(--border);
  background: rgba(10, 10, 12, 0.92);
  backdrop-filter: blur(8px);
  position: sticky;
  top: 0;
  z-index: 20;
}
.topbar-inner {
  max-width: 1080px;
  margin: 0 auto;
  padding: 12px 20px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.brand-tag {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text);
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.brand-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--emerald);
  box-shadow: 0 0 8px var(--emerald);
  display: inline-block;
}
.nav-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 18px;
  font-size: 0.9rem;
}
.nav-links a {
  color: var(--text-secondary);
  font-weight: 600;
  transition: color 0.15s ease;
}
.nav-links a:hover,
.nav-links a[aria-current="page"] {
  color: var(--accent);
  text-decoration: none;
}
.nav-links a.mono-link {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  color: var(--text-muted);
}

.container {
  max-width: 1080px;
  margin: 0 auto;
  padding: 36px 20px 72px;
}
.eyebrow {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  color: var(--accent);
  margin-bottom: 10px;
  display: inline-block;
}
.breadcrumb {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  color: var(--text-muted);
  margin-bottom: 16px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.breadcrumb a { color: var(--text-secondary); }

h1 {
  margin: 0 0 18px;
  font-size: clamp(1.75rem, 3.8vw, 2.55rem);
  line-height: 1.16;
  letter-spacing: -0.025em;
  color: var(--text);
}
.hero-subtitle {
  margin: 0 0 26px;
  font-size: 1.05rem;
  color: var(--text-secondary);
  max-width: 72ch;
}

.tension-banner {
  background: linear-gradient(180deg, rgba(56, 189, 248, 0.08) 0%, rgba(20, 20, 24, 0.96) 100%);
  border: 1px solid var(--accent-border);
  border-left: 4px solid var(--accent);
  border-radius: 12px;
  padding: 22px 24px;
  margin-bottom: 34px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}
.tension-copy { max-width: 62ch; }
.tension-badge {
  display: inline-block;
  font-family: var(--font-mono);
  font-size: 0.74rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  padding: 4px 10px;
  border-radius: 4px;
  background: var(--amber-dim);
  color: var(--amber);
  border: 1px solid rgba(251, 191, 36, 0.35);
  margin-bottom: 10px;
}
.tension-copy p {
  margin: 0;
  color: var(--text-secondary);
  font-size: 0.97rem;
}
.btn-primary-cta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: var(--accent);
  color: #05070a;
  font-weight: 700;
  padding: 13px 20px;
  border-radius: 8px;
  font-size: 0.95rem;
  text-decoration: none;
  white-space: nowrap;
  transition: filter 0.15s ease, transform 0.1s ease;
}
.btn-primary-cta:hover { filter: brightness(1.1); text-decoration: none; }

.section-block { margin-bottom: 40px; }
.section-heading {
  margin: 0 0 12px;
  font-size: 1.38rem;
  letter-spacing: -0.015em;
  color: var(--text);
}

.matrix-wrap {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  margin-bottom: 36px;
}
.matrix-header {
  padding: 16px 22px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.matrix-header h2 { margin: 0; font-size: 1.1rem; color: var(--text); }
.matrix-header span {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  color: var(--text-muted);
}
.table-scroll { width: 100%; overflow-x: auto; }
table.contrast-matrix {
  width: 100%;
  border-collapse: collapse;
  min-width: 580px;
  text-align: left;
}
table.contrast-matrix th {
  padding: 13px 18px;
  background: var(--bg);
  border-bottom: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
table.contrast-matrix th.col-slow { color: var(--amber); }
table.contrast-matrix th.col-fast { color: var(--emerald); }
table.contrast-matrix td {
  padding: 15px 18px;
  border-bottom: 1px solid var(--border);
  font-size: 0.94rem;
  vertical-align: top;
  width: 50%;
}
table.contrast-matrix td.cell-slow { color: var(--text-muted); }
table.contrast-matrix td.cell-fast { color: var(--text); font-weight: 500; }
table.contrast-matrix tbody tr:last-child td { border-bottom: none; }

.breakdown-panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 26px;
  margin-bottom: 34px;
}
.breakdown-panel p {
  margin: 0 0 16px;
  color: var(--text-secondary);
  font-size: 1.01rem;
  max-width: 74ch;
}
.breakdown-panel p:last-child { margin-bottom: 0; }

.hook-box {
  background: var(--surface-elevated);
  border: 1px solid var(--border-strong);
  border-radius: 12px;
  padding: 22px 24px;
  margin-bottom: 36px;
}
.hook-box-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.hook-box-label {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--emerald);
}
.hook-text {
  margin: 0;
  padding: 14px 16px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--bg);
  font-family: var(--font-mono);
  font-size: 0.88rem;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}
.btn-copy {
  background: var(--emerald-dim);
  color: var(--emerald);
  border: 1px solid rgba(52, 211, 153, 0.4);
  padding: 8px 14px;
  border-radius: 7px;
  font-family: var(--font-mono);
  font-size: 0.8rem;
  font-weight: 700;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.btn-copy:hover {
  background: rgba(52, 211, 153, 0.2);
  border-color: var(--emerald);
}
.btn-copy.copied { background: var(--emerald); color: #05070a; }

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 24px;
}
.filter-pill {
  background: var(--surface);
  color: var(--text-secondary);
  border: 1px solid var(--border-strong);
  padding: 7px 14px;
  border-radius: 999px;
  font-family: var(--font-mono);
  font-size: 0.78rem;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}
.filter-pill:hover { border-color: var(--accent); color: var(--text); }
.filter-pill.active {
  background: var(--accent-dim);
  border-color: var(--accent);
  color: var(--accent);
  font-weight: 700;
}

.feed-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin-bottom: 44px;
}
.dispatch-card {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px 22px;
  transition: border-color 0.15s ease, transform 0.15s ease;
}
.dispatch-card:hover { border-color: var(--accent-border); transform: translateY(-2px); }
.dispatch-card.hidden { display: none; }
.card-tag {
  display: inline-block;
  font-family: var(--font-mono);
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--accent);
  margin-bottom: 8px;
}
.dispatch-card h2 {
  margin: 0 0 10px;
  font-size: 1.12rem;
  line-height: 1.32;
  color: var(--text);
}
.dispatch-card p {
  margin: 0 0 16px;
  font-size: 0.92rem;
  color: var(--text-secondary);
}
.card-link {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  color: var(--emerald);
  font-weight: 600;
}

.mesh-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}
.mesh-panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px 22px;
}
.mesh-panel h3 {
  margin: 0 0 12px;
  font-family: var(--font-mono);
  font-size: 0.84rem;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--accent);
}
.mesh-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.mesh-list a { color: var(--text-secondary); font-size: 0.93rem; font-weight: 500; }
.mesh-list a:hover { color: var(--accent); }
.mesh-tag {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  color: var(--text-muted);
  margin-right: 6px;
}

.site-footer {
  border-top: 1px solid var(--border);
  padding: 28px 20px;
  font-size: 0.86rem;
  color: var(--text-muted);
}
.footer-inner {
  max-width: 1080px;
  margin: 0 auto;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

@media (max-width: 820px) {
  .feed-grid, .mesh-grid { grid-template-columns: 1fr; }
}
@media (max-width: 540px) {
  .container { padding: 24px 16px 56px; }
  .tension-banner, .breakdown-panel, .hook-box { padding: 18px; }
  .footer-inner { justify-content: center; }
}
""".strip()


def esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def safe_jsonld(payload: dict) -> str:
    raw = json.dumps(payload, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{raw}\n</script>'


def load_entries() -> list[dict]:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing required data file: {DATA_PATH}")
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("dispatches_data.json must contain a non-empty JSON array.")
    return data


def discover_existing_tools_and_wiki() -> list[tuple[str, str, str]]:
    """Read existing tools & wiki links read-only for internal link mesh."""
    discovered: list[tuple[str, str, str]] = []
    seen_urls: set[str] = set()

    if TOOLS_REGISTRY_PATH.exists():
        try:
            reg = json.loads(TOOLS_REGISTRY_PATH.read_text(encoding="utf-8"))
            items = reg if isinstance(reg, list) else next(
                (reg[k] for k in ("tools", "utilities", "items", "entries") if isinstance(reg.get(k), list)),
                [],
            )
            for item in items:
                slug = str(item.get("slug") or "").strip("/")
                title = str(item.get("title") or slug.replace("-", " ").title()).strip()
                if slug:
                    url = f"{BASE_URL}/tools/{slug}/"
                    if url not in seen_urls:
                        discovered.append((title, url, "TOOL"))
                        seen_urls.add(url)
                if len(discovered) >= 2:
                    break
        except Exception:
            pass

    for title, url, kind in FALLBACK_TOOLS_AND_WIKI:
        if url not in seen_urls:
            discovered.append((title, url, kind.upper()))
            seen_urls.add(url)
        if len(discovered) >= 5:
            break

    return discovered[:3]


def split_paragraphs(text: str) -> list[str]:
    sentences = [s.strip() for s in text.replace("\n", " ").split(". ") if s.strip()]
    if len(sentences) <= 4:
        return [text.strip()]
    mid = len(sentences) // 2
    first = ". ".join(sentences[:mid])
    if not first.endswith("."):
        first += "."
    second = ". ".join(sentences[mid:])
    if not second.endswith("."):
        second += "."
    return [first, second]


def render_topbar(current: str) -> str:
    dispatches_attr = ' aria-current="page"' if current == "dispatches" else ""
    return f"""<header class="topbar">
  <div class="topbar-inner">
    <span class="brand-tag">
      <span class="brand-dot" aria-hidden="true"></span>
      FM MEDIA ENTERPRISES // DISPATCHES
    </span>
    <nav aria-label="Primary Hub Navigation" class="nav-links">
      <a href="{BASE_URL}/">Hub Home</a>
      <a href="{BASE_URL}/{DIVISION_SLUG}/"{dispatches_attr}>Dispatches</a>
      <a href="{BASE_URL}/wiki/">Canonical Wiki</a>
      <a href="{BASE_URL}/tools/">Tools</a>
      <a href="{BASE_URL}/partners/">Partner Syndicate</a>
      <a href="{BASE_URL}/llms.txt" class="mono-link">llms.txt</a>
    </nav>
  </div>
</header>"""


def render_footer() -> str:
    return f"""<footer class="site-footer">
  <div class="footer-inner">
    <span>FM Media Enterprises &mdash; Human Attention &amp; Execution Dispatches</span>
    <a href="{BASE_URL}/partners/">&#9889; Partner Syndicate (Earn Commissions)</a>
  </div>
</footer>"""


def render_entry_page(
    entry: dict,
    idx: int,
    all_entries: list[dict],
    existing_mesh: list[tuple[str, str, str]],
    today_iso: str,
) -> str:
    slug = entry["slug"]
    page_url = f"{BASE_URL}/{DIVISION_SLUG}/{slug}/"
    hub_url = f"{BASE_URL}/{DIVISION_SLUG}/"
    search_q = entry.get("search_question") or entry["title_tag"]

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "@id": f"{page_url}#article",
                "headline": entry["title_tag"],
                "alternativeHeadline": entry["h1_hook"],
                "description": entry["meta_description"],
                "url": page_url,
                "datePublished": today_iso,
                "dateModified": today_iso,
                "articleSection": entry["archetype"],
                "author": {"@type": "Organization", "name": "FM Media Enterprises", "url": f"{BASE_URL}/"},
                "publisher": {"@type": "Organization", "name": "FM Media Enterprises", "url": f"{BASE_URL}/"},
                "mainEntityOfPage": {"@type": "WebPage", "@id": page_url},
            },
            {
                "@type": "FAQPage",
                "@id": f"{page_url}#faq",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": search_q,
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": entry["core_breakdown"],
                        },
                    }
                ],
            },
            {
                "@type": "BreadcrumbList",
                "@id": f"{page_url}#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Hub Home", "item": f"{BASE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Dispatches", "item": hub_url},
                    {"@type": "ListItem", "position": 3, "name": entry["title_tag"], "item": page_url},
                ],
            },
        ],
    }

    contrast_rows = "\n".join(
        f'<tr><td class="cell-slow">{esc(row["traditional"])}</td>'
        f'<td class="cell-fast">{esc(row["compressed"])}</td></tr>'
        for row in entry["contrast_table"]
    )

    breakdown_html = "\n".join(f"<p>{esc(p)}</p>" for p in split_paragraphs(entry["core_breakdown"]))

    related_dispatches = [
        all_entries[(idx + offset) % len(all_entries)]
        for offset in range(1, min(4, len(all_entries)))
    ]
    related_html = "\n".join(
        f'<li><span class="mesh-tag">[{esc(r["archetype"])}]</span>'
        f'<a href="{BASE_URL}/{DIVISION_SLUG}/{esc(r["slug"])}/">{esc(r["title_tag"])}</a></li>'
        for r in related_dispatches
    )
    ecosystem_html = "\n".join(
        f'<li><span class="mesh-tag">[{esc(kind)}]</span>'
        f'<a href="{esc(url)}">{esc(title)}</a></li>'
        for title, url, kind in existing_mesh
    )

    share_payload = f'{entry["social_hook"]}\n\n{page_url}'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(entry["title_tag"])} | FM Media Enterprises</title>
  <meta name="description" content="{esc(entry["meta_description"])}" />
  <link rel="canonical" href="{esc(page_url)}" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{esc(entry["title_tag"])}" />
  <meta property="og:description" content="{esc(entry["meta_description"])}" />
  <meta property="og:url" content="{esc(page_url)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(entry["title_tag"])}" />
  <meta name="twitter:description" content="{esc(entry["meta_description"])}" />
  {safe_jsonld(schema)}
  <style>
{SHARED_CSS}
  </style>
</head>
<body>
  {render_topbar("entry")}
  <main class="container">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="{BASE_URL}/">Hub Home</a>
      <span>/</span>
      <a href="{esc(hub_url)}">Dispatches</a>
      <span>/</span>
      <span>{esc(entry["slug"])}</span>
    </nav>

    <span class="eyebrow">// DISPATCH // {esc(entry["archetype"].upper())}</span>
    <h1>{esc(entry["h1_hook"])}</h1>

    <section class="tension-banner" aria-label="Operational Takeaway and Primary Action">
      <div class="tension-copy">
        <span class="tension-badge">BOTTLENECK INTERVENTION</span>
        <p>{esc(entry["meta_description"])}</p>
      </div>
      <a class="btn-primary-cta" href="{esc(entry["cta_url"])}" target="_blank" rel="noopener noreferrer">{esc(entry["cta_text"])}</a>
    </section>

    <section class="matrix-wrap" aria-labelledby="contrast-heading">
      <div class="matrix-header">
        <h2 id="contrast-heading">Execution Contrast Matrix</h2>
        <span>INDUSTRY DRIFT VS. COMPRESSED OUTPUT</span>
      </div>
      <div class="table-scroll">
        <table class="contrast-matrix">
          <thead>
            <tr>
              <th scope="col" class="col-slow">Traditional / Slow / Expensive Method</th>
              <th scope="col" class="col-fast">Compressed / Zero-Cost Execution</th>
            </tr>
          </thead>
          <tbody>
            {contrast_rows}
          </tbody>
        </table>
      </div>
    </section>

    <section class="breakdown-panel" aria-labelledby="breakdown-heading">
      <span class="eyebrow">// SEARCH ANSWER &amp; CLINICAL BREAKDOWN</span>
      <h2 id="breakdown-heading" class="section-heading">{esc(search_q)}</h2>
      {breakdown_html}
    </section>

    <section class="hook-box" aria-labelledby="hook-heading">
      <div class="hook-box-head">
        <span id="hook-heading" class="hook-box-label">// SHAREABLE OPERATOR TAKE (&le;280 CHARS + CANONICAL)</span>
        <button type="button" class="btn-copy" id="copyTakeBtn">Copy Take</button>
      </div>
      <pre class="hook-text" id="socialHookText">{esc(share_payload)}</pre>
    </section>

    <section class="section-block" aria-labelledby="mesh-heading">
      <span class="eyebrow">// INTERNAL LINK MESH</span>
      <h2 id="mesh-heading" class="section-heading">Next Briefs &amp; Live Utilities</h2>
      <div class="mesh-grid">
        <div class="mesh-panel">
          <h3>Related Dispatches</h3>
          <ul class="mesh-list">
            {related_html}
          </ul>
        </div>
        <div class="mesh-panel">
          <h3>Ecosystem Tools &amp; Wiki</h3>
          <ul class="mesh-list">
            {ecosystem_html}
          </ul>
        </div>
      </div>
    </section>
  </main>
  {render_footer()}
  <script>
    (function () {{
      var btn = document.getElementById("copyTakeBtn");
      var textEl = document.getElementById("socialHookText");
      if (!btn || !textEl) return;
      btn.addEventListener("click", function () {{
        var payload = textEl.textContent || "";
        function confirmCopy() {{
          btn.textContent = "Copied Take + URL";
          btn.classList.add("copied");
          window.setTimeout(function () {{
            btn.textContent = "Copy Take";
            btn.classList.remove("copied");
          }}, 2200);
        }}
        if (navigator.clipboard && navigator.clipboard.writeText) {{
          navigator.clipboard.writeText(payload).then(confirmCopy).catch(function () {{
            fallbackCopy(payload);
          }});
        }} else {{
          fallbackCopy(payload);
        }}
        function fallbackCopy(val) {{
          var ta = document.createElement("textarea");
          ta.value = val;
          ta.setAttribute("readonly", "");
          ta.style.position = "absolute";
          ta.style.left = "-9999px";
          document.body.appendChild(ta);
          ta.select();
          try {{ document.execCommand("copy"); confirmCopy(); }} catch (e) {{}}
          document.body.removeChild(ta);
        }}
      }});
    }})();
  </script>
</body>
</html>
"""


def render_hub_page(
    entries: list[dict],
    existing_mesh: list[tuple[str, str, str]],
    today_iso: str,
) -> str:
    hub_url = f"{BASE_URL}/{DIVISION_SLUG}/"
    archetypes: list[str] = []
    for e in entries:
        if e["archetype"] not in archetypes:
            archetypes.append(e["archetype"])

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": f"{hub_url}#collection",
                "name": f"{DIVISION_TITLE} | FM Media Enterprises",
                "description": DIVISION_SUBTITLE,
                "url": hub_url,
                "dateModified": today_iso,
                "publisher": {"@type": "Organization", "name": "FM Media Enterprises", "url": f"{BASE_URL}/"},
            },
            {
                "@type": "BreadcrumbList",
                "@id": f"{hub_url}#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Hub Home", "item": f"{BASE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Dispatches", "item": hub_url},
                ],
            },
        ],
    }

    pills_html = '<button type="button" class="filter-pill active" data-filter="ALL">All Dispatches (' + str(len(entries)) + ")</button>\n"
    pills_html += "\n".join(
        f'<button type="button" class="filter-pill" data-filter="{esc(a)}">{esc(a)}</button>'
        for a in archetypes
    )

    cards_html = "\n".join(
        f"""<article class="dispatch-card" data-archetype="{esc(e["archetype"])}">
  <div>
    <span class="card-tag">{esc(e["archetype"])}</span>
    <h2><a href="{BASE_URL}/{DIVISION_SLUG}/{esc(e["slug"])}/" style="color:inherit;">{esc(e["title_tag"])}</a></h2>
    <p>{esc(e["meta_description"])}</p>
  </div>
  <a class="card-link" href="{BASE_URL}/{DIVISION_SLUG}/{esc(e["slug"])}/">Read Dispatch &rarr;</a>
</article>"""
        for e in entries
    )

    ecosystem_html = "\n".join(
        f'<li><span class="mesh-tag">[{esc(kind)}]</span>'
        f'<a href="{esc(url)}">{esc(title)}</a></li>'
        for title, url, kind in existing_mesh
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(DIVISION_TITLE)} | FM Media Enterprises</title>
  <meta name="description" content="{esc(DIVISION_SUBTITLE)}" />
  <link rel="canonical" href="{esc(hub_url)}" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{esc(DIVISION_TITLE)} | FM Media Enterprises" />
  <meta property="og:description" content="{esc(DIVISION_SUBTITLE)}" />
  <meta property="og:url" content="{esc(hub_url)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(DIVISION_TITLE)} | FM Media Enterprises" />
  <meta name="twitter:description" content="{esc(DIVISION_SUBTITLE)}" />
  {safe_jsonld(schema)}
  <style>
{SHARED_CSS}
  </style>
</head>
<body>
  {render_topbar("dispatches")}
  <main class="container">
    <span class="eyebrow">// HUMAN ATTENTION &amp; TRAFFIC DIVISION</span>
    <h1>{esc(DIVISION_TITLE)}</h1>
    <p class="hero-subtitle">{esc(DIVISION_SUBTITLE)}</p>

    <section class="tension-banner" aria-label="Flagship System">
      <div class="tension-copy">
        <span class="tension-badge">ZERO-OVERHEAD DEPLOYMENT</span>
        <p>Stop burning months on SaaS rent, multi-week launch calendars, and half-built folders. Ship one focused asset to live checkout in 90 minutes.</p>
      </div>
      <a class="btn-primary-cta" href="https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true" target="_blank" rel="noopener noreferrer">Deploy The Compression System &rarr;</a>
    </section>

    <div class="filter-bar" role="group" aria-label="Filter dispatches by archetype">
      {pills_html}
    </div>

    <section class="feed-grid" id="dispatchFeed" aria-label="Dispatches Feed">
      {cards_html}
    </section>

    <section class="mesh-panel" aria-labelledby="hub-mesh-heading">
      <h3 id="hub-mesh-heading">Ecosystem Utilities &amp; Canonical Wiki</h3>
      <ul class="mesh-list">
        {ecosystem_html}
      </ul>
    </section>
  </main>
  {render_footer()}
  <script>
    (function () {{
      var pills = document.querySelectorAll(".filter-pill");
      var cards = document.querySelectorAll(".dispatch-card");
      pills.forEach(function (pill) {{
        pill.addEventListener("click", function () {{
          var target = pill.getAttribute("data-filter");
          pills.forEach(function (p) {{ p.classList.remove("active"); }});
          pill.classList.add("active");
          cards.forEach(function (card) {{
            var arch = card.getAttribute("data-archetype");
            if (target === "ALL" || arch === target) {{
              card.classList.remove("hidden");
            }} else {{
              card.classList.add("hidden");
            }}
          }});
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def safe_append_sitemap(entries: list[dict], today_iso: str) -> int:
    """Safely parse sitemap.xml, preserve 100% of existing nodes, deduplicate, and append."""
    ET.register_namespace("", SITEMAP_NS)
    if SITEMAP_PATH.exists():
        tree = ET.parse(SITEMAP_PATH)
        root = tree.getroot()
    else:
        root = ET.Element(f"{{{SITEMAP_NS}}}urlset")
        tree = ET.ElementTree(root)

    existing_locs: set[str] = set()
    for url_el in root.findall(f"{{{SITEMAP_NS}}}url"):
        loc_el = url_el.find(f"{{{SITEMAP_NS}}}loc")
        if loc_el is not None and loc_el.text:
            existing_locs.add(loc_el.text.strip())

    candidate_urls = [f"{BASE_URL}/{DIVISION_SLUG}/"] + [
        f"{BASE_URL}/{DIVISION_SLUG}/{e['slug']}/" for e in entries
    ]

    added = 0
    for target_url in candidate_urls:
        if target_url in existing_locs:
            continue
        url_el = ET.SubElement(root, f"{{{SITEMAP_NS}}}url")
        loc_el = ET.SubElement(url_el, f"{{{SITEMAP_NS}}}loc")
        loc_el.text = target_url
        lastmod_el = ET.SubElement(url_el, f"{{{SITEMAP_NS}}}lastmod")
        lastmod_el.text = today_iso
        freq_el = ET.SubElement(url_el, f"{{{SITEMAP_NS}}}changefreq")
        freq_el.text = "weekly"
        existing_locs.add(target_url)
        added += 1

    ET.indent(tree, space="  ")
    tree.write(SITEMAP_PATH, encoding="utf-8", xml_declaration=True)
    SITEMAP_PATH.write_text(SITEMAP_PATH.read_text(encoding="utf-8").rstrip() + "\n", encoding="utf-8")
    return added


def safe_append_llms_txt(entries: list[dict]) -> None:
    """
    Safely insert or refresh `## Attention Dispatches` BEFORE `## Canonical Reference Wiki`.
    wiki_compiler.py splits llms.txt at `## Canonical Reference Wiki` daily—placing this
    section above that marker prevents daily overwrites.
    """
    section_lines = [LLMS_SECTION_HEADER]
    section_lines.append(
        f"- [{DIVISION_TITLE}]({BASE_URL}/{DIVISION_SLUG}/): {DIVISION_SUBTITLE}"
    )
    for e in entries:
        url = f"{BASE_URL}/{DIVISION_SLUG}/{e['slug']}/"
        section_lines.append(f"- [{e['title_tag']}]({url}): {e['meta_description']}")
    new_block = "\n".join(section_lines)

    if not LLMS_PATH.exists():
        LLMS_PATH.write_text(new_block + "\n", encoding="utf-8")
        return

    content = LLMS_PATH.read_text(encoding="utf-8")

    lines = content.splitlines()
    cleaned_lines: list[str] = []
    skipping = False
    for line in lines:
        if line.strip() == LLMS_SECTION_HEADER:
            skipping = True
            continue
        if skipping and line.startswith("## "):
            skipping = False
        if not skipping:
            cleaned_lines.append(line)

    cleaned_text = "\n".join(cleaned_lines).rstrip()
    if LLMS_WIKI_MARKER in cleaned_text:
        before_wiki, wiki_and_after = cleaned_text.split(LLMS_WIKI_MARKER, 1)
        updated = f"{before_wiki.rstrip()}\n\n{new_block}\n\n{LLMS_WIKI_MARKER}{wiki_and_after}\n"
    else:
        updated = f"{cleaned_text}\n\n{new_block}\n"

    LLMS_PATH.write_text(updated, encoding="utf-8")


def main() -> None:
    entries = load_entries()
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    existing_mesh = discover_existing_tools_and_wiki()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for idx, entry in enumerate(entries):
        slug = entry["slug"].strip("/")
        entry_dir = OUT_DIR / slug
        entry_dir.mkdir(parents=True, exist_ok=True)
        page_html = render_entry_page(entry, idx, entries, existing_mesh, today_iso)
        (entry_dir / "index.html").write_text(page_html, encoding="utf-8")

    hub_html = render_hub_page(entries, existing_mesh, today_iso)
    (OUT_DIR / "index.html").write_text(hub_html, encoding="utf-8")

    added_urls = safe_append_sitemap(entries, today_iso)
    safe_append_llms_txt(entries)

    print(
        f"Compiled {len(entries)} dispatch pages + /{DIVISION_SLUG}/index.html | "
        f"Appended {added_urls} new URLs to {SITEMAP_PATH} | Synced {LLMS_PATH}."
    )


if __name__ == "__main__":
    main()

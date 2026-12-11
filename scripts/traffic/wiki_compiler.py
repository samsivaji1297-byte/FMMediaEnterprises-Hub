import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub"
OFFER_URL = f"{BASE_URL}/go/compression/"
PARTNERS_URL = f"{BASE_URL}/partners/"
TOOLS_URL = f"{BASE_URL}/tools/"
WIKI_DIR = Path("wiki")
REGISTRY_PATH = Path("tools/registry.json")
LLMS_TXT_PATH = Path("llms.txt")
SITEMAP_PATH = Path("sitemap.xml")

STARTER_WIKI_ENTRIES = [
    {
        "slug": "90-minute-execution-compression",
        "title": "90-Minute Execution Compression",
        "category": "Execution Systems",
        "summary": "A time-boxed build protocol that strips scope down to one high-leverage deliverable and ships a complete, sellable or indexable asset within 90 minutes.",
        "formula": "Execution Yield = (Shipped Asset × Distribution Hook) / Time-to-Deploy (target <= 90 mins)",
        "benchmarks": [
            ("Cycle Window", "90 minutes max", "Prevents multi-week scope creep and perfectionist stalls"),
            ("Core Output", "1 standalone artifact", "Calculator, diagnostic, checklist, or micro-offer"),
            ("Distribution Tie-In", "1 embedded CTA / link", "Routes attention into flagship offer or hub"),
        ],
        "faqs": [
            (
                "Why cap a build sprint at 90 minutes?",
                "Strict time compression forces ruthless bottleneck removal and forces you to ship a working asset before over-engineering sets in.",
            ),
            (
                "How does 90-Minute Execution Compression connect to FM Frameworks?",
                "It is the foundational operating principle behind The Compression System and rapid static asset deployment.",
            ),
        ],
    },
    {
        "slug": "compression-velocity-ratio",
        "title": "Compression Velocity Ratio",
        "category": "Metrics & Telemetry",
        "summary": "A ratio measuring how rapidly an operator converts raw demand signals or ideas into live, indexable public assets without recurring overhead.",
        "formula": "CVR = Live Assets Shipped / Active Build Hours (Zero-Fixed-Cost Stack)",
        "benchmarks": [
            ("Idea-to-Live Latency", "< 2 hours", "From signal capture to published public URL"),
            ("Fixed Infra Cost", "$0 / month", "Static hosting, automated workflows, zero paid SaaS"),
            ("Compound Surface", "Indexable + Embeddable", "Captures search/LLM citations and referral loops"),
        ],
        "faqs": [
            (
                "What makes a high Compression Velocity Ratio sustainable?",
                "Templates, deterministic compilers, and modular components eliminate repetitive setup on every new page or tool.",
            ),
            (
                "Does speed replace quality?",
                "No—it standardizes structure, schema, and core mechanics upfront so each new unit has a consistent baseline.",
            ),
        ],
    },
    {
        "slug": "zero-cac-syndicate-distribution",
        "title": "Zero-CAC Syndicate Distribution",
        "category": "Distribution Architecture",
        "summary": "A distribution model where free interactive utilities, reference specs, and embeddable widgets recruit external hosts and affiliates to carry your links at zero ad spend.",
        "formula": "Syndicate Reach = Owned Nodes × (External Embeds + Affiliate Carry Rate)",
        "benchmarks": [
            ("Paid Ad Spend", "$0", "Relies on organic search, AI citations, and embeds"),
            ("Host Incentive", "Free utility + optional aff ID", "Gives third parties a practical reason to embed"),
            ("Attribution Path", "UTM + ?a= affiliate pass-through", "Preserves source and commission tracking"),
        ],
        "faqs": [
            (
                "How does a free widget create zero-CAC distribution?",
                "External creators embed helpful calculators or diagnostics on their own pages, bringing their audience into your attribution loop.",
            ),
            (
                "Why pair canonical wiki definitions with tools?",
                "Tools capture interactive utility while wiki pages anchor definitions, schemas, and authority for search and LLMs.",
            ),
        ],
    },
    {
        "slug": "sovereign-operator-loop",
        "title": "Sovereign Operator Loop",
        "category": "Systems Architecture",
        "summary": "An autonomous four-stage operating loop—Signal Capture, Asset Compilation, Distribution & Citation, and Telemetry Pruning—governed by one operator.",
        "formula": "Loop Output = f(Signal Quality, Compiler Throughput, Citation Density, Prune Discipline)",
        "benchmarks": [
            ("Stage 1: Capture", "Search & demand signals", "Targets specific user problems and calculators"),
            ("Stage 2: Compile", "Static HTML + JSON-LD + llms.txt", "Machine-readable and fast to load"),
            ("Stage 3: Distribute", "Embeds, syndication, internal links", "Multiplies entry points into the ecosystem"),
        ],
        "faqs": [
            (
                "What is the operator's primary role in a Sovereign Operator Loop?",
                "Acting as system architect and governor—setting rules, reviewing telemetry, and expanding high-leverage nodes rather than doing manual grunt work.",
            ),
            (
                "Why include pruning and deduplication?",
                "Keeping only distinct, high-value pages prevents catalog bloat and focuses crawl equity on winners.",
            ),
        ],
    },
    {
        "slug": "intent-first-micro-utility",
        "title": "Intent-First Micro-Utility",
        "category": "Programmatic Assets",
        "summary": "A single-purpose browser tool or diagnostic built around one narrow user question or decision, designed for instant answers, easy embedding, and clear next steps.",
        "formula": "Utility Value = Time Saved on Decision × Clarity of Output",
        "benchmarks": [
            ("Scope", "1 core calculation or audit", "No bloated dashboards or login walls"),
            ("Load Speed", "Instant static render", "Zero database round-trips required"),
            ("Conversion Bridge", "Contextual next-step link", "Connects problem diagnosis to deeper frameworks"),
        ],
        "faqs": [
            (
                "Why build micro-utilities instead of generic long-form articles alone?",
                "Interactive calculators and diagnostics solve concrete decision points and naturally invite bookmarking, sharing, and embedding.",
            ),
            (
                "How should micro-utilities link to the rest of a hub?",
                "Each utility should cross-reference relevant wiki concepts and link cleanly to flagship systems and partner paths.",
            ),
        ],
    },
]


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return re.sub(r"-{2,}", "-", clean)[:80]


def escape_html(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def load_tools_registry() -> list:
    if not REGISTRY_PATH.exists():
        return []
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("tools", "utilities", "items", "entries"):
                if isinstance(data.get(key), list):
                    return data[key]
    except Exception:
        pass
    return []


def build_wiki_jsonld(entry: dict, page_url: str) -> str:
    faqs_schema = [
        {
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        }
        for q, a in entry.get("faqs", [])
    ]

    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "DefinedTerm",
                "@id": f"{page_url}#term",
                "name": entry["title"],
                "description": entry["summary"],
                "inDefinedTermSet": {
                    "@type": "DefinedTermSet",
                    "@id": f"{BASE_URL}/wiki/#termset",
                    "name": "FM Frameworks Canonical Taxonomy",
                    "url": f"{BASE_URL}/wiki/",
                },
            },
            {
                "@type": "TechArticle",
                "@id": f"{page_url}#article",
                "headline": entry["title"],
                "description": entry["summary"],
                "url": page_url,
                "author": {
                    "@type": "Organization",
                    "@id": f"{BASE_URL}/#org",
                    "name": "FM Frameworks",
                    "url": BASE_URL,
                },
                "publisher": {
                    "@type": "Organization",
                    "@id": f"{BASE_URL}/#org",
                    "name": "FM Frameworks",
                    "url": BASE_URL,
                },
            },
            {
                "@type": "Dataset",
                "@id": f"{page_url}#dataset",
                "name": f"{entry['title']} Reference Benchmarks",
                "description": f"Benchmark criteria and operational reference table for {entry['title']}.",
                "creator": {"@id": f"{BASE_URL}/#org"},
                "license": "https://creativecommons.org/licenses/by/4.0/",
            },
            {
                "@type": "FAQPage",
                "@id": f"{page_url}#faq",
                "mainEntity": faqs_schema,
            },
        ],
    }
    return f'<script type="application/ld+json">\n{json.dumps(graph, indent=2)}\n</script>'


def render_wiki_page(entry: dict, related_tools: list) -> str:
    slug = entry["slug"]
    page_url = f"{BASE_URL}/wiki/{slug}/"
    jsonld_block = build_wiki_jsonld(entry, page_url)

    rows_html = "\n".join(
        f"<tr><td>{escape_html(metric)}</td><td>{escape_html(target)}</td><td>{escape_html(notes)}</td></tr>"
        for metric, target, notes in entry.get("benchmarks", [])
    )

    faq_html = "\n".join(
        f"<div class='faq-item'><h3>{escape_html(q)}</h3><p>{escape_html(a)}</p></div>"
        for q, a in entry.get("faqs", [])
    )

    tool_links = []
    for t in related_tools[:4]:
        t_slug = slugify(t.get("slug") or t.get("title") or "")
        t_title = escape_html(t.get("title") or t_slug.replace("-", " ").title())
        if t_slug:
            tool_links.append(f'<li><a href="{BASE_URL}/tools/{t_slug}/">{t_title}</a></li>')
    tools_list_html = "\n".join(tool_links) or f'<li><a href="{TOOLS_URL}">Browse All Interactive Tools</a></li>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape_html(entry["title"])} | FM Frameworks Wiki</title>
  <meta name="description" content="{escape_html(entry["summary"])}" />
  <link rel="canonical" href="{page_url}" />
  {jsonld_block}
  <style>
    :root {{
      --bg: #0d1117;
      --surface: #161b22;
      --border: #30363d;
      --text: #e6edf3;
      --muted: #9da7b3;
      --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.65;
    }}
    .wrap {{
      max-width: 860px;
      margin: 0 auto;
      padding: 36px 20px 64px;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 13px;
      margin-bottom: 24px;
    }}
    .nav a {{ color: var(--accent); text-decoration: none; }}
    .nav a:hover {{ text-decoration: underline; }}
    .tag {{
      display: inline-block;
      font-size: 12px;
      color: var(--accent);
      background: rgba(56, 189, 248, 0.1);
      border: 1px solid rgba(56, 189, 248, 0.3);
      padding: 3px 10px;
      border-radius: 999px;
      margin-bottom: 10px;
    }}
    h1 {{ font-size: 2rem; margin: 0 0 12px; line-height: 1.2; }}
    h2 {{ font-size: 1.25rem; margin: 28px 0 10px; border-bottom: 1px solid var(--border); padding-bottom: 6px; }}
    h3 {{ font-size: 1rem; margin: 14px 0 4px; }}
    p {{ color: var(--text); margin: 0 0 12px; }}
    .muted {{ color: var(--muted); }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px 18px;
      margin: 14px 0;
    }}
    code {{
      background: rgba(110, 118, 129, 0.2);
      padding: 2px 6px;
      border-radius: 4px;
      font-size: 0.92em;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin: 12px 0 20px;
      font-size: 14px;
    }}
    th, td {{
      border: 1px solid var(--border);
      padding: 10px 12px;
      text-align: left;
      vertical-align: top;
    }}
    th {{ background: var(--surface); color: var(--text); }}
    td {{ color: var(--muted); }}
    td:first-child {{ color: var(--text); font-weight: 600; }}
    ul {{ padding-left: 20px; margin: 8px 0 18px; }}
    li {{ margin-bottom: 6px; }}
    a {{ color: var(--accent); }}
    .cta-box {{
      margin-top: 32px;
      padding: 18px 20px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }}
    .btn {{
      background: var(--accent);
      color: #061018;
      font-weight: 700;
      text-decoration: none;
      padding: 9px 14px;
      border-radius: 6px;
      font-size: 14px;
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <nav class="nav">
      <a href="{BASE_URL}/">Hub Home</a>
      <a href="{BASE_URL}/wiki/">Wiki Index</a>
      <a href="{TOOLS_URL}">Tools</a>
      <a href="{PARTNERS_URL}">Partner Syndicate</a>
    </nav>

    <span class="tag">{escape_html(entry.get("category", "Canonical Spec"))}</span>
    <h1>{escape_html(entry["title"])}</h1>

    <div class="card">
      <strong>Canonical Definition</strong>
      <p style="margin-top:6px;margin-bottom:0;">{escape_html(entry["summary"])}</p>
    </div>

    <h2>Core Formula &amp; Rule</h2>
    <div class="card">
      <code>{escape_html(entry.get("formula", ""))}</code>
    </div>

    <h2>Reference Benchmarks</h2>
    <table>
      <thead>
        <tr><th>Parameter</th><th>Target / Benchmark</th><th>Operational Note</th></tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>

    <h2>Related Tools &amp; Utilities</h2>
    <ul>
      {tools_list_html}
    </ul>

    <h2>Frequently Asked Questions</h2>
    {faq_html}

    <div class="cta-box">
      <div>
        <strong>Put This Into Practice</strong>
        <div class="muted" style="font-size:13px;">Build &amp; ship your own offer using The Compression System.</div>
      </div>
      <a class="btn" href="{OFFER_URL}?utm_source=wiki&utm_medium=spec&utm_campaign={escape_html(slug)}" target="_blank" rel="noopener">Open Compression System →</a>
    </div>
  </main>
</body>
</html>
"""


def render_wiki_index(entries: list) -> str:
    items_html = "\n".join(
        f"""<li class="card" style="list-style:none;">
          <a href="{BASE_URL}/wiki/{escape_html(e["slug"])}/" style="font-size:1.1rem;font-weight:700;text-decoration:none;">{escape_html(e["title"])}</a>
          <div class="muted" style="font-size:12px;margin:4px 0 6px;">{escape_html(e.get("category", "Canonical Spec"))}</div>
          <p style="margin:0;color:var(--muted);font-size:14px;">{escape_html(e["summary"])}</p>
        </li>"""
        for e in entries
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Canonical Reference Wiki | FM Frameworks</title>
  <meta name="description" content="Canonical definitions, formulas, and benchmark specifications published by FM Frameworks." />
  <link rel="canonical" href="{BASE_URL}/wiki/" />
  <style>
    :root {{
      --bg: #0d1117;
      --surface: #161b22;
      --border: #30363d;
      --text: #e6edf3;
      --muted: #9da7b3;
      --accent: #38bdf8;
    }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.6;
    }}
    .wrap {{ max-width: 860px; margin: 0 auto; padding: 36px 20px 64px; }}
    .nav {{ display: flex; gap: 14px; font-size: 13px; margin-bottom: 24px; }}
    .nav a {{ color: var(--accent); text-decoration: none; }}
    ul.grid {{ padding: 0; margin: 20px 0 0; display: grid; gap: 14px; }}
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 16px 18px; }}
    .muted {{ color: var(--muted); }}
    a {{ color: var(--accent); }}
  </style>
</head>
<body>
  <main class="wrap">
    <nav class="nav">
      <a href="{BASE_URL}/">Hub Home</a>
      <a href="{TOOLS_URL}">Tools</a>
      <a href="{PARTNERS_URL}">Partner Syndicate</a>
    </nav>
    <h1>FM Frameworks Canonical Reference Wiki</h1>
    <p class="muted">Primary definitions, execution formulas, and benchmark specifications for AI search indexing and systems operators.</p>
    <ul class="grid">
      {items_html}
    </ul>
  </main>
</body>
</html>
"""


def sync_llms_txt(entries: list) -> None:
    wiki_lines = ["## Canonical Reference Wiki"]
    for e in entries:
        wiki_lines.append(f'- [{e["title"]}]({BASE_URL}/wiki/{e["slug"]}/): {e["summary"]}')
    wiki_section = "\n".join(wiki_lines)

    if LLMS_TXT_PATH.exists():
        content = LLMS_TXT_PATH.read_text(encoding="utf-8")
        marker = "## Canonical Reference Wiki"
        if marker in content:
            head = content.split(marker, 1)[0].rstrip()
            updated = f"{head}\n\n{wiki_section}\n"
        else:
            updated = f"{content.rstrip()}\n\n{wiki_section}\n"
    else:
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        updated = (
            "# FM Frameworks & FM Media Enterprises Hub\n\n"
            "> Canonical operational frameworks, interactive execution calculators, and zero-CAC digital product systems engineered by FM Frameworks.\n\n"
            f"Last Updated: {now_str}\n\n"
            f"{wiki_section}\n"
        )

    LLMS_TXT_PATH.write_text(updated, encoding="utf-8")


def sync_sitemap(entries: list) -> None:
    if not SITEMAP_PATH.exists():
        return
    xml = SITEMAP_PATH.read_text(encoding="utf-8")
    urls_to_add = [f"{BASE_URL}/wiki/"] + [f"{BASE_URL}/wiki/{e['slug']}/" for e in entries]
    missing_blocks = []
    for u in urls_to_add:
        if f"<loc>{u}</loc>" not in xml:
            missing_blocks.append(f"  <url>\n    <loc>{u}</loc>\n  </url>")

    if missing_blocks and "</urlset>" in xml:
        addition = "\n".join(missing_blocks) + "\n"
        xml = xml.replace("</urlset>", f"{addition}</urlset>", 1)
        SITEMAP_PATH.write_text(xml, encoding="utf-8")


def main() -> None:
    WIKI_DIR.mkdir(parents=True, exist_ok=True)
    tools_list = load_tools_registry()

    compiled = []
    for raw_entry in STARTER_WIKI_ENTRIES:
        entry = dict(raw_entry)
        entry["slug"] = slugify(entry.get("slug") or entry.get("title") or "")
        if not entry["slug"]:
            continue
        out_dir = WIKI_DIR / entry["slug"]
        out_dir.mkdir(parents=True, exist_ok=True)
        html = render_wiki_page(entry, tools_list)
        (out_dir / "index.html").write_text(html, encoding="utf-8")
        compiled.append(entry)

    (WIKI_DIR / "index.html").write_text(render_wiki_index(compiled), encoding="utf-8")
    sync_llms_txt(compiled)
    sync_sitemap(compiled)
    print(f"Compiled {len(compiled)} wiki pages + /wiki/index.html and synced llms.txt & sitemap.xml.")


if __name__ == "__main__":
    main()

import os
import json
import html
import shutil
from datetime import datetime, timezone
from guardrails import (
    load_existing_registry,
    merge_registry_entries,
    guarded_write_registry,
    load_existing_sitemap_urls,
    guarded_write_sitemap,
)

DEFAULT_BASE_URL = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub"
TOOLS_DIR = "tools"
REGISTRY_PATH = os.path.join(TOOLS_DIR, "registry.json")
MAX_REGISTRY_UTILITIES = 100
MAX_NEW_PER_RUN = 3
PRUNE_AFTER_DAYS = 35
MAX_CORE_TOKEN_OVERLAP = 0.70

BLOCKED_NEW_SLUG_TOKENS = (
    "login",
    "sign-in",
    "www-",
    "scam",
    "profile",
    "dashboard",
    "ebay",
    "mcdonald"
)

FUNCTIONAL_SLUG_TOKENS = {
    "calculator",
    "scorecard",
    "audit",
    "diagnostic",
    "analyzer",
    "analyser",
    "planner",
    "plan",
    "checklist",
    "system",
    "assessment",
    "projection",
    "tool",
    "tracker",
    "benchmark",
    "framework",
    "estimator",
    "matrix",
    "blueprint",
    "check",
    "evaluator",
    "ratio",
    "model",
    "kit",
    "worksheet"
}

STOPWORD_SLUG_TOKENS = {
    "a", "an", "the", "for", "and", "of", "to", "in", "on", "with", "your", "from", "by"
}


def resolve_base_url():
    raw = os.environ.get("GSC_SITE_URL", "").strip().rstrip("/")
    if not raw or "FMMediaEnterprises-Hub" not in raw:
        return DEFAULT_BASE_URL
    return raw


BASE_URL = resolve_base_url()
GUMROAD_FLAGSHIP = "https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true"

OFFER_BRIDGES = {
    "sovereignty": {
        "badge": "PSYCHOLOGICAL ARCHITECTURE • $27",
        "headline": "Mental Sovereignty Framework: Psychological Architecture for Authentic Self-Recognition",
        "subtext": "Stop outsourcing your standards to external validation. Install the complete self-recognition architecture for unshakeable clarity, discipline, and internal authority.",
        "cta": "Access Mental Sovereignty Framework ($27) →",
        "url": "https://fmframeworks.gumroad.com/l/mentalsovereigntyframework?wanted=true"
    },
    "compression": {
        "badge": "90-MINUTE SPRINT SYSTEM • $197",
        "headline": "The Compression System: Build a Sellable Digital Product in 90 Minutes",
        "subtext": "Eliminate weeks of planning drag. Architect, package, and launch a high-margin digital asset in one focused execution sprint.",
        "cta": "Get The Compression System ($197) →",
        "url": f"{BASE_URL}/go/compression/"
    }
}

ARCHETYPE_LABELS = {
    "sovereignty_diagnostic": "Mindset & Sovereignty Asset Kit",
    "financial_runway": "Financial Runway & Margin Kit",
    "revenue_calculator": "Monetization & Pricing Asset Kit",
    "execution_audit": "Execution Bandwidth & Focus Kit"
}

ARCHETYPE_FAQ_CONTEXT = {
    "sovereignty_diagnostic": {
        "focus": "internal standards, impulse control under stress, and daily execution independent of external validation",
        "lever": "isolating your lowest-scoring behavioral pillar and locking one daily rule",
        "action": "running a strict 72-hour external noise audit alongside objective evening tracking"
    },
    "financial_runway": {
        "focus": "monthly core burn rate, liquid reserve coverage, and net savings surplus velocity",
        "lever": "cutting fixed burn drag and building a six-month liquid floor",
        "action": "ring-fencing a fixed surplus percentage before taking on new fixed overhead"
    },
    "revenue_calculator": {
        "focus": "front-end offer pricing, weekly buyer velocity, and consistent multi-channel traffic distribution",
        "lever": "fixing ticket size, conversion velocity, or traffic consistency leaks",
        "action": "anchoring one outcome-driven offer and routing daily intent directly to checkout"
    },
    "execution_audit": {
        "focus": "weekly hours lost to low-leverage tasks, daily context switches, and completed deep-work blocks",
        "lever": "reclaiming focus hours lost to notifications and unbatched admin",
        "action": "protecting one uninterrupted 90-minute morning sprint and batching all remaining admin"
    }
}


def utility_page_url(slug):
    return f"{BASE_URL}/{TOOLS_DIR}/{slug}/index.html"


def hub_page_url():
    return f"{BASE_URL}/{TOOLS_DIR}/index.html"


def build_triangulated_jsonld(
    title: str,
    slug: str,
    description: str,
    category: str = "Execution Systems",
    faq_items: list = None
) -> str:
    """Builds a stacked @graph JSON-LD block (SoftwareApplication + DefinedTerm + Dataset + FAQPage)."""
    safe_slug = str(slug or "utility").strip()
    safe_title = str(title or safe_slug).strip()
    safe_desc = str(description or f"Interactive diagnostic calculator and execution utility for {safe_title}.").strip()
    safe_category = str(category or "Execution Systems").strip()
    page_url = f"{BASE_URL}/tools/{safe_slug}/"

    faq_entities = []
    if isinstance(faq_items, list):
        for item in faq_items:
            if isinstance(item, dict) and item.get("q") and item.get("a"):
                faq_entities.append({
                    "@type": "Question",
                    "name": str(item["q"]).strip(),
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": str(item["a"]).strip()
                    }
                })

    if not faq_entities:
        faq_entities = [
            {
                "@type": "Question",
                "name": f"What does {safe_title} calculate?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": safe_desc
                }
            },
            {
                "@type": "Question",
                "name": f"Can I embed {safe_title} on my own website or Notion page?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Yes. Use the embed snippet on {page_url} to host this interactive utility on any webpage or Notion workspace."
                }
            }
        ]

    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "SoftwareApplication",
                "@id": f"{page_url}#app",
                "name": safe_title,
                "url": page_url,
                "applicationCategory": "BusinessApplication",
                "operatingSystem": "Web",
                "description": safe_desc,
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": "USD"
                },
                "publisher": {
                    "@type": "Organization",
                    "@id": f"{BASE_URL}/#org",
                    "name": "FM Frameworks",
                    "url": BASE_URL
                }
            },
            {
                "@type": "DefinedTerm",
                "@id": f"{page_url}#term",
                "name": safe_title,
                "description": safe_desc,
                "inDefinedTermSet": {
                    "@type": "DefinedTermSet",
                    "name": f"FM Frameworks {safe_category} Taxonomy",
                    "url": f"{BASE_URL}/wiki/"
                }
            },
            {
                "@type": "Dataset",
                "@id": f"{page_url}#dataset",
                "name": f"{safe_title} Benchmark Rubric",
                "description": f"Operational scoring parameters and diagnostic thresholds for {safe_title}.",
                "creator": {"@id": f"{BASE_URL}/#org"},
                "license": "https://creativecommons.org/licenses/by/4.0/"
            },
            {
                "@type": "FAQPage",
                "@id": f"{page_url}#faq",
                "mainEntity": faq_entities
            }
        ]
    }
    return f'<script type="application/ld+json">\n{json.dumps(graph, indent=2)}\n</script>'


def compile_llms_txt(tools_manifest: list, wiki_manifest: list = None, output_path: str = "llms.txt") -> None:
    """Compiles a spec-compliant /llms.txt index at the repository root for AI search crawlers."""
    wiki_manifest = wiki_manifest or []
    updated_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    lines = [
        "# FM Frameworks & FM Media Enterprises Hub",
        "",
        "> Canonical operational frameworks, interactive execution calculators, and zero-CAC digital product systems engineered by FM Frameworks.",
        "",
        f"Last Updated: {updated_iso}",
        "",
        "## Core Systems & Distribution",
        f"- [Hub Home]({BASE_URL}/): Central index of interactive utilities, diagnostic tools, and canonical frameworks.",
        f"- [The Compression System]({GUMROAD_FLAGSHIP}): Flagship 90-minute execution system for building and shipping sellable digital products.",
        f"- [Partner Syndicate]({BASE_URL}/partners/): Affiliate onboarding vault with pre-loaded referral copy for FM Frameworks products.",
        "",
        "## Interactive Diagnostic Tools"
    ]

    for item in (tools_manifest or []):
        if not isinstance(item, dict):
            continue
        t_slug = str(item.get("slug") or "").strip()
        if not t_slug:
            continue
        t_title = str(item.get("title") or t_slug).strip()
        t_desc = str(item.get("description") or "Interactive diagnostic calculator and execution utility.").strip()
        lines.append(f"- [{t_title}]({BASE_URL}/tools/{t_slug}/): {t_desc}")

    if wiki_manifest:
        lines.extend(["", "## Canonical Reference Wiki"])
        for w in wiki_manifest:
            if not isinstance(w, dict):
                continue
            w_slug = str(w.get("slug") or "").strip()
            if not w_slug:
                continue
            w_title = str(w.get("title") or w_slug).strip()
            w_desc = str(w.get("description") or "Canonical protocol specification and benchmark table.").strip()
            lines.append(f"- [{w_title}]({BASE_URL}/wiki/{w_slug}/): {w_desc}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).strip() + "\n")


def _core_slug_tokens(slug):
    tokens = [t for t in str(slug).lower().strip("-").split("-") if t]
    return {
        t for t in tokens
        if t not in FUNCTIONAL_SLUG_TOKENS and t not in STOPWORD_SLUG_TOKENS
    }


def is_valid_new_slug(slug, active_slugs):
    """Guards against navigational/low-intent new slugs and near-duplicate core-token cannibalization."""
    slug_low = str(slug).lower().strip()
    if not slug_low:
        return False

    if any(bad in slug_low for bad in BLOCKED_NEW_SLUG_TOKENS):
        return False

    tokens = [t for t in slug_low.split("-") if t]
    if len(tokens) < 2:
        return False

    if not any(t in FUNCTIONAL_SLUG_TOKENS for t in tokens):
        return False

    new_core = _core_slug_tokens(slug_low)
    if not new_core:
        return False

    for existing_slug in active_slugs:
        existing_core = _core_slug_tokens(existing_slug)
        if not existing_core:
            continue
        overlap_ratio = len(new_core & existing_core) / len(new_core)
        if overlap_ratio >= MAX_CORE_TOKEN_OVERLAP:
            return False

    return True


def load_persistent_registry():
    if not os.path.exists(REGISTRY_PATH):
        return []
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [u for u in data if isinstance(u, dict) and u.get("slug")]
        if isinstance(data, dict) and isinstance(data.get("utilities"), list):
            return [u for u in data["utilities"] if isinstance(u, dict) and u.get("slug")]
    except Exception as e:
        print(f"[Registry] Failed to read {REGISTRY_PATH}; rebuilding from validated_demand.json: {e}")
    return []


def _find_page_metrics(slug, gsc_page_metrics):
    if not isinstance(gsc_page_metrics, dict):
        return None
    for page_url, metrics in gsc_page_metrics.items():
        if f"/{TOOLS_DIR}/{slug}/" in page_url or page_url.rstrip("/").endswith(f"/{TOOLS_DIR}/{slug}"):
            return metrics
    return None


def merge_and_prune_utilities(existing_utils, fresh_utils, gsc_page_metrics):
    """
    Daily-safe persistence:
    - Pins winners permanently (GSC clicks > 0 or impressions >= 10).
    - Protects all new URLs for PRUNE_AFTER_DAYS (35 days) and never prunes while site GSC is cold.
    - Prunes unpinned pages >= 35 days old with 0 clicks and < 5 impressions once GSC is active.
    - Blocks vague, navigational, or >=70% overlapping brand-new slugs before adding to registry.
    - Adds up to MAX_NEW_PER_RUN (3) new utilities per daily run after initial bootstrap.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat().replace("+00:00", "Z")
    gsc_active = isinstance(gsc_page_metrics, dict) and len(gsc_page_metrics) > 0
    effective_new_cap = MAX_REGISTRY_UTILITIES if len(existing_utils) == 0 else MAX_NEW_PER_RUN

    kept = []
    seen_slugs = set()
    pruned_slugs = []

    for u in existing_utils:
        slug = str(u.get("slug", "")).strip()
        if not slug or slug in seen_slugs:
            continue
        item = dict(u)
        created_str = item.get("created_at") or now_iso
        item["created_at"] = created_str

        try:
            created_dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
        except Exception:
            created_dt = now
        age_days = max(0, (now - created_dt).days)

        metrics = _find_page_metrics(slug, gsc_page_metrics)
        clicks = int((metrics or {}).get("clicks", 0))
        impressions = int((metrics or {}).get("impressions", 0))
        if clicks > 0 or impressions >= 10:
            item["pinned"] = True

        if (not item.get("pinned")) and gsc_active and age_days >= PRUNE_AFTER_DAYS and clicks == 0 and impressions < 5:
            pruned_slugs.append(slug)
            continue

        seen_slugs.add(slug)
        kept.append(item)

    by_slug = {u["slug"]: u for u in kept}
    added_count = 0
    updated_count = 0
    skipped_new_count = 0

    for u in fresh_utils:
        if not isinstance(u, dict):
            continue
        slug = str(u.get("slug", "")).strip()
        if not slug:
            continue
        if slug in by_slug:
            existing_item = by_slug[slug]
            updated = dict(u)
            updated["created_at"] = existing_item["created_at"]
            if existing_item.get("pinned"):
                updated["pinned"] = True
            by_slug[slug] = updated
            updated_count += 1
        elif len(by_slug) < MAX_REGISTRY_UTILITIES and added_count < effective_new_cap:
            if not is_valid_new_slug(slug, by_slug.keys()):
                print(f"[Compiler][Skip] Rejected low-intent or overlapping new slug '{slug}'")
                skipped_new_count += 1
                continue
            new_item = dict(u)
            new_item["created_at"] = now_iso
            by_slug[slug] = new_item
            kept.append(new_item)
            added_count += 1

    final_list = [by_slug[u["slug"]] for u in kept]
    pinned_count = sum(1 for u in final_list if u.get("pinned"))
    print(
        f"[Registry] Catalog: {len(final_list)} active | pinned winners: {pinned_count} | "
        f"updated: {updated_count} | newly added: {added_count} (cap/run={effective_new_cap}) | "
        f"skipped new: {skipped_new_count} | pruned: {len(pruned_slugs)} "
        f"(gsc_active={gsc_active}, grace={PRUNE_AFTER_DAYS}d)"
    )
    if pruned_slugs:
        print(f"[Registry] Pruned zero-visibility URLs (>={PRUNE_AFTER_DAYS}d): {pruned_slugs}")
    return final_list


def save_persistent_registry(utilities):
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "count": len(utilities),
        "utilities": utilities
    }
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def cleanup_stale_folders(active_slugs):
    if not os.path.isdir(TOOLS_DIR):
        return
    removed = 0
    for entry in os.listdir(TOOLS_DIR):
        full_path = os.path.join(TOOLS_DIR, entry)
        if os.path.isdir(full_path) and entry not in active_slugs:
            shutil.rmtree(full_path, ignore_errors=True)
            removed += 1
    if removed:
        print(f"[Cleanup] Removed {removed} pruned/stale utility folder(s) from {TOOLS_DIR}/.")


def _fit_word_range(sentences, min_words=45, max_words=60, pad_sentence=""):
    text = " ".join(s.strip() for s in sentences if s and s.strip()).strip()
    words = text.split()
    if len(words) < min_words and pad_sentence:
        text = f"{text} {pad_sentence.strip()}".strip()
        words = text.split()
    if len(words) > max_words:
        trimmed = " ".join(words[:max_words]).rstrip(",;:")
        if not trimmed.endswith((".", "!", "?")):
            trimmed += "."
        return trimmed
    return text


def build_tool_faqs(util):
    raw_faqs = util.get("faqs")
    if isinstance(raw_faqs, list) and len(raw_faqs) >= 3:
        cleaned = []
        for item in raw_faqs[:3]:
            if isinstance(item, dict) and item.get("q") and item.get("a"):
                cleaned.append({"q": str(item["q"]).strip(), "a": str(item["a"]).strip()})
        if len(cleaned) == 3:
            return cleaned

    title = str(util.get("title") or "this diagnostic").strip()
    query = str(util.get("target_query") or title).strip()
    archetype = util.get("archetype", "sovereignty_diagnostic")
    ctx = ARCHETYPE_FAQ_CONTEXT.get(archetype, ARCHETYPE_FAQ_CONTEXT["sovereignty_diagnostic"])

    direct_answer = str(util.get("direct_answer") or "").strip()
    if direct_answer and not direct_answer.endswith((".", "!", "?")):
        direct_answer += "."

    q1 = f"How does the {title} evaluate {query}?"
    a1 = _fit_word_range(
        [
            direct_answer,
            f"This interactive tool evaluates {ctx['focus']} using three weighted inputs calibrated to real operator baselines.",
            "Every slider adjustment recalculates your benchmark in real time."
        ],
        min_words=45,
        max_words=60,
        pad_sentence="You get an immediate, objective score and calibrated execution tier without guesswork."
    )

    q2 = f"What tier or score signals a bottleneck for {query}?"
    a2 = _fit_word_range(
        [
            "Tier 1 signals an immediate structural constraint limiting consistency, Tier 2 reflects a stabilizing baseline with moderate friction, and Tier 3 confirms high-leverage readiness.",
            f"For {query}, the decisive breakthrough comes from {ctx['lever']} rather than adding extra complexity prematurely."
        ],
        min_words=45,
        max_words=60,
        pad_sentence="Focus strictly on clearing your weakest baseline metric first."
    )

    q3 = f"What is the fastest next step after running this {query} audit?"
    a3 = _fit_word_range(
        [
            "Select the quick scenario preset closest to your current baseline, then copy your generated diagnostic brief to track progress over seven days.",
            f"Execute Step 1 immediately by {ctx['action']}, and re-run this benchmark weekly to verify measurable progress."
        ],
        min_words=45,
        max_words=60,
        pad_sentence="Consistent weekly calibration compounds results faster than sporadic overhauls."
    )

    return [
        {"q": q1, "a": a1},
        {"q": q2, "a": a2},
        {"q": q3, "a": a3}
    ]


def select_related_utilities(current_slug, current_archetype, all_utils):
    """Selects 3 sibling tools: 1 same-archetype + 2 complementary-archetype, rotated for even link equity."""
    others = [u for u in all_utils if u.get("slug") and u["slug"] != current_slug]
    if not others:
        return []

    current_idx = next((i for i, u in enumerate(all_utils) if u.get("slug") == current_slug), 0)
    rotated = [
        u for u in (all_utils[current_idx + 1:] + all_utils[:current_idx])
        if u.get("slug") and u["slug"] != current_slug
    ]

    same_archetype = [u for u in rotated if u.get("archetype") == current_archetype]
    complementary = [u for u in rotated if u.get("archetype") != current_archetype]

    selected = []
    used_slugs = set()

    if same_archetype:
        pick = same_archetype[0]
        selected.append(pick)
        used_slugs.add(pick["slug"])

    seen_comp_archetypes = set()
    for u in complementary:
        if len(selected) >= 3:
            break
        arch = u.get("archetype")
        if arch not in seen_comp_archetypes:
            selected.append(u)
            used_slugs.add(u["slug"])
            seen_comp_archetypes.add(arch)

    for u in complementary:
        if len(selected) >= 3:
            break
        if u["slug"] not in used_slugs:
            selected.append(u)
            used_slugs.add(u["slug"])

    for u in rotated:
        if len(selected) >= 3:
            break
        if u["slug"] not in used_slugs:
            selected.append(u)
            used_slugs.add(u["slug"])

    return selected[:3]


def render_utility_page(util, all_utils):
    slug = str(util.get("slug") or "utility").strip()
    raw_title = str(util.get("title") or slug).strip()
    raw_desc = str(util.get("meta_description") or f"Interactive diagnostic calculator and action protocol for {raw_title}.").strip()
    raw_target_q = str(util.get("target_query") or raw_title).strip()

    title = html.escape(raw_title)
    desc = html.escape(raw_desc)
    target_q = html.escape(raw_target_q)
    archetype = util.get("archetype") or "sovereignty_diagnostic"
    category = ARCHETYPE_LABELS.get(archetype, "Execution Systems")
    archetype_badge = html.escape(category)
    direct_answer = html.escape(str(util.get("direct_answer") or raw_desc).strip())
    formula_mode = util.get("formula_mode") or "readiness_score"
    bridge = OFFER_BRIDGES.get(util.get("bridge_offer") or "sovereignty", OFFER_BRIDGES["sovereignty"])
    canonical = utility_page_url(slug)

    kit_items = util.get("kit_items") or [
        "Baseline Audit Sheet: isolates your primary bottleneck in under 5 minutes.",
        "Execution Checklist: step-by-step daily actions tied to your current tier.",
        "7-Day Calibration Tracker: measures shipped output instead of busywork."
    ]
    kit_html = "\n".join([f"<li>{html.escape(str(item))}</li>" for item in kit_items[:4]])
    kit_json = json.dumps([str(item) for item in kit_items[:4]])

    protocols = util.get("protocols") or {
        "low": [
            "Audit your weakest metric first and remove the primary source of drag.",
            "Lock one non-negotiable daily execution window.",
            "Re-run this diagnostic in 7 days to verify movement."
        ],
        "mid": [
            "Standardize your daily baseline so results do not depend on mood.",
            "Eliminate secondary distractions during peak focus hours.",
            "Compound your strongest lever over the next 14 days."
        ],
        "high": [
            "Scale your active output—your current bottleneck is volume, not readiness.",
            "Codify your system into repeatable assets or higher-leverage plays.",
            "Protect your standards while expanding into higher-return opportunities."
        ]
    }
    protocols_json = json.dumps(protocols)

    faq_items = build_tool_faqs(util)
    faq_html = "\n".join([
        f"""        <div class="faq-item">
          <h3>{html.escape(item["q"])}</h3>
          <p>{html.escape(item["a"])}</p>
        </div>"""
        for item in faq_items
    ])

    triangulated_jsonld = build_triangulated_jsonld(
        title=raw_title,
        slug=slug,
        description=raw_desc,
        category=category,
        faq_items=faq_items
    )

    inputs_html = ""
    for idx, inp in enumerate(util.get("inputs") or []):
        if not isinstance(inp, dict):
            continue
        inp_id = html.escape(str(inp.get("id") or f"inp{idx + 1}"))
        inp_label = html.escape(str(inp.get("label") or f"Metric {idx + 1}"))
        inp_min = inp.get("min", 1)
        inp_max = inp.get("max", 100)
        inp_def = inp.get("default", 50)
        inp_unit = html.escape(str(inp.get("unit", "")))
        inp_weight = inp.get("weight", 1.0)
        inputs_html += f"""
        <div class="control-group">
          <div class="control-header">
            <label for="{inp_id}">{inp_label}</label>
            <span class="val-badge" id="val_{inp_id}" data-unit="{inp_unit}">{inp_def}</span>
          </div>
          <input type="range" id="{inp_id}" min="{inp_min}" max="{inp_max}" value="{inp_def}"
                 data-weight="{inp_weight}" data-unit="{inp_unit}" oninput="recalculate()">
        </div>
        """

    related_list = select_related_utilities(slug, archetype, all_utils)
    sibling_links = "\n".join([
        f"""<a class="mini-link" href="../{html.escape(str(s.get("slug") or ""))}/">
          <span class="mini-type">{html.escape(ARCHETYPE_LABELS.get(s.get("archetype", ""), "Asset Kit"))}</span>
          <strong>{html.escape(str(s.get("title") or s.get("slug") or ""))} →</strong>
        </a>"""
        for s in related_list
    ])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title} | FM Media Enterprises</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="{canonical}">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{desc}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{canonical}">
  <style>
    :root {{
      --bg: #0d1117;
      --surface: #161b22;
      --card-deep: #0b0f15;
      --border: #30363d;
      --text: #e6edf3;
      --muted: #8b949e;
      --accent: #2f81f7;
      --accent-hover: #58a6ff;
      --ok: #3fb950;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.6;
      padding: 2rem 1rem 3.5rem;
    }}
    .container {{ max-width: 780px; margin: 0 auto; }}
    .top-bar {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; font-size: 0.85rem; color: var(--muted); margin-bottom: 1rem; }}
    .top-bar a {{ color: var(--accent); text-decoration: none; }}
    .type-pill {{
      display: inline-block;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      color: var(--accent-hover);
      background: rgba(47, 129, 247, 0.14);
      border: 1px solid rgba(47, 129, 247, 0.35);
      padding: 0.2rem 0.65rem;
      border-radius: 999px;
      margin-bottom: 0.75rem;
    }}
    h1 {{ font-size: 1.9rem; line-height: 1.24; margin-bottom: 0.75rem; }}
    .answer-box {{
      background: var(--surface);
      border-left: 3px solid var(--accent);
      padding: 0.95rem 1.15rem;
      border-radius: 0 8px 8px 0;
      color: var(--text);
      font-size: 0.98rem;
      margin-bottom: 1.6rem;
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.75rem;
      margin-bottom: 1.5rem;
    }}
    .preset-row {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1.4rem; align-items: center; }}
    .preset-label {{ font-size: 0.82rem; color: var(--muted); margin-right: 0.25rem; }}
    .preset-btn {{
      background: var(--card-deep);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 0.35rem 0.75rem;
      border-radius: 6px;
      font-size: 0.82rem;
      cursor: pointer;
    }}
    .preset-btn:hover {{ border-color: var(--accent); color: var(--accent-hover); }}
    .control-group {{ margin-bottom: 1.35rem; }}
    .control-header {{ display: flex; justify-content: space-between; gap: 1rem; margin-bottom: 0.45rem; font-weight: 500; }}
    .val-badge {{
      background: rgba(47, 129, 247, 0.16);
      color: var(--accent-hover);
      padding: 0.1rem 0.65rem;
      border-radius: 6px;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    input[type="range"] {{ width: 100%; accent-color: var(--accent); cursor: pointer; }}
    .result-box {{
      background: var(--card-deep);
      border: 1px solid var(--accent);
      border-radius: 10px;
      padding: 1.4rem;
      margin-top: 1.25rem;
    }}
    .result-label {{ font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); }}
    .result-metric {{ font-size: 2.3rem; font-weight: 700; color: var(--accent-hover); margin: 0.25rem 0 0.45rem; }}
    .result-verdict {{ font-size: 0.98rem; color: var(--text); margin-bottom: 1rem; }}
    .action-row {{ display: flex; gap: 0.75rem; flex-wrap: wrap; align-items: center; }}
    .copy-btn {{
      background: #21262d;
      color: var(--text);
      border: 1px solid var(--border);
      padding: 0.5rem 0.95rem;
      border-radius: 7px;
      font-size: 0.88rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .copy-btn:hover {{ border-color: var(--accent); }}
    .copy-status {{ font-size: 0.85rem; color: var(--ok); min-height: 1.2em; }}
    .protocol-header {{ display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.85rem; }}
    .tier-badge {{
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 0.2rem 0.6rem;
      border-radius: 6px;
      background: rgba(63, 185, 80, 0.15);
      color: var(--ok);
    }}
    .steps-list, .kit-list {{ padding-left: 1.25rem; display: grid; gap: 0.6rem; color: var(--text); }}
    .faq-list {{ display: grid; gap: 1.15rem; }}
    .faq-item h3 {{ font-size: 1rem; color: var(--text); margin-bottom: 0.35rem; line-height: 1.35; }}
    .faq-item p {{ font-size: 0.93rem; color: var(--muted); line-height: 1.6; }}
    .bridge-box {{
      background: linear-gradient(135deg, #161b22 0%, #0e1d33 100%);
      border: 1px solid var(--accent);
      border-radius: 12px;
      padding: 1.75rem;
      margin-bottom: 1.75rem;
    }}
    .bridge-pill {{
      display: inline-block;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.06em;
      color: var(--accent-hover);
      background: rgba(47, 129, 247, 0.14);
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
      margin-bottom: 0.65rem;
    }}
    .bridge-box h2 {{ font-size: 1.32rem; margin-bottom: 0.5rem; line-height: 1.3; }}
    .bridge-box p {{ color: var(--muted); margin-bottom: 1.2rem; }}
    .cta-btn {{
      display: inline-block;
      background: var(--accent);
      color: #ffffff;
      font-weight: 600;
      padding: 0.78rem 1.4rem;
      border-radius: 8px;
      text-decoration: none;
    }}
    .cta-btn:hover {{ background: var(--accent-hover); }}
    .related-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 0.75rem; margin-top: 0.85rem; }}
    .mini-link {{
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
      background: var(--card-deep);
      border: 1px solid var(--border);
      padding: 0.85rem 0.95rem;
      border-radius: 8px;
      color: var(--accent);
      text-decoration: none;
      font-size: 0.9rem;
    }}
    .mini-link:hover {{ border-color: var(--accent); }}
    .mini-type {{ font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
  </style>
{triangulated_jsonld}
</head>
<body>
  <div class="container">
    <div class="top-bar">
      <a href="{hub_page_url()}">← All Standalone Asset Kits</a>
      <span>Query Intent: {target_q}</span>
    </div>

    <span class="type-pill">{archetype_badge}</span>
    <h1>{title}</h1>
    <div class="answer-box">{direct_answer}</div>

    <section class="panel">
      <div class="preset-row">
        <span class="preset-label">Quick Scenario:</span>
        <button type="button" class="preset-btn" onclick="applyPreset(0.28)">Bottlenecked Baseline</button>
        <button type="button" class="preset-btn" onclick="applyPreset(0.58)">Stabilizing Operator</button>
        <button type="button" class="preset-btn" onclick="applyPreset(0.88)">High-Leverage Scale</button>
      </div>

      {inputs_html}

      <div class="result-box">
        <div class="result-label" id="outLabel">Calculated Output</div>
        <div class="result-metric" id="outMetric">--</div>
        <div class="result-verdict" id="outVerdict">Adjust the sliders above to calibrate your output.</div>
        <div class="action-row">
          <button type="button" class="copy-btn" onclick="copySummary()">Copy Kit & Diagnostic Brief</button>
          <span class="copy-status" id="copyStatus"></span>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="protocol-header">
        <h2 style="font-size: 1.15rem;">Dynamic Action Protocol</h2>
        <span class="tier-badge" id="tierBadge">CALIBRATING</span>
      </div>
      <ol class="steps-list" id="protocolList"></ol>
    </section>

    <section class="panel" id="directAnswers">
      <h2 style="font-size: 1.15rem; margin-bottom: 1rem;">Direct Answers & Methodology</h2>
      <div class="faq-list">
{faq_html}
      </div>
    </section>

    <section class="panel">
      <h2 style="font-size: 1.15rem; margin-bottom: 0.75rem;">Plug-and-Play Asset Kit Components</h2>
      <ul class="kit-list">
        {kit_html}
      </ul>
    </section>

    <section class="bridge-box">
      <span class="bridge-pill">{html.escape(bridge["badge"])}</span>
      <h2>{html.escape(bridge["headline"])}</h2>
      <p>{html.escape(bridge["subtext"])}</p>
      <a class="cta-btn" href="{bridge["url"]}">{html.escape(bridge["cta"])}</a>
    </section>

    <footer class="panel">
      <h2 style="font-size: 1rem; color: var(--muted);">Related Diagnostics & Calculators</h2>
      <div class="related-grid">
        {sibling_links}
      </div>
    </footer>
  </div>

  <script>
    const MODE = "{formula_mode}";
    const TOOL_TITLE = {json.dumps(raw_title)};
    const PROTOCOLS = {protocols_json};
    const KIT_ITEMS = {kit_json};
    let latestSummary = "";

    function formatBadge(val, unit) {{
      if (unit === "$") return "$" + Number(val).toLocaleString();
      if (unit) return val + " " + unit;
      return String(val);
    }}

    function applyPreset(factor) {{
      const sliders = document.querySelectorAll('input[type="range"]');
      sliders.forEach((s, idx) => {{
        const min = parseFloat(s.min);
        const max = parseFloat(s.max);
        const effectiveFactor = (MODE === "wealth_ratio" && idx === 0) ? (1 - factor * 0.7) : factor;
        s.value = Math.round(min + (max - min) * effectiveFactor);
      }});
      recalculate();
    }}

    function renderProtocol(tierKey, badgeText) {{
      const badgeEl = document.getElementById("tierBadge");
      const listEl = document.getElementById("protocolList");
      badgeEl.textContent = badgeText;
      const steps = PROTOCOLS[tierKey] || PROTOCOLS["mid"];
      listEl.innerHTML = steps.map(step => "<li>" + step + "</li>").join("");
      return steps;
    }}

    function recalculate() {{
      const sliders = Array.from(document.querySelectorAll('input[type="range"]'));
      const vals = sliders.map(s => {{
        const val = parseFloat(s.value);
        const unit = s.dataset.unit || "";
        document.getElementById("val_" + s.id).textContent = formatBadge(val, unit);
        return val;
      }});

      const labelEl = document.getElementById("outLabel");
      const metricEl = document.getElementById("outMetric");
      const verdictEl = document.getElementById("outVerdict");
      let tier = "mid";
      let badgeText = "TIER 2 • STABILIZING";

      if (MODE === "revenue_projection") {{
        const price = vals[0] || 47;
        const weeklyBuyers = vals[1] || 10;
        const consistency = (vals[2] || 60) / 100;
        const monthly = Math.round(price * weeklyBuyers * 4.33 * consistency);
        labelEl.textContent = "Projected Monthly Digital Revenue";
        metricEl.textContent = "$" + monthly.toLocaleString() + " / mo";
        if (monthly < 1500) {{
          tier = "low";
          badgeText = "TIER 1 • VALIDATION PHASE";
          verdictEl.textContent = "Early traction zone. Focus on shipping a sharper offer and increasing weekly buyer traffic.";
        }} else if (monthly < 6000) {{
          tier = "mid";
          badgeText = "TIER 2 • MOMENTUM PHASE";
          verdictEl.textContent = "Solid unit economics. Raising price anchor or distribution cadence unlocks the next jump.";
        }} else {{
          tier = "high";
          badgeText = "TIER 3 • HIGH-LEVERAGE SCALE";
          verdictEl.textContent = "Strong revenue velocity. Your bottleneck is packaging higher-ticket tiers and automating distribution.";
        }}
      }} else if (MODE === "wealth_ratio") {{
        const burn = Math.max(500, vals[0] || 3000);
        const reserve = vals[1] || 12000;
        const surplusPct = vals[2] || 20;
        const runwayMonths = +(reserve / burn).toFixed(1);
        labelEl.textContent = "Liquid Runway & Surplus Margin";
        metricEl.textContent = runwayMonths + " mos (" + surplusPct + "% surplus)";
        if (runwayMonths < 3 || surplusPct < 10) {{
          tier = "low";
          badgeText = "TIER 1 • TIGHT BUFFER";
          verdictEl.textContent = "Vulnerable margin zone. Cut fixed burn first to build a protective cash floor.";
        }} else if (runwayMonths < 8 || surplusPct < 25) {{
          tier = "mid";
          badgeText = "TIER 2 • PROTECTED FLOOR";
          verdictEl.textContent = "Controlled baseline. Expand your surplus rate to accelerate compounding capital.";
        }} else {{
          tier = "high";
          badgeText = "TIER 3 • SOVEREIGN RUNWAY";
          verdictEl.textContent = "High financial insulation. Deploy surplus into asymmetric assets and owned systems.";
        }}
      }} else if (MODE === "time_saved") {{
        const lostHrs = vals[0] || 12;
        const switches = vals[1] || 10;
        const deepBlocks = vals[2] || 4;
        const reclaimable = Math.max(1, Math.round(lostHrs * 0.65 + switches * 0.25));
        labelEl.textContent = "Recoverable Weekly Execution Bandwidth";
        metricEl.textContent = reclaimable + " hrs / week";
        if (deepBlocks <= 2 || lostHrs >= 22) {{
          tier = "low";
          badgeText = "TIER 1 • HIGH FRICTION DRAG";
          verdictEl.textContent = "Heavy context switching is draining output. Cut low-value loops before adding new goals.";
        }} else if (deepBlocks <= 6) {{
          tier = "mid";
          badgeText = "TIER 2 • MODERATE DRAG";
          verdictEl.textContent = "Consistent baseline, but batching admin and automating workflows frees substantial hours.";
        }} else {{
          tier = "high";
          badgeText = "TIER 3 • HIGH-OUTPUT CADENCE";
          verdictEl.textContent = "Strong focus discipline. Reinvest reclaimed bandwidth into shipping high-leverage assets.";
        }}
      }} else {{
        let weightedSum = 0;
        let maxPossible = 0;
        sliders.forEach(s => {{
          const val = parseFloat(s.value);
          const max = parseFloat(s.max);
          const w = parseFloat(s.dataset.weight || "1");
          weightedSum += val * w;
          maxPossible += max * w;
        }});
        const score = maxPossible > 0 ? Math.round((weightedSum / maxPossible) * 100) : 0;
        labelEl.textContent = "Internal Authority & Execution Score";
        metricEl.textContent = score + " / 100";
        if (score < 45) {{
          tier = "low";
          badgeText = "TIER 1 • REACTIVE DRIFT";
          verdictEl.textContent = "High external drag detected. Strip distractions and lock one non-negotiable daily standard.";
        }} else if (score < 75) {{
          tier = "mid";
          badgeText = "TIER 2 • BUILDING AUTONOMY";
          verdictEl.textContent = "Solid foundation. Tighten impulse control under stress to lock in invariant execution.";
        }} else {{
          tier = "high";
          badgeText = "TIER 3 • SOVEREIGN EXECUTION";
          verdictEl.textContent = "High internal clarity. Stop over-researching and deploy directly into asymmetric execution.";
        }}
      }}

      const activeSteps = renderProtocol(tier, badgeText);
      latestSummary = [
        TOOL_TITLE + " [" + badgeText + "]",
        labelEl.textContent + ": " + metricEl.textContent,
        "Assessment: " + verdictEl.textContent,
        "Action Protocol: " + activeSteps.join(" | "),
        "Asset Kit: " + KIT_ITEMS.join(" | ")
      ].join("\\n");
    }}

    function copySummary() {{
      const statusEl = document.getElementById("copyStatus");
      if (!navigator.clipboard) {{
        statusEl.textContent = "Select and copy result manually.";
        return;
      }}
      navigator.clipboard.writeText(latestSummary).then(() => {{
        statusEl.textContent = "Copied kit & diagnostic brief to clipboard.";
        setTimeout(() => {{ statusEl.textContent = ""; }}, 2500);
      }}).catch(() => {{
        statusEl.textContent = "Clipboard permission blocked in browser.";
      }});
    }}

    recalculate();
  </script>
<script src="/FMMediaEnterprises-Hub/assets/js/trojan-embed.js" defer></script>
</body>
</html>"""


def render_hub_page(utilities):
    cards = ""
    for u in utilities:
        slug = str(u.get("slug") or "").strip()
        if not slug:
            continue
        title = html.escape(str(u.get("title") or slug).strip())
        desc = html.escape(str(u.get("meta_description") or f"Interactive diagnostic for {title}.").strip())
        arch = html.escape(ARCHETYPE_LABELS.get(u.get("archetype", ""), "Asset Kit"))
        cards += f"""
        <a class="card" href="{utility_page_url(slug)}">
          <span class="pill">{arch}</span>
          <h3>{title}</h3>
          <p>{desc}</p>
          <span class="tag">Open Asset Kit & Tool →</span>
        </a>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Standalone Operator Asset Kits & Diagnostics | FM Media Enterprises</title>
  <meta name="description" content="Plug-and-play asset kits, calculators, sovereignty diagnostics, and runway analyzers for self-improvement, mindset, finances, and solo builders.">
  <link rel="canonical" href="{hub_page_url()}">
  <style>
    :root {{ --bg: #0d1117; --surface: #161b22; --border: #30363d; --text: #e6edf3; --muted: #8b949e; --accent: #2f81f7; }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 2.5rem 1rem; }}
    .container {{ max-width: 940px; margin: 0 auto; }}
    h1 {{ font-size: 2.1rem; margin-bottom: 0.6rem; }}
    .lead {{ color: var(--muted); margin-bottom: 2.2rem; font-size: 1.05rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 1.2rem; }}
    .card {{ display: block; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 1.4rem; text-decoration: none; color: inherit; transition: border-color 0.15s; }}
    .card:hover {{ border-color: var(--accent); }}
    .pill {{ display: inline-block; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--accent); margin-bottom: 0.5rem; font-weight: 700; }}
    .card h3 {{ font-size: 1.12rem; margin-bottom: 0.5rem; color: #ffffff; line-height: 1.3; }}
    .card p {{ font-size: 0.9rem; color: var(--muted); margin-bottom: 1rem; }}
    .tag {{ font-size: 0.85rem; font-weight: 600; color: var(--accent); }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Standalone Operator Asset Kits</h1>
    <p class="lead">Self-contained calculators, financial runway analyzers, and sovereignty kits engineered to solve real bottlenecks and route action into core systems.</p>
    <div class="grid">
      {cards}
    </div>
  </div>
</body>
</html>"""


def write_sitemap_and_robots(utilities):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        f"{BASE_URL}/",
        hub_page_url()
    ] + [utility_page_url(u["slug"]) for u in utilities if u.get("slug")]

    url_entries = "\n".join([
        f"""  <url>
    <loc>{u}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>weekly</changefreq>
  </url>"""
        for u in urls
    ])

    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{url_entries}
</urlset>"""

    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    robots_txt = f"""User-agent: *
Allow: /

Sitemap: {BASE_URL}/sitemap.xml
"""
    with open("robots.txt", "w", encoding="utf-8") as f:
        f.write(robots_txt)


def main():
    if not os.path.exists("validated_demand.json"):
        raise FileNotFoundError("validated_demand.json not found. Run demand_harvester.py first.")

    with open("validated_demand.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    fresh_utilities = data.get("utilities", [])
    if not fresh_utilities:
        print("No utilities found in validated_demand.json.")
        return

    gsc_page_metrics = data.get("gsc_page_metrics", {})
    os.makedirs(TOOLS_DIR, exist_ok=True)
    existing_utilities = load_persistent_registry()
    existing_slugs = {str(u.get("slug", "")).strip() for u in existing_utilities if u.get("slug")}

    utilities = merge_and_prune_utilities(existing_utilities, fresh_utilities, gsc_page_metrics)
    save_persistent_registry(utilities)

    active_slugs = {u["slug"] for u in utilities}
    cleanup_stale_folders(active_slugs)

    with open(os.path.join(TOOLS_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(render_hub_page(utilities))

    tools_manifest = []
    print("\nGenerated standalone asset kit URLs:")
    print(f"  Hub: {hub_page_url()}")
    for util in utilities:
        slug = str(util.get("slug") or "").strip()
        if not slug:
            continue
        if slug not in existing_slugs and not is_valid_new_slug(slug, existing_slugs):
            print(f"[Compiler][Skip] Rejected low-intent or overlapping new slug '{slug}'")
            continue
        existing_slugs.add(slug)
        util_dir = os.path.join(TOOLS_DIR, slug)
        os.makedirs(util_dir, exist_ok=True)
        out_path = os.path.join(util_dir, "index.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(render_utility_page(util, utilities))
        tools_manifest.append({
            "title": str(util.get("title") or slug).strip(),
            "slug": slug,
            "description": str(util.get("meta_description") or util.get("direct_answer") or "").strip()
        })
        print(f"  - [{util.get('archetype', 'kit')}] {utility_page_url(slug)}")

    write_sitemap_and_robots(utilities)
    compile_llms_txt(tools_manifest)
    print(f"\nCompiled {len(tools_manifest)} distinct asset kits, hub index, sitemap.xml, robots.txt, and llms.txt.")


if __name__ == "__main__":
    main()

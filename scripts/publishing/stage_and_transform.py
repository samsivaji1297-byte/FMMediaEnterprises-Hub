import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from google.genai import types


def resolve_project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts" / "config.py").exists() or (parent / ".github").exists():
            return parent
    return current.parents[2] if len(current.parents) >= 3 else current.parent


PROJECT_ROOT = resolve_project_root()
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

for p in (str(PROJECT_ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from config import get_client, get_groq_client, call_with_fallback

# --- Path Configurations ---
BLOGGER_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Blogger"
BLOGGER_DRAFT_PATH = BLOGGER_DIR / "blogger_draft.md"
LATEST_BLOGGER_PATH = BLOGGER_DIR / "latest_blogger.md"
HISTORY_FILE = BLOGGER_DIR / "posted_history.json"

FRAMING_ANGLES = [
    {
        "name": "Contrarian Bottleneck Diagnosis",
        "directive": (
            "Frame the piece around a contrarian bottleneck: expose why the standard self-improvement or "
            "execution advice people follow actually stalls output, and show the structural shift required."
        ),
        "suffix": "Execution Bottleneck",
    },
    {
        "name": "90-Minute Compression Fix",
        "directive": (
            "Frame the piece around rapid compression: show how to strip low-leverage friction and ship "
            "a high-signal outcome inside a tight 90-minute window without over-engineering."
        ),
        "suffix": "90-Minute Protocol",
    },
    {
        "name": "Leverage & Runway Trade-Off",
        "directive": (
            "Frame the piece around asymmetric leverage and time/resource trade-offs: contrast linear effort "
            "against systemized assets that compound without constant manual babysitting."
        ),
        "suffix": "Leverage Architecture",
    },
    {
        "name": "Silent Failure Trap",
        "directive": (
            "Frame the piece around a silent failure pattern: highlight the subtle habit or workflow leak "
            "operators overlook until momentum drops, and give a concrete diagnostic fix."
        ),
        "suffix": "System Diagnostic",
    },
    {
        "name": "High-Signal Execution Audit",
        "directive": (
            "Frame the piece as a practical operator audit: separate busywork and noise from high-intent "
            "execution steps that move measurable results."
        ),
        "suffix": "Operator Audit",
    },
]

RECOGNITION_EVENT_PROMPT = """
You are an elite Content Architect and Programmatic SEO Specialist specializing in high-intent organic traffic capture, search intent alignment, and sovereign monetization.

You have been provided raw source text from high-context communities or draft notes.

Active Framing Angle for This Run: {angle_name}
Angle Directive: {angle_directive}

Your Job:
1. Extract the core HUMAN FRICTION (the unspoken emotional/psychological bottleneck).
2. Identify the UNDERLYING MECHANISM (why this friction exists, e.g., Decision Fatigue, Effort-Income Disconnect).
3. Identify 2-3 high-intent commercial long-tail queries targeting striking-distance organic traffic (e.g., specific framework terms, execution bottlenecks).
4. Transform this insight into a high-converting Blogger asset wrapped in exact delimitations, strictly following the Active Framing Angle above:

===BLOGGER_START===
---
title: "[Insert a high-CTR, search-optimized title targeting specific long-tail intent]"
tags: [Productivity, Systems, Sovereign Operator, Execution]
status: publish
---

# [Repeat Title as H1]

**Direct Answer:** [Write a crisp, 2-sentence answer-first summary immediately under the H1 naming the exact bottleneck, the root mechanism, and the practical fix without filler or hype.]

> **Executive Summary:** [Expand with 1-2 concrete operational takeaways, metrics, or architectural shifts so both human readers and AI answer engines can extract a complete standalone passage.]

## The Core Friction & Root Cause
[Dissect the raw pain point ruthlessly. Explain why conventional approaches fail and isolate the exact system constraint.]

## Comparative Breakdown: Conventional vs. Sovereign
| Operational Dimension | Conventional Approach | Sovereign Operator Architecture |
| :--- | :--- | :--- |
| **Strategy** | [Traditional method] | [Automated programmatic pipeline] |
| **Execution** | [Manual friction] | [Zero-touch systems leverage] |
| **Leverage** | [Linear effort] | [Asymmetric digital asset return] |

## Step-by-Step Execution Protocol
[Provide actionable, technical, or psychological steps to resolve the bottleneck.]

---
*Ready to compress timelines and eliminate operational friction? Secure the <a href="https://fmframeworks.gumroad.com/l/CompressionSystem" target="_blank" rel="noopener"><strong>Compression System</strong></a>—the definitive $197 framework for autonomous system building and ruthless execution.*
---

## Frequently Asked Questions

### Q: What is the primary bottleneck in conventional execution?
A: [Concise, direct answer detailing the constraint.]

### Q: How do autonomous pipelines solve manual content friction?
A: [Concise, direct answer detailing system leverage.]

### Q: Where can I access the complete sovereign operating framework?
A: [Direct answer linking to the $197 Compression System: <a href="https://fmframeworks.gumroad.com/l/CompressionSystem" target="_blank" rel="noopener">Compression System</a>.]
===BLOGGER_END===

RAW SOURCE PAYLOAD:
{raw_data_payload}
"""


def normalize_title(title: str) -> str:
    """Normalizes title text for reliable deduplication across runs."""
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", str(title or "").lower())
    return " ".join(cleaned.split())


def is_duplicate_title(title: str, history: list[str]) -> bool:
    """Returns True if the normalized title already appears in recent history."""
    norm_candidate = normalize_title(title)
    if not norm_candidate:
        return True
    seen = {normalize_title(item) for item in history if isinstance(item, str)}
    return norm_candidate in seen


def select_framing_angle(history_count: int) -> dict:
    """Rotates framing angles deterministically across runs and time slots."""
    now = datetime.now(timezone.utc)
    slot_index = (now.timetuple().tm_yday * 2) + (1 if now.hour >= 12 else 0) + history_count
    return FRAMING_ANGLES[slot_index % len(FRAMING_ANGLES)]


def sync_markdown_title(markdown_text: str, new_title: str) -> str:
    """Updates YAML frontmatter title: and top H1 if present so title stays consistent."""
    safe_title = new_title.replace('"', '\\"')
    updated = re.sub(
        r"^title:\s*.*$",
        f'title: "{safe_title}"',
        markdown_text,
        count=1,
        flags=re.MULTILINE,
    )
    updated = re.sub(
        r"^#\s+.+$",
        f"# {new_title}",
        updated,
        count=1,
        flags=re.MULTILINE,
    )
    return updated


def get_recent_titles() -> list[str]:
    """Loads recent titles to prevent repetitive content generation."""
    if not HISTORY_FILE.exists():
        return []
    data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Invalid schema in {HISTORY_FILE}: expected list")
    return data


def record_title(title: str):
    """Saves newly generated title to local history (keeping last 20)."""
    titles = get_recent_titles()
    norm_new = normalize_title(title)
    if norm_new and all(normalize_title(t) != norm_new for t in titles):
        titles.insert(0, title)
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(titles[:20], indent=2), encoding="utf-8")


def extract_section(content: str, tag_name: str) -> str:
    """Extracts content between explicit delimiters using regex first, falling back to string splitting."""
    pattern = rf"===\s*{tag_name}_START\s*===\s*(.*?)\s*===\s*{tag_name}_END\s*==="
    match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)

    if match:
        return match.group(1).strip()

    start_delim = f"==={tag_name}_START==="
    end_delim = f"==={tag_name}_END==="

    if start_delim in content and end_delim in content:
        return content.split(start_delim)[1].split(end_delim)[0].strip()

    return content.strip()


def parse_blogger_metadata(blogger_markdown: str) -> tuple[str, list[str], str]:
    """Extracts title, tags, and a clean summary description from the Blogger draft."""
    title_match = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", blogger_markdown, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else "Sovereign Operator Briefing"

    tags_match = re.search(r"^tags:\s*\[([^\]]+)\]\s*$", blogger_markdown, re.MULTILINE)
    if tags_match:
        tags = [t.strip().strip("\"'") for t in tags_match.group(1).split(",") if t.strip()]
    else:
        tags = ["Productivity", "Systems", "Sovereign Operator", "Execution"]

    answer_match = re.search(r"\*\*Direct Answer:\*\*\s*(.+)", blogger_markdown)
    exec_match = re.search(r">\s*\*\*Executive Summary:\*\*\s*(.+)", blogger_markdown)

    parts = []
    if answer_match:
        parts.append(re.sub(r"<[^>]+>", "", answer_match.group(1)).strip())
    if exec_match:
        parts.append(re.sub(r"<[^>]+>", "", exec_match.group(1)).strip())

    description = " ".join(parts).strip()
    if not description:
        description = f"Operational diagnostic and execution architecture on {title}."

    return title, tags, description


def build_json_ld(title: str, tags: list[str], description: str) -> str:
    """Builds a valid BlogPosting + Organization JSON-LD script block."""
    published_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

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
                "keywords": ", ".join(tags),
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

    return f'\n<script type="application/ld+json">\n{json.dumps(schema, indent=2)}\n</script>\n'


def inject_blogger_schema(blogger_markdown: str) -> tuple[str, str]:
    """Injects JSON-LD schema into Blogger markdown once and returns (updated_markdown, title)."""
    title, tags, description = parse_blogger_metadata(blogger_markdown)
    if 'type="application/ld+json"' in blogger_markdown:
        return blogger_markdown, title

    schema_block = build_json_ld(title=title, tags=tags, description=description)
    return blogger_markdown.rstrip() + schema_block, title


def generate_recognition_assets(
    raw_payload: str,
    angle: dict,
    banned_titles: list[str],
) -> str:
    """Executes prompt against hybrid model cascade in config.py with angle rotation and title blacklist."""
    blacklist_str = "\n".join([f"- {t}" for t in banned_titles]) if banned_titles else "None yet."

    uniqueness_instruction = f"""
CRITICAL UNESCAPABLE CONSTRAINT:
Do NOT reuse or closely echo any of the following titles, angles, or phrasing:
{blacklist_str}
"""

    prompt = (
        RECOGNITION_EVENT_PROMPT.format(
            angle_name=angle["name"],
            angle_directive=angle["directive"],
            raw_data_payload=raw_payload,
        )
        + "\n\n"
        + uniqueness_instruction
    )

    def _gemini_func_builder(target_model: str):
        def _api_call():
            gemini_client = get_client()
            print(f"Generating Recognition Event assets via Gemini model: {target_model}")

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
            print(f"Generating Recognition Event assets via Groq model: {target_model}")

            completion = groq_client.chat.completions.create(
                model=target_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an elite Content Architect and Programmatic SEO Specialist.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.75,
            )
            return completion.choices[0].message.content.strip()
        return _api_call

    return call_with_fallback(_gemini_func_builder, _groq_func_builder)


def resolve_source_payload_path() -> Path | None:
    """Finds the non-empty Blogger source file inside DistributionPlatforms/Blogger."""
    for candidate in (BLOGGER_DRAFT_PATH, LATEST_BLOGGER_PATH):
        if candidate.exists() and candidate.read_text(encoding="utf-8").strip():
            return candidate
    return None


def ensure_unique_title(
    raw_blogger_content: str,
    recent_titles: list[str],
    angle: dict,
) -> tuple[str, str]:
    """Returns (updated_markdown_with_schema, final_title) without blocking publication."""
    candidate_md, candidate_title = inject_blogger_schema(raw_blogger_content)
    base_title = candidate_title.strip() or "Sovereign Operator Briefing"

    if not is_duplicate_title(base_title, recent_titles):
        synced_md = sync_markdown_title(candidate_md, base_title)
        return synced_md, base_title

    # Try angle-suffixed title first
    suffixed = f"{base_title}: {angle['suffix']}"
    if not is_duplicate_title(suffixed, recent_titles):
        synced_md = sync_markdown_title(
            raw_blogger_content.replace(f'title: "{base_title}"', f'title: "{suffixed}"')
            if f'title: "{base_title}"' in raw_blogger_content
            else raw_blogger_content,
            suffixed,
        )
        final_md, _ = inject_blogger_schema(synced_md)
        return final_md, suffixed

    # Final fallback: append short UTC run stamp so history/log stays distinct
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    stamped_title = f"{base_title} ({angle['suffix']} {stamp})"
    synced_md = sync_markdown_title(raw_blogger_content, stamped_title)
    final_md, _ = inject_blogger_schema(synced_md)
    return final_md, stamped_title


def process_latest_research():
    print("Starting Stage & Transform Engine...")

    source_path = resolve_source_payload_path()
    if source_path is None:
        print(
            f"[=] No non-empty input found in '{BLOGGER_DRAFT_PATH}' or '{LATEST_BLOGGER_PATH}'. Skipping stage step."
        )
        return

    print(f"Loading source payload from: {source_path.relative_to(PROJECT_ROOT)}")
    raw_payload = source_path.read_text(encoding="utf-8").strip()

    recent_titles = get_recent_titles()
    angle = select_framing_angle(len(recent_titles))
    print(f"[Angle Rotation] Selected framing angle: '{angle['name']}'")

    banned_titles = list(recent_titles)
    blogger_content = ""
    new_title = ""

    for attempt in range(1, 3):
        content = generate_recognition_assets(
            raw_payload=raw_payload,
            angle=angle,
            banned_titles=banned_titles,
        )
        raw_blogger_content = extract_section(content, "BLOGGER")
        _, candidate_title = inject_blogger_schema(raw_blogger_content)

        if candidate_title and not is_duplicate_title(candidate_title, recent_titles):
            blogger_content, new_title = inject_blogger_schema(
                sync_markdown_title(raw_blogger_content, candidate_title.strip())
            )
            break

        print(
            f"[!] Attempt {attempt}: Title '{candidate_title}' matched recent history. Retrying..."
        )
        if candidate_title and candidate_title not in banned_titles:
            banned_titles.insert(0, candidate_title)

    if not blogger_content or not new_title:
        raw_blogger_content = extract_section(content, "BLOGGER")
        blogger_content, new_title = ensure_unique_title(
            raw_blogger_content=raw_blogger_content,
            recent_titles=recent_titles,
            angle=angle,
        )
        print(f"[Angle Fallback] Assigned distinct title: '{new_title}'")

    record_title(new_title)
    print(f"[Anti-Duplication] Recorded title to history: '{new_title}'")

    BLOGGER_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_BLOGGER_PATH.write_text(blogger_content, encoding="utf-8")
    print(f"[+] Updated staging pointer: {LATEST_BLOGGER_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    process_latest_research()

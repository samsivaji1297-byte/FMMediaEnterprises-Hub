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

RECOGNITION_EVENT_PROMPT = """
You are an elite Content Architect and Programmatic SEO Specialist specializing in high-intent organic traffic capture, search intent alignment, and sovereign monetization.

You have been provided raw source text from high-context communities or draft notes.

Your Job:
1. Extract the core HUMAN FRICTION (the unspoken emotional/psychological bottleneck).
2. Identify the UNDERLYING MECHANISM (why this friction exists, e.g., Decision Fatigue, Effort-Income Disconnect).
3. Identify 2-3 high-intent commercial long-tail queries targeting striking-distance organic traffic (e.g., specific framework terms, execution bottlenecks).
4. Transform this insight into a high-converting Blogger asset wrapped in exact delimitations:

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
    if title not in titles:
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


def generate_recognition_assets(raw_payload: str) -> str:
    """Executes prompt against hybrid model cascade in config.py with anti-duplication blacklist."""
    recent_titles = get_recent_titles()
    blacklist_str = "\n".join([f"- {t}" for t in recent_titles]) if recent_titles else "None yet."

    uniqueness_instruction = f"""
CRITICAL UNESCAPABLE CONSTRAINT:
You have previously generated the following titles. Do NOT repeat these topics, angles, or phrasing under any circumstances. Pick a completely fresh, distinct psychological angle from the raw payload:
{blacklist_str}
"""

    prompt = RECOGNITION_EVENT_PROMPT.format(raw_data_payload=raw_payload) + "\n\n" + uniqueness_instruction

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
                        "content": "You are an elite Content Architect and Programmatic SEO Specialist."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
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

    content = generate_recognition_assets(raw_payload)

    raw_blogger_content = extract_section(content, "BLOGGER")
    blogger_content, new_title = inject_blogger_schema(raw_blogger_content)

    if new_title:
        record_title(new_title)
        print(f"[Anti-Duplication] Recorded new title to history: '{new_title}'")

    BLOGGER_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_BLOGGER_PATH.write_text(blogger_content, encoding="utf-8")
    print(f"[+] Updated staging pointer: {LATEST_BLOGGER_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    process_latest_research()

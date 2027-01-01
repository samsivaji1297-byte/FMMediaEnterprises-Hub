import argparse
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

try:
    from zoneinfo import ZoneInfo
    SYDNEY_TZ = ZoneInfo("Australia/Sydney")
except Exception:
    SYDNEY_TZ = timezone(timedelta(hours=11))

try:
    from google.genai import types as genai_types
except Exception:
    genai_types = None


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

from config import get_client, get_groq_client, call_with_fallback, DEFAULT_HYBRID_CASCADE

CAROUSEL_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Instagram" / "Carousels"
ASSETS_DIR = CAROUSEL_DIR / "assets" / "scenes"
INVENTORY_PATH = CAROUSEL_DIR / "carousel_inventory.json"
TEMPLATE_PATH = CAROUSEL_DIR / "template.html"
METADATA_PATH = CAROUSEL_DIR / "carousel_metadata.json"
HISTORY_PATH = CAROUSEL_DIR / "carousel_history.json"
METRICS_PATH = CAROUSEL_DIR / "carousel_metrics.json"

CANVAS_W = 1080
CANVAS_H = 1350
LOOP_SECONDS = 4
LOOP_FPS = 30

IMAGE_GEN_MODELS = [
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image-preview",
    "gemini-3-pro-image-preview",
]

SCENE_PROMPTS = {
    "crowd_cube": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a faceless illuminated silhouette operator in a sharp tailored dark suit "
        "stands elevated before a dark crowd holding faint glowing smartphones, holding a bright "
        "glowing white geometric cube hovering in front of his chest with subtle light arcs from his hands. "
        "High-contrast silver, grey, and pure black cinematic lighting. Zero text, zero letters, zero logos, no face."
    ),
    "screen_wall": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a lone faceless silhouette operator in a dark suit stands from behind "
        "in a minimalist dark gallery facing curved glowing monochrome glass screens and terminal panels. "
        "Cinematic floor reflections, moody grayscale contrast. Zero text, zero readable characters, zero logos, no face."
    ),
    "timer_ring": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a lone faceless silhouette operator in a dark suit stands centered inside "
        "a giant illuminated circular chronometer ring with fine radial tick marks glowing softly in white-grey light. "
        "Minimalist cinematic lighting, deep shadows. Zero text, zero numbers, zero logos, no face."
    ),
    "monolith_vault": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a faceless silhouette operator in a tailored dark coat stands before a tall "
        "glowing vertical doorway monolith emitting crisp silver-white vertical light beams across wet dark concrete. "
        "High-contrast editorial minimalism. Zero text, zero letters, zero logos, no face."
    ),
    "desk_terminal": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a faceless silhouette operator seated in side-three-quarter shadow at a sleek dark desk "
        "with a subtle glowing minimalist light slab and crisp silver rim light. "
        "Minimalist monochrome editorial tone. Zero text, zero letters, zero logos, no face."
    ),
    "infinite_doors": (
        "Premium monochrome black-and-white editorial illustration, 4:5 vertical frame. "
        "Deep pitch-black negative space filling the entire top 42 percent of the frame. "
        "In the lower half, a faceless silhouette operator stands at the threshold of repeating geometric "
        "lit architectural archways receding into fog with glowing silver edges. "
        "Minimalist monochrome cinema contrast. Zero text, zero letters, zero logos, no face."
    ),
}

HASHTAG_POOL = [
    ["#DigitalProducts", "#FacelessBusiness", "#AIWorkflow", "#OnePersonBusiness"],
    ["#DigitalAssets", "#ProductCreation", "#CreatorSystems", "#BuildInPublic"],
    ["#SoloOperator", "#AISystems", "#DigitalShelf", "#FacelessMarketing"],
]

# Allows real accessible tools/platforms (Claude, ChatGPT, Gumroad).
# Strictly blocks internal model/script codenames, prices, income claims, raw URLs, and comment-token bait.
BANNED_PATTERNS = [
    (re.compile(r"\bdiagnostic\b", re.IGNORECASE), "Contains banned word 'Diagnostic'"),
    (re.compile(r"\bcomment\s+[\"']?[a-z0-9_-]{2,}[\"']?(?:\s+(?:below|to get|for))?", re.IGNORECASE), "Contains banned comment-token CTA"),
    (re.compile(r"\b(?:dm|message)\s+me\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Contains banned DM-token funnel"),
    (re.compile(r"\b(?:drop|type)\s+[\"'][a-z0-9_-]+[\"']", re.IGNORECASE), "Contains banned keyword-drop token"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "Contains raw URL"),
    (re.compile(r"\b(?:tier\s*[ab]|packet\.md|muse|generate_carousel|publish_carousel|groq|gemini|llama|gpt-oss)\b", re.IGNORECASE), "Contains internal-only name"),
    (re.compile(r"\b(?:synergy|game-changer|systemic leverage|operational blind spots|autonomous pipeline)\b", re.IGNORECASE), "Contains banned AI buzzword"),
    (re.compile(r"(?:make|earn|made|revenue|income|profit)\s*(?:of\s*)?\$\s*\d+|\b(?:six|seven|6|7)[-\s]figures?\b|\b\d+k\s*/\s*mo(?:nth)?\b|\bguaranteed\s+income\b", re.IGNORECASE), "Contains banned income claim"),
    (re.compile(r"(?:only|just|for|price|cost|buy|join)\s+\$\s*\d+|\$\s*\d+(?:\.\d{2})?\s*(?:/mo|per\s+month|usd|aud)\b|[£€]\s*\d+", re.IGNORECASE), "Contains banned price reference"),
]


def now_aedt() -> datetime:
    return datetime.now(SYDNEY_TZ)


def load_json_safe(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_inventory() -> dict:
    inv = load_json_safe(INVENTORY_PATH, {})
    if not isinstance(inv, dict) or not inv.get("cover_doors"):
        raise FileNotFoundError(f"Valid carousel inventory not found at {INVENTORY_PATH}")
    return inv


def load_history() -> list[dict]:
    raw = load_json_safe(HISTORY_PATH, [])
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)]


def save_history(entry: dict, history: list[dict]) -> None:
    updated = (history + [entry])[-60:]
    HISTORY_PATH.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-z0-9\s]", "", cleaned.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def count_words(text: str) -> int:
    plain = re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE)
    plain = re.sub(r"<[^>]+>", " ", plain)
    return len(re.findall(r"[A-Za-z0-9']+", plain))


def sanitize_html_lines(text: str) -> str:
    normalized = re.sub(r"<br\s*/?>", "[[BR]]", text or "", flags=re.IGNORECASE)
    escaped = html.escape(normalized, quote=False)
    return escaped.replace("[[BR]]", "<br>")


def pick_next_door(inventory: dict, history: list[dict], force_door: str | None = None) -> dict:
    doors = inventory["cover_doors"]
    if force_door:
        for d in doors:
            if d["id"] == force_door:
                return d
        raise ValueError(f"Unknown door id '{force_door}'. Available: {[d['id'] for d in doors]}")

    metrics = load_json_safe(METRICS_PATH, {})
    door_stats = metrics.get("doors", {}) if isinstance(metrics, dict) else {}
    recent_ids = [h.get("door_id") for h in history[-4:] if h.get("door_id")]

    candidates = [d for d in doors if d["id"] not in recent_ids]
    if not candidates:
        candidates = list(doors)

    weights = []
    for d in candidates:
        stat = door_stats.get(d["id"], {}) if isinstance(door_stats, dict) else {}
        score = float(stat.get("saves_plus_profile_per_1k", 1.0)) if isinstance(stat, dict) else 1.0
        weights.append(max(0.4, min(3.0, score if score > 0 else 1.0)))

    return random.choices(candidates, weights=weights, k=1)[0]


def extract_json_object(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def build_prompt(
    door: dict,
    inventory: dict,
    slide_count: int,
    retry_feedback: list[str] | None = None,
) -> str:
    artefact = inventory["artefact_banks"][door["artefact_key"]]
    products = inventory["products"]
    product_lines = "\n".join(
        f"- {p['name']} ({p.get('platform', 'Gumroad')}, {'FLAGSHIP' if p.get('flagship') else 'shelf'})"
        for p in products
    )
    artefact_lines = "\n".join(
        f"- {c['title']}: {c['body']}" for c in artefact["cards"]
    )
    feedback_block = ""
    if retry_feedback:
        feedback_block = "\nFIX THESE PREVIOUS VALIDATION ERRORS:\n- " + "\n- ".join(retry_feedback) + "\n"

    slide5_schema_line = (
        '- "slide5": {"setupLine": "ALREADY BUILT.", "redHeadline": "ALREADY LIVE.", "bottomNote": "Real products. Real shelf. No fake proof."},\n'
        if slide_count == 6
        else ""
    )

    return f"""
You are a sharp editorial strategist crafting a {slide_count}-slide faceless Instagram carousel for {inventory['brand_handle']}.

LOCKED FRONT DOOR (SLIDE 1):
- Setup Line: "{door['setup_line']}"
- Red Desire Asset: "{normalize_text(door['desire_asset']).upper()}"
- Countable Pill: "{door['pill_text']}"
- Search Query Hook: "{door['search_query']}"
- Core Angle: {door['angle']}
- Slide 2 Visual Mode: "{door['slide2_mode']}"

VERIFIED VERBATIM ARTEFACT BANK (DO NOT INVENT FAKE PROMPTS — USE OR LIGHTLY TIGHTEN THESE):
{artefact_lines}
Remainder line: {artefact['remainder_line']}

REAL LIVE PRODUCT SHELF (DO NOT INVENT ANY PRODUCT NAMES — ONLY USE THESE REAL ITEMS):
{product_lines}

STRICT COMPLIANCE RULES (ZERO EXCEPTIONS):
1. NEVER use the word "Diagnostic" anywhere.
2. NEVER include prices ($29, $97, etc.) or income claims ($10k/mo, 6-figures, guaranteed income).
3. NEVER use comment-token CTAs (no "comment X", no "DM me X", no "drop a keyword").
4. NEVER put raw URLs (no https://, no www.).
5. NEVER mention internal system/model names ("Muse", "Tier A", "Tier B", "Groq", "Gemini", "generate_carousel", "publish_carousel").
6. Tools like "Claude", "ChatGPT", and "Gumroad" ARE allowed where relevant.
7. Slide 2 MUST show a visual mechanism/map/contrast/artefact—NEVER abstract philosophy or a text-only quote.
8. Short, scannable lines only. Every page does ONE job.

REQUIRED SLIDE SCHEMA ({slide_count} SLIDES):
Return JSON with:
- "slide2": {{
    "mode": "{door['slide2_mode']}",
    "setupLine": "short uppercase setup e.g. THE SYSTEM:",
    "redHeadline": "short uppercase red serif payoff e.g. ONE PRODUCT.",
    "nodes": [4 objects with {{"step": "01", "title": "SHORT CAPS TITLE", "sub": "4-6 word subline", "highlight": true/false}} — only last node highlight=true],
    "contrastLeft": {{"title": "...", "items": ["...", "..."]}},
    "contrastRight": {{"title": "...", "items": ["...", "..."]}},
    "bottomTakeaway": "One crisp possession line in red."
  }}
- "slide3": {{
    "setupLine": "{artefact['setup_line']}",
    "redHeadline": "{artefact['red_headline']}",
    "cards": [3 objects using the VERIFIED VERBATIM ARTEFACT BANK above with {{"title": "...", "body": "..."}}],
    "bottomNote": "{artefact['remainder_line']}"
  }}
- "slide4": {{
    "setupLine": "e.g. THEN BUILD IT IN",
    "redHeadline": "e.g. 90 MINUTES",
    "steps": [4 objects with {{"badge": "0-15" or "01", "title": "1-2 word title", "sub": "concise 5-8 word action line"}}],
    "bottomTakeaway": "One crisp mechanism/possession line in red."
  }}
{slide5_schema_line}- "slideClose": {{
    "setupLine": "e.g. START WITH ONE.",
    "redHeadline": "e.g. MAKE IT PAY.",
    "bodyText": "2 short plain sentences telling them the exact next step.",
    "ctaPill": "{inventory['cta_label']}",
    "subNote": "Save this. Send it to someone sitting on an idea."
  }}
- "caption": String following this exact 5-part flow (natural sentence case, NO hashtags inside body):
  1) Line 1: "{door['search_query']}"
  2) One-line possession doctrine (e.g. "People don't pay for information. They pay to have what they didn't have.")
  3) Mechanism in one breath (4 short sentences max).
  4) "Full system in bio."
  5) One open-ended question (no comment-token bait!).
- "firstComment": Short, genuine follow-up echoing "Full system in bio." + one thoughtful open question (zero comment-token bait).
{feedback_block}
Return ONLY one valid JSON object.
""".strip()


def auto_repair_payload(data: dict, door: dict, inventory: dict, slide_count: int) -> dict:
    close = data.setdefault("slideClose", {})
    close["ctaPill"] = inventory.get("cta_label", "FULL SYSTEM IN BIO")

    artefact = inventory["artefact_banks"][door["artefact_key"]]
    s3 = data.setdefault("slide3", {})
    if not s3.get("cards") or len(s3["cards"]) < 3:
        s3["setupLine"] = artefact["setup_line"]
        s3["redHeadline"] = artefact["red_headline"]
        s3["cards"] = artefact["cards"][:3]
        s3["bottomNote"] = artefact["remainder_line"]

    if slide_count == 6:
        s5 = data.setdefault("slide5", {})
        s5.setdefault("setupLine", "ALREADY BUILT.")
        s5.setdefault("redHeadline", "ALREADY LIVE.")
        s5.setdefault("bottomNote", "Real products. Real shelf. No fake proof.")
        s5["products"] = inventory["products"]

    caption = str(data.get("caption") or "").strip()
    if caption and "full system in bio" not in caption.lower():
        caption = f"{caption}\n\nFull system in bio."
    if caption and "?" not in caption:
        caption = f"{caption}\n\nWhat product have you been sitting on?"
    data["caption"] = caption

    first_comment = str(data.get("firstComment") or "").strip()
    if not first_comment:
        first_comment = "Full system in bio. Which part slows you down more right now: picking the gap or shipping?"
    elif "?" not in first_comment:
        first_comment = f"{first_comment} Which step are you building first?"
    data["firstComment"] = first_comment
    return data


def validate_payload(data: dict, slide_count: int) -> tuple[bool, list[str]]:
    errors: list[str] = []

    required_keys = ["slide2", "slide3", "slide4", "slideClose", "caption", "firstComment"]
    if slide_count == 6:
        required_keys.append("slide5")
    for k in required_keys:
        if k not in data or not data[k]:
            errors.append(f"Missing required section '{k}'")

    s2 = data.get("slide2") or {}
    if len(s2.get("nodes") or []) < 3 and not (s2.get("contrastLeft") and s2.get("contrastRight")):
        errors.append("Slide 2 must provide visual diagram nodes or contrast blocks")

    s3 = data.get("slide3") or {}
    if len(s3.get("cards") or []) < 2:
        errors.append("Slide 3 must contain at least 2 verbatim artefact cards")

    s4 = data.get("slide4") or {}
    if len(s4.get("steps") or []) < 3:
        errors.append("Slide 4 must contain 3-4 numbered/timed process steps")

    def walk_strings(obj, loc="root"):
        if isinstance(obj, str):
            yield loc, obj
        elif isinstance(obj, dict):
            for k, v in obj.items():
                yield from walk_strings(v, f"{loc}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                yield from walk_strings(v, f"{loc}[{i}]")

    for loc, txt in walk_strings(data):
        for pattern, msg in BANNED_PATTERNS:
            if pattern.search(txt):
                errors.append(f"{msg} at {loc}: '{txt[:70]}'")

    caption = str(data.get("caption") or "")
    if "full system in bio" not in caption.lower():
        errors.append("Caption missing 'Full system in bio.'")
    if "?" not in caption:
        errors.append("Caption missing open-ended question")

    return len(errors) == 0, errors


def generate_deck_content(door: dict, inventory: dict, slide_count: int) -> dict:
    def gemini_builder(model_name: str):
        def execute():
            client = get_client()
            resp = client.models.generate_content(model=model_name, contents=current_prompt)
            return resp.text
        return execute

    def groq_builder(model_name: str):
        def execute():
            client = get_groq_client()
            messages = [
                {"role": "system", "content": "Return ONLY one valid JSON object. No markdown fences."},
                {"role": "user", "content": current_prompt},
            ]
            try:
                resp = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    response_format={"type": "json_object"},
                )
                content = (resp.choices[0].message.content or "").strip()
                if content:
                    extract_json_object(content)
                    return content
            except Exception as exc:
                err_str = str(exc)
                if "json_validate_failed" not in err_str and "400" not in err_str and not isinstance(exc, (ValueError, json.JSONDecodeError)):
                    raise

            fallback_model = "llama-3.3-70b-versatile" if model_name != "llama-3.3-70b-versatile" else "openai/gpt-oss-120b"
            resp = client.chat.completions.create(
                model=fallback_model,
                messages=messages,
                response_format={"type": "json_object"},
            )
            return resp.choices[0].message.content or ""
        return execute

    last_errors: list[str] = []
    for attempt in range(1, 4):
        current_prompt = build_prompt(door, inventory, slide_count, retry_feedback=last_errors or None)
        raw = call_with_fallback(
            gemini_api_func_builder=gemini_builder,
            groq_api_func_builder=groq_builder,
            model_chain=DEFAULT_HYBRID_CASCADE,
        )
        parsed = extract_json_object(raw)
        repaired = auto_repair_payload(parsed, door, inventory, slide_count)
        ok, last_errors = validate_payload(repaired, slide_count)
        if ok:
            tags = random.choice(HASHTAG_POOL)[:4]
            full_caption = f"{repaired['caption'].strip()}\n\n{' '.join(tags)}"
            return {
                "door_id": door["id"],
                "scene_key": door["scene_key"],
                "slide_count": slide_count,
                "brand_handle": inventory["brand_handle"],
                "cover": {
                    "setupLine": door["setup_line"],
                    "desireAsset": door["desire_asset"],
                    "kickerText": door["kicker_text"],
                    "pillText": door["pill_text"],
                    "coverWordCount": count_words(f"{door['setup_line']} {door['desire_asset']}"),
                },
                "content": repaired,
                "caption": full_caption,
                "first_comment": repaired["firstComment"].strip(),
                "generated_at": now_aedt().isoformat(),
                "validation": {"passed": True, "attempts": attempt, "errors": []},
            }
        print(f"[VALIDATION] Attempt {attempt}/3 failed: {last_errors}")

    raise ValueError(f"Carousel generation failed validation after 3 attempts: {last_errors}")


def normalize_scene_to_monochrome_canvas(raw_img: Path, out_img: Path) -> bool:
    """Normalizes any generated scene to exact 1080x1350 pure monochrome with dark upper void."""
    if not shutil.which("ffmpeg"):
        shutil.copyfile(raw_img, out_img)
        return True

    vf = (
        f"scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
        f"crop={CANVAS_W}:{CANVAS_H},"
        "format=gray,eq=contrast=1.18:brightness=-0.06,"
        "format=rgb24"
    )
    cmd = ["ffmpeg", "-y", "-i", str(raw_img), "-vf", vf, "-frames:v", "1", str(out_img)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and out_img.exists()


def ensure_scene_image(scene_key: str, page, force_regen: bool = False) -> Path:
    """
    Returns path to cached 1080x1350 monochrome base visual.
    1. Reuses cached ASSETS_DIR/<scene_key>.png unless force_regen=True.
    2. Attempts bespoke Gemini image generation (`aspect_ratio='4:5'`).
    3. Falls back cleanly to deterministic Playwright procedural monochrome visual.
    """
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    target_path = ASSETS_DIR / f"{scene_key}.png"
    if target_path.exists() and not force_regen:
        print(f"Using cached monochrome scene visual: {target_path.name}")
        return target_path

    prompt = SCENE_PROMPTS.get(scene_key, SCENE_PROMPTS["crowd_cube"])
    raw_tmp = ASSETS_DIR / f"_{scene_key}_raw.png"

    if genai_types is not None:
        client = get_client()
        for model_name in IMAGE_GEN_MODELS:
            try:
                print(f"Generating bespoke monochrome base visual ({scene_key}) via {model_name}...")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=genai_types.ImageConfig(aspect_ratio="4:5"),
                    ),
                )
                for candidate in getattr(resp, "candidates", []) or []:
                    for part in getattr(candidate.content, "parts", []) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            raw_tmp.write_bytes(inline.data)
                            if normalize_scene_to_monochrome_canvas(raw_tmp, target_path):
                                raw_tmp.unlink(missing_ok=True)
                                print(f"Saved monochrome scene visual: {target_path.name}")
                                return target_path
            except Exception as exc:
                print(f"[SCENE GEN] {model_name} skipped ({exc})")

    raw_tmp.unlink(missing_ok=True)
    print(f"Rendering procedural monochrome fallback scene for '{scene_key}'...")
    fallback_html = build_procedural_scene_html(scene_key)
    TEMPLATE_PATH.write_text(fallback_html, encoding="utf-8")
    page.goto(f"file://{TEMPLATE_PATH.resolve()}", wait_until="load")
    page.wait_for_timeout(80)
    page.screenshot(path=str(target_path), type="png")
    return target_path


def build_procedural_scene_html(scene_key: str) -> str:
    """Pure code-rendered monochrome fallback art if image generation is unavailable."""
    svg_map = {
        "timer_ring": """
          <svg viewBox="0 0 1080 1350" width="1080" height="1350">
            <defs>
              <radialGradient id="g1" cx="50%" cy="68%" r="42%">
                <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.28"/>
                <stop offset="55%" stop-color="#A1A1AA" stop-opacity="0.08"/>
                <stop offset="100%" stop-color="#050507" stop-opacity="0"/>
              </radialGradient>
            </defs>
            <rect width="1080" height="1350" fill="#050507"/>
            <rect width="1080" height="1350" fill="url(#g1)"/>
            <circle cx="540" cy="920" r="290" fill="none" stroke="rgba(255,255,255,0.45)" stroke-width="3" stroke-dasharray="6 18"/>
            <circle cx="540" cy="920" r="250" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="2"/>
            <ellipse cx="540" cy="835" rx="22" ry="26" fill="#0D0D10" stroke="rgba(255,255,255,0.55)" stroke-width="2"/>
            <path d="M490 1030 L504 885 Q540 870 576 885 L590 1030 Z" fill="#0A0A0C" stroke="rgba(255,255,255,0.35)" stroke-width="2"/>
          </svg>
        """,
        "screen_wall": """
          <svg viewBox="0 0 1080 1350" width="1080" height="1350">
            <rect width="1080" height="1350" fill="#050507"/>
            <g fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.22)" stroke-width="2">
              <rect x="110" y="650" width="240" height="340" rx="8"/>
              <rect x="420" y="620" width="240" height="390" rx="8"/>
              <rect x="730" y="650" width="240" height="340" rx="8"/>
            </g>
            <ellipse cx="540" cy="915" rx="22" ry="26" fill="#0B0B0D" stroke="rgba(255,255,255,0.5)" stroke-width="2"/>
            <path d="M494 1140 L506 965 Q540 950 574 965 L586 1140 Z" fill="#09090B" stroke="rgba(255,255,255,0.3)" stroke-width="2"/>
          </svg>
        """,
    }
    default_svg = """
      <svg viewBox="0 0 1080 1350" width="1080" height="1350">
        <defs>
          <radialGradient id="glow" cx="50%" cy="66%" r="38%">
            <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.34"/>
            <stop offset="45%" stop-color="#A1A1AA" stop-opacity="0.1"/>
            <stop offset="100%" stop-color="#050507" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <rect width="1080" height="1350" fill="#050507"/>
        <rect width="1080" height="1350" fill="url(#glow)"/>
        <polygon points="540,770 610,810 610,890 540,930 470,890 470,810" fill="rgba(255,255,255,0.16)" stroke="#FFFFFF" stroke-width="3"/>
        <line x1="540" y1="770" x2="540" y2="850" stroke="#FFFFFF" stroke-width="2"/>
        <line x1="540" y1="850" x2="610" y2="810" stroke="#FFFFFF" stroke-width="2"/>
        <line x1="540" y1="850" x2="470" y2="810" stroke="#FFFFFF" stroke-width="2"/>
        <ellipse cx="540" cy="690" rx="28" ry="34" fill="#0A0A0D" stroke="rgba(255,255,255,0.6)" stroke-width="2"/>
        <path d="M450 1060 L485 755 Q540 735 595 755 L630 1060 Z" fill="#08080A" stroke="rgba(255,255,255,0.28)" stroke-width="2"/>
      </svg>
    """
    svg = svg_map.get(scene_key, default_svg)
    return f"<!DOCTYPE html><html><body style='margin:0;background:#050507;overflow:hidden;'>{svg}</body></html>"


def shared_fonts_and_base_css() -> str:
    return """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=Playfair+Display:ital,wght@0,700;0,800;1,700;1,800&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
:root { --fit-scale: 1; }
html, body {
  width: 1080px; height: 1350px; overflow: hidden;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
  -webkit-font-smoothing: antialiased;
}
"""


def build_cover_html(deck: dict, scene_uri: str, transparent_mode: bool = False) -> str:
    cover = deck["cover"]
    setup = html.escape(cover["setupLine"].upper())
    desire_html = sanitize_html_lines(cover["desireAsset"].upper())
    pill = html.escape(cover["pillText"].upper())
    handle = html.escape(deck["brand_handle"])

    bg_css = "background: transparent;" if transparent_mode else "background: #050507;"
    bg_layers = "" if transparent_mode else f"""
      <div class="bg-scene" style="background-image: url('{scene_uri}');"></div>
      <div class="bg-vignette"></div>
    """

    css = f"""
{shared_fonts_and_base_css()}
html, body {{ {bg_css} position: relative; color: #FFFFFF; }}
.bg-scene {{
  position: absolute; inset: 0; background-size: cover; background-position: center bottom;
  filter: grayscale(100%) contrast(116%) brightness(90%); z-index: 1;
}}
.bg-vignette {{
  position: absolute; inset: 0; z-index: 2;
  background: linear-gradient(180deg,
    rgba(5,5,7,0.98) 0%,
    rgba(5,5,7,0.92) 34%,
    rgba(5,5,7,0.34) 56%,
    rgba(5,5,7,0.22) 78%,
    rgba(5,5,7,0.88) 100%);
}}
.cover-frame {{
  position: relative; z-index: 3; width: 1080px; height: 1350px;
  padding: 84px 64px 36px; display: flex; flex-direction: column;
  justify-content: space-between; align-items: center; text-align: center;
}}
.cover-stage {{
  width: 100%; max-height: 640px; display: flex; flex-direction: column;
  align-items: center; gap: calc(20px * var(--fit-scale));
}}
.setup-chrome {{
  font-family: 'Inter', sans-serif; font-weight: 800;
  font-size: calc(46px * var(--fit-scale)); letter-spacing: 0.22em;
  text-transform: uppercase; line-height: 1.1;
  background: linear-gradient(180deg, #FFFFFF 0%, #E5E7EB 55%, #9CA3AF 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
  filter: drop-shadow(0 2px 10px rgba(255,255,255,0.18));
}}
.desire-red {{
  font-family: 'Playfair Display', Georgia, serif; font-weight: 800; font-style: italic;
  font-size: calc(114px * var(--fit-scale)); line-height: 0.98; letter-spacing: -0.015em;
  color: rgb(255, 28, 28);
  text-shadow: 0 0 32px rgba(255, 28, 28, 0.42), 0 4px 16px rgba(0, 0, 0, 0.85);
  max-width: 960px;
}}
.system-pill {{
  margin-top: calc(10px * var(--fit-scale));
  padding: 13px 32px; border-radius: 999px;
  border: 1.8px solid rgba(255, 255, 255, 0.72);
  background: rgba(8, 8, 12, 0.58);
  font-family: 'Inter', sans-serif; font-weight: 600;
  font-size: calc(27px * var(--fit-scale)); letter-spacing: 0.14em;
  color: #FFFFFF; text-transform: uppercase;
}}
.cover-footer {{
  font-size: 23px; font-weight: 400; color: rgba(190, 195, 205, 0.85);
  letter-spacing: 0.01em; padding-bottom: 6px;
}}
"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><style>{css}</style></head>
<body>
  {bg_layers}
  <div class="cover-frame" id="slide-frame">
    <div class="cover-stage" id="body-stage">
      <div class="setup-chrome">{setup}</div>
      <div class="desire-red">{desire_html}</div>
      <div class="system-pill">{pill}</div>
    </div>
    <div class="cover-footer">{handle}</div>
  </div>
</body>
</html>"""


def build_cover_pulse_html(scene_key: str) -> str:
    """Transparent RGBA ambient light-pulse layer overlaid in the lower half during the 4s loop."""
    if scene_key == "timer_ring":
        glow = """
          <div style="position:absolute;left:50%;top:64%;width:640px;height:640px;transform:translate(-50%,-50%);
               border-radius:50%;border:3px solid rgba(255,255,255,0.22);
               box-shadow:0 0 80px rgba(255,255,255,0.24), inset 0 0 60px rgba(255,40,40,0.16);"></div>
        """
    elif scene_key == "screen_wall":
        glow = """
          <div style="position:absolute;left:50%;top:64%;width:760px;height:360px;transform:translate(-50%,-50%);
               background:radial-gradient(ellipse at center, rgba(255,255,255,0.26) 0%, rgba(255,35,35,0.08) 45%, rgba(0,0,0,0) 75%);
               filter:blur(16px);"></div>
        """
    else:
        glow = """
          <div style="position:absolute;left:50%;top:63%;width:520px;height:520px;transform:translate(-50%,-50%);
               background:radial-gradient(circle, rgba(255,255,255,0.30) 0%, rgba(255,28,28,0.10) 42%, rgba(0,0,0,0) 72%);
               filter:blur(14px);"></div>
        """
    return f"""<!DOCTYPE html>
<html><body style="margin:0;width:1080px;height:1350px;background:transparent;position:relative;overflow:hidden;">
{glow}
</body></html>"""


def build_interior_slide_html(deck: dict, slide_index: int, total_slides: int, scene_uri: str) -> str:
    content = deck["content"]
    kicker = html.escape(deck["cover"]["kickerText"].upper())
    handle = html.escape(deck["brand_handle"])
    is_close = slide_index == total_slides

    if slide_index == 2:
        s = content["slide2"]
        setup = html.escape(str(s.get("setupLine", "THE SYSTEM:")).upper())
        red_hl = sanitize_html_lines(str(s.get("redHeadline", "ONE PRODUCT.")).upper())
        mode = s.get("mode", "diagram")
        if mode == "contrast" and s.get("contrastLeft") and s.get("contrastRight"):
            left = s["contrastLeft"]
            right = s["contrastRight"]
            l_items = "".join(f"<div class='contrast-item muted'>{html.escape(str(x))}</div>" for x in left.get("items", [])[:4])
            r_items = "".join(f"<div class='contrast-item'>{html.escape(str(x))}</div>" for x in right.get("items", [])[:4])
            body_html = f"""
              <div class="contrast-grid">
                <div class="dark-card">
                  <div class="card-title muted-head">{html.escape(str(left.get('title', 'OLD DEFAULT')))}</div>
                  {l_items}
                </div>
                <div class="dark-card highlight-card">
                  <div class="card-title red-head">{html.escape(str(right.get('title', 'THE SYSTEM')))}</div>
                  {r_items}
                </div>
              </div>
              <div class="bottom-red-note">{html.escape(str(s.get('bottomTakeaway', '')))}</div>
            """
        else:
            nodes = s.get("nodes", [])[:4]
            node_blocks = []
            for idx, n in enumerate(nodes):
                is_hi = bool(n.get("highlight")) or idx == len(nodes) - 1
                cls = "diagram-card highlight-card" if is_hi else "diagram-card"
                step = html.escape(str(n.get("step", f"0{idx+1}")))
                title = html.escape(str(n.get("title", "")).upper())
                sub = html.escape(str(n.get("sub", "")))
                node_blocks.append(
                    f'<div class="{cls}"><div class="diag-title">{step} {title}</div>'
                    f'<div class="diag-sub">{sub}</div></div>'
                )
                if idx < len(nodes) - 1:
                    node_blocks.append('<div class="diag-arrow">&darr;</div>')
            body_html = f"""
              <div class="diagram-stack">{"".join(node_blocks)}</div>
              <div class="bottom-red-note">{html.escape(str(s.get('bottomTakeaway', '')))}</div>
            """

    elif slide_index == 3:
        s = content["slide3"]
        setup = html.escape(str(s.get("setupLine", "")).upper())
        red_hl = sanitize_html_lines(str(s.get("redHeadline", "")).upper())
        cards_html = "".join(
            f'<div class="dark-card artefact-card">'
            f'<div class="artefact-title">{html.escape(str(c.get("title", "")))}</div>'
            f'<div class="artefact-body">{html.escape(str(c.get("body", "")))}</div>'
            f'</div>'
            for c in (s.get("cards") or [])[:3]
        )
        body_html = f"""
          <div class="cards-stack">{cards_html}</div>
          <div class="bottom-red-note">{html.escape(str(s.get('bottomNote', '')))}</div>
        """

    elif slide_index == 4:
        s = content["slide4"]
        setup = html.escape(str(s.get("setupLine", "")).upper())
        red_hl = sanitize_html_lines(str(s.get("redHeadline", "")).upper())
        steps_html = "".join(
            f'<div class="timeline-row">'
            f'  <div class="step-badge">{html.escape(str(st.get("badge", "")))}</div>'
            f'  <div class="step-copy">'
            f'    <div class="step-title">{html.escape(str(st.get("title", "")))}</div>'
            f'    <div class="step-sub">{html.escape(str(st.get("sub", "")))}</div>'
            f'  </div>'
            f'</div>'
            for st in (s.get("steps") or [])[:4]
        )
        body_html = f"""
          <div class="timeline-list">{steps_html}</div>
          <div class="bottom-red-note">{html.escape(str(s.get('bottomTakeaway', '')))}</div>
        """

    elif slide_index == 5 and not is_close:
        s = content["slide5"]
        setup = html.escape(str(s.get("setupLine", "ALREADY BUILT.")).upper())
        red_hl = sanitize_html_lines(str(s.get("redHeadline", "ALREADY LIVE.")).upper())
        products = s.get("products") or []
        shelf_items = [p for p in products if not p.get("flagship")][:6]
        flagship_items = [p for p in products if p.get("flagship")]
        grid_html = "".join(
            f'<div class="shelf-card">{html.escape(str(p.get("name", "")))}</div>'
            for p in shelf_items
        )
        flagship_html = ""
        if flagship_items:
            flagship_html = (
                f'<div class="shelf-flagship">{html.escape(str(flagship_items[0].get("name", "")))}</div>'
            )
        body_html = f"""
          <div class="shelf-grid">{grid_html}</div>
          {flagship_html}
          <div class="bottom-red-note">{html.escape(str(s.get('bottomNote', 'Real products. Real shelf. No fake proof.')))}</div>
        """

    else:
        s = content["slideClose"]
        setup = html.escape(str(s.get("setupLine", "START WITH ONE.")).upper())
        red_hl = sanitize_html_lines(str(s.get("redHeadline", "MAKE IT PAY.")).upper())
        body_txt = sanitize_html_lines(str(s.get("bodyText", "")))
        cta_pill = html.escape(str(s.get("ctaPill", "FULL SYSTEM IN BIO")).upper())
        sub_note = html.escape(str(s.get("subNote", "Save this. Send it to someone sitting on an idea.")))
        body_html = f"""
          <div class="close-body">{body_txt}</div>
          <div class="close-pill-wrap"><div class="close-pill">{cta_pill}</div></div>
          <div class="close-sub">{sub_note}</div>
        """

    strip_opacity = "0.42" if is_close or slide_index in (2, 4, 5) else "0.24"
    css = f"""
{shared_fonts_and_base_css()}
html, body {{ background: #060608; color: #FFFFFF; position: relative; }}
.ambient-red {{
  position: absolute; inset: 0; z-index: 1;
  background: radial-gradient(ellipse 90% 34% at 50% 0%, rgba(255, 28, 28, 0.16) 0%, rgba(6, 6, 8, 0) 70%);
}}
.bottom-scene {{
  position: absolute; left: 0; right: 0; bottom: 0; height: 520px; z-index: 1;
  background-size: cover; background-position: center bottom;
  filter: grayscale(100%) contrast(115%) brightness(65%); opacity: {strip_opacity};
  -webkit-mask-image: linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,0.9) 55%, rgba(0,0,0,1) 100%);
  mask-image: linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,0.9) 55%, rgba(0,0,0,1) 100%);
}}
.slide-frame {{
  position: relative; z-index: 3; width: 1080px; height: 1350px;
  padding: 58px 72px 36px; display: flex; flex-direction: column;
  justify-content: space-between;
}}
.top-bar {{
  display: flex; justify-content: space-between; align-items: center; flex-shrink: 0;
}}
.kicker-red {{
  font-size: 21px; font-weight: 600; color: rgb(255, 70, 70);
  letter-spacing: 0.04em; text-transform: uppercase;
}}
.page-counter {{
  font-size: 21px; font-weight: 500; color: rgb(170, 175, 185);
}}
.content-stage {{
  flex: 1; min-height: 0; display: flex; flex-direction: column;
  justify-content: flex-start; padding-top: calc(44px * var(--fit-scale));
  gap: calc(28px * var(--fit-scale));
}}
.header-block {{ display: flex; flex-direction: column; gap: 6px; flex-shrink: 0; }}
.setup-white {{
  font-size: calc(40px * var(--fit-scale)); font-weight: 800; line-height: 1.15;
  letter-spacing: 0.02em; color: #FFFFFF; text-transform: uppercase;
}}
.headline-red {{
  font-family: 'Playfair Display', Georgia, serif; font-weight: 800; font-style: italic;
  font-size: calc(86px * var(--fit-scale)); line-height: 1.02; color: rgb(255, 28, 28);
  text-shadow: 0 0 26px rgba(255, 28, 28, 0.28);
}}
.diagram-stack {{ display: flex; flex-direction: column; align-items: center; gap: calc(8px * var(--fit-scale)); width: 100%; }}
.diagram-card {{
  width: 100%; background: rgba(14, 15, 20, 0.88);
  border: 1.5px solid rgba(255, 255, 255, 0.20); border-radius: 14px;
  padding: calc(22px * var(--fit-scale)) calc(28px * var(--fit-scale));
  display: flex; flex-direction: column; gap: 6px;
}}
.diagram-card.highlight-card, .dark-card.highlight-card {{
  border-color: rgb(255, 48, 48);
  box-shadow: 0 0 24px rgba(255, 28, 28, 0.16);
}}
.diag-title {{
  font-size: calc(30px * var(--fit-scale)); font-weight: 700; color: #FFFFFF; letter-spacing: 0.01em;
}}
.diagram-card.highlight-card .diag-title {{ color: rgb(255, 70, 70); }}
.diag-sub {{
  font-size: calc(25px * var(--fit-scale)); color: rgb(195, 200, 210); font-weight: 400;
}}
.diag-arrow {{
  font-size: calc(28px * var(--fit-scale)); font-weight: 800; color: rgb(255, 48, 48); line-height: 0.95;
}}
.contrast-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; width: 100%; }}
.dark-card {{
  background: rgba(14, 15, 20, 0.88); border: 1.5px solid rgba(255, 255, 255, 0.20);
  border-radius: 14px; padding: calc(24px * var(--fit-scale)) calc(26px * var(--fit-scale));
  display: flex; flex-direction: column; gap: 14px;
}}
.card-title {{ font-size: calc(26px * var(--fit-scale)); font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }}
.muted-head {{ color: rgb(170, 175, 185); }}
.red-head {{ color: rgb(255, 70, 70); }}
.contrast-item {{ font-size: calc(28px * var(--fit-scale)); line-height: 1.38; color: rgb(232, 236, 242); }}
.contrast-item.muted {{ color: rgb(170, 175, 185); }}
.cards-stack {{ display: flex; flex-direction: column; gap: calc(18px * var(--fit-scale)); width: 100%; }}
.artefact-card {{ gap: 10px; }}
.artefact-title {{ font-size: calc(30px * var(--fit-scale)); font-weight: 700; color: #FFFFFF; }}
.artefact-body {{ font-size: calc(26px * var(--fit-scale)); line-height: 1.42; color: rgb(210, 215, 224); font-style: italic; }}
.timeline-list {{ display: flex; flex-direction: column; gap: calc(28px * var(--fit-scale)); margin-top: 8px; }}
.timeline-row {{ display: flex; align-items: flex-start; gap: 22px; }}
.step-badge {{
  min-width: 64px; height: 64px; border-radius: 999px;
  border: 2px solid rgb(255, 48, 48); background: rgba(255, 28, 28, 0.08);
  display: flex; align-items: center; justify-content: center;
  font-size: calc(19px * var(--fit-scale)); font-weight: 700; color: rgb(255, 70, 70);
  flex-shrink: 0; margin-top: 2px;
}}
.step-copy {{ display: flex; flex-direction: column; gap: 6px; }}
.step-title {{ font-size: calc(38px * var(--fit-scale)); font-weight: 700; color: #FFFFFF; line-height: 1.15; }}
.step-sub {{ font-size: calc(31px * var(--fit-scale)); color: rgb(205, 210, 220); line-height: 1.38; }}
.shelf-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; width: 100%; }}
.shelf-card {{
  background: rgba(14, 15, 20, 0.88); border: 1.5px solid rgba(255, 255, 255, 0.22);
  border-radius: 14px; padding: calc(24px * var(--fit-scale)) calc(24px * var(--fit-scale));
  font-size: calc(28px * var(--fit-scale)); font-weight: 600; line-height: 1.28; color: #FFFFFF;
  display: flex; align-items: center;
}}
.shelf-flagship {{
  align-self: center; width: 54%; text-align: center;
  background: rgba(24, 10, 12, 0.90); border: 1.8px solid rgb(255, 48, 48);
  border-radius: 14px; padding: calc(26px * var(--fit-scale)) 28px;
  font-size: calc(29px * var(--fit-scale)); font-weight: 700; color: rgb(255, 70, 70);
}}
.bottom-red-note {{
  font-size: calc(29px * var(--fit-scale)); font-weight: 500; line-height: 1.4;
  color: rgb(255, 70, 70); margin-top: 4px;
}}
.close-body {{
  font-size: calc(36px * var(--fit-scale)); line-height: 1.45;
  color: rgb(225, 230, 238); max-width: 936px; margin-top: 10px;
}}
.close-pill-wrap {{ display: flex; justify-content: center; width: 100%; margin: 22px 0 8px; }}
.close-pill {{
  padding: 20px 48px; border-radius: 999px;
  border: 2px solid rgba(255, 255, 255, 0.85);
  background: rgba(12, 12, 16, 0.72);
  font-size: calc(28px * var(--fit-scale)); font-weight: 600;
  letter-spacing: 0.08em; color: #FFFFFF; text-transform: uppercase;
}}
.close-sub {{
  font-size: calc(27px * var(--fit-scale)); color: rgb(200, 206, 216); line-height: 1.4;
}}
.slide-footer {{
  text-align: center; font-size: 23px; font-weight: 400;
  color: rgba(175, 180, 190, 0.85); flex-shrink: 0; padding-top: 10px;
}}
"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><style>{css}</style></head>
<body>
  <div class="ambient-red"></div>
  <div class="bottom-scene" style="background-image: url('{scene_uri}');"></div>
  <div class="slide-frame" id="slide-frame">
    <div class="top-bar">
      <div class="kicker-red">{kicker}</div>
      <div class="page-counter">{slide_index} / {total_slides}</div>
    </div>
    <div class="content-stage" id="body-stage">
      <div class="header-block">
        <div class="setup-white">{setup}</div>
        <div class="headline-red">{red_hl}</div>
      </div>
      {body_html}
    </div>
    <div class="slide-footer">{handle}</div>
  </div>
</body>
</html>"""


def autofit_and_check_overflow(page) -> dict:
    js_check = """
    () => {
      const frame = document.getElementById('slide-frame');
      const stage = document.getElementById('body-stage');
      if (!frame || !stage) return { ok: true, overflow: false, overlap: false };
      const overflow = (
        document.documentElement.scrollHeight > 1350 ||
        document.documentElement.scrollWidth > 1080 ||
        frame.scrollHeight > frame.clientHeight + 2 ||
        stage.scrollHeight > stage.clientHeight + 2
      );
      let overlap = false;
      const children = Array.from(stage.children);
      for (let i = 0; i < children.length - 1; i++) {
        const a = children[i].getBoundingClientRect();
        const b = children[i + 1].getBoundingClientRect();
        if (a.bottom > b.top + 2) {
          overlap = true;
          break;
        }
      }
      return { ok: !overflow && !overlap, overflow, overlap };
    }
    """
    scales = [1.0, 0.94, 0.88, 0.82, 0.76, 0.70]
    last_res = {"ok": False, "overflow": True, "overlap": False}
    used_scale = 1.0
    for scale in scales:
        used_scale = scale
        page.evaluate(f"document.documentElement.style.setProperty('--fit-scale', '{scale}');")
        page.wait_for_timeout(40)
        last_res = page.evaluate(js_check)
        if last_res["ok"]:
            break
    return {
        "passed": bool(last_res["ok"]),
        "overflow": bool(last_res["overflow"]),
        "overlap": bool(last_res["overlap"]),
        "fit_scale": used_scale,
    }


def render_animated_cover_mp4(
    scene_path: Path,
    typo_overlay_path: Path,
    pulse_layer_path: Path,
    out_mp4_path: Path,
) -> bool:
    """
    Composites locked crisp typography over the monochrome scene with subtle 30fps
    4-second seamless light pulses and flicker.
    """
    if not shutil.which("ffmpeg"):
        print("[WARNING] ffmpeg not installed; skipping MP4 cover export (static PNG still saved).")
        return False

    filter_complex = (
        f"[0:v]scale={CANVAS_W}:{CANVAS_H},format=rgb24,"
        f"eq=brightness='0.03*sin(2*PI*t/2)+0.014*sin(2*PI*t/0.5)':"
        f"contrast='1+0.06*sin(2*PI*t/4)':eval=frame[bg];"
        f"[1:v]scale={CANVAS_W}:{CANVAS_H},format=rgba[pulse];"
        f"[bg][pulse]overlay=x='70*sin(2*PI*t/4)':y='22*cos(2*PI*t/2)':shortest=1[lit];"
        f"[2:v]scale={CANVAS_W}:{CANVAS_H},format=rgba[typo];"
        f"[lit][typo]overlay=0:0:shortest=1,format=yuv420p[out]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(scene_path),
        "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(pulse_layer_path),
        "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(typo_overlay_path),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-r", str(LOOP_FPS),
        "-t", str(LOOP_SECONDS),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[ERROR] ffmpeg failed: {res.stderr[-400:]}")
        return False
    print(f"Exported animated 4s cover loop: {out_mp4_path.name}")
    return True


def render_carousel(deck: dict, force_regen_bg: bool = False, skip_video: bool = False) -> dict:
    CAROUSEL_DIR.mkdir(parents=True, exist_ok=True)
    for old in list(CAROUSEL_DIR.glob("output-slide-*.png")) + list(CAROUSEL_DIR.glob("output-slide-*.mp4")):
        old.unlink()

    total_slides = int(deck["slide_count"])
    scene_key = deck["scene_key"]
    qa_logs: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox"])
        page = browser.new_page(viewport={"width": CANVAS_W, "height": CANVAS_H})

        scene_path = ensure_scene_image(scene_key, page, force_regen=force_regen_bg)
        scene_uri = scene_path.resolve().as_uri()

        # 1. Static Slide 1 Cover PNG + QA
        cover_html = build_cover_html(deck, scene_uri, transparent_mode=False)
        TEMPLATE_PATH.write_text(cover_html, encoding="utf-8")
        page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(120)

        qa1 = autofit_and_check_overflow(page)
        qa1["slide"] = 1
        qa_logs.append(qa1)
        slide1_png = CAROUSEL_DIR / "output-slide-1.png"
        page.screenshot(path=str(slide1_png), type="png")
        print(f"Saved {slide1_png.name} (fit_scale={qa1['fit_scale']}, passed={qa1['passed']})")

        # 2. Animated Slide 1 MP4 (locked RGBA typography + pulsing light overlay)
        slide1_mp4 = CAROUSEL_DIR / "output-slide-1.mp4"
        video_exported = False
        if not skip_video:
            typo_tmp = CAROUSEL_DIR / "_cover_typo_overlay.png"
            pulse_tmp = CAROUSEL_DIR / "_cover_pulse_layer.png"

            typo_html = build_cover_html(deck, scene_uri, transparent_mode=True)
            TEMPLATE_PATH.write_text(typo_html, encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.evaluate(f"document.documentElement.style.setProperty('--fit-scale', '{qa1['fit_scale']}');")
            page.wait_for_timeout(80)
            page.screenshot(path=str(typo_tmp), type="png", omit_background=True)

            TEMPLATE_PATH.write_text(build_cover_pulse_html(scene_key), encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="load")
            page.wait_for_timeout(40)
            page.screenshot(path=str(pulse_tmp), type="png", omit_background=True)

            video_exported = render_animated_cover_mp4(scene_path, typo_tmp, pulse_tmp, slide1_mp4)
            typo_tmp.unlink(missing_ok=True)
            pulse_tmp.unlink(missing_ok=True)

        # 3. Static Interior Slides 2..N
        for idx in range(2, total_slides + 1):
            slide_html = build_interior_slide_html(deck, idx, total_slides, scene_uri)
            TEMPLATE_PATH.write_text(slide_html, encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(120)

            qa = autofit_and_check_overflow(page)
            qa["slide"] = idx
            qa_logs.append(qa)
            if not qa["passed"]:
                print(f"[QA WARNING] Slide {idx} overflow/overlap remained at scale {qa['fit_scale']}")

            out_png = CAROUSEL_DIR / f"output-slide-{idx}.png"
            page.screenshot(path=str(out_png), type="png")
            print(f"Saved {out_png.name} (fit_scale={qa['fit_scale']}, passed={qa['passed']})")

        browser.close()

    deck["render_qa"] = qa_logs
    deck["assets"] = {
        "cover_mp4": slide1_mp4.name if video_exported else None,
        "slides": [
            (slide1_mp4.name if (i == 1 and video_exported) else f"output-slide-{i}.png")
            for i in range(1, total_slides + 1)
        ],
    }
    METADATA_PATH.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Rendered {total_slides} slides and wrote {METADATA_PATH.name}.")
    return deck


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Faceless Luxury Editorial Carousel Engine")
    parser.add_argument("--door", default=None, help="Force a specific cover door id from carousel_inventory.json")
    parser.add_argument("--slides", type=int, choices=[5, 6], default=6, help="Carousel length (5 or 6 slides)")
    parser.add_argument("--regen-bg", action="store_true", help="Regenerate cached monochrome base scene visual")
    parser.add_argument("--skip-video", action="store_true", help="Skip Slide 1 MP4 export (PNGs only)")
    args = parser.parse_args()

    inventory = load_inventory()
    history = load_history()
    selected_door = pick_next_door(inventory, history, force_door=args.door)
    print(f"Selected door '{selected_door['id']}' (scene={selected_door['scene_key']}, slides={args.slides})")

    deck_payload = generate_deck_content(selected_door, inventory, slide_count=args.slides)
    render_carousel(deck_payload, force_regen_bg=args.regen_bg, skip_video=args.skip_video)
    save_history(
        {
            "door_id": selected_door["id"],
            "scene_key": selected_door["scene_key"],
            "desire_asset": selected_door["kicker_text"],
            "slide_count": args.slides,
            "timestamp": deck_payload["generated_at"],
        },
        history,
    )

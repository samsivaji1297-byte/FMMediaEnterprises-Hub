import argparse
import html
import json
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

CANVAS_W, CANVAS_H, LOOP_SECONDS, LOOP_FPS = 1080, 1350, 4, 30
IMAGE_GEN_MODELS = ["gemini-3.1-flash-lite-image", "gemini-3.1-flash-image-preview", "gemini-2.5-flash-image", "gemini-3-pro-image"]
IMAGEN_MODELS = ["imagen-4.0-generate-001", "imagen-3.0-generate-002"]

ACCENT_THEMES = {
    "red": {"rgb": "255, 28, 28", "kicker": "255, 70, 70", "border": "255, 48, 48"},
    "gold": {"rgb": "245, 196, 66", "kicker": "250, 212, 102", "border": "245, 196, 66"},
    "blue": {"rgb": "56, 189, 248", "kicker": "96, 205, 252", "border": "56, 189, 248"},
    "green": {"rgb": "52, 211, 153", "kicker": "82, 224, 170", "border": "52, 211, 153"},
}

SCENE_PROMPTS = {
    "crowd_cube": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator in tailored suit above a dark crowd holding faint glowing phones, holding a bright glowing white geometric cube before his chest. Zero text, no face.",
    "screen_wall": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator from behind facing curved glowing monochrome terminal screens in a dark gallery with floor reflections. Zero text, no face.",
    "timer_ring": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator standing centered inside a giant illuminated circular chronometer ring with fine radial tick marks. Zero text, zero numbers, no face.",
    "monolith_vault": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator in tailored coat facing a tall glowing silver doorway monolith across dark wet concrete. Zero text, no face.",
    "desk_terminal": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator at a minimalist dark desk with a subtle glowing slab and silver rim lighting. Zero text, no face.",
    "infinite_doors": "Monochrome black-and-white editorial illustration, 4:5 vertical, symmetrical center. Pitch-black negative space in top 42%. Lower half: faceless silhouette operator before receding lit geometric monochrome archways in fog. Zero text, no face.",
}

HASHTAG_POOL = [
    ["#DigitalProducts", "#FacelessBusiness", "#AIWorkflow", "#OnePersonBusiness"],
    ["#DigitalAssets", "#ProductCreation", "#CreatorSystems", "#BuildInPublic"],
    ["#SoloOperator", "#AISystems", "#DigitalShelf", "#FacelessMarketing"],
]

BANNED_PATTERNS = [
    (re.compile(r"\bdiagnostic\b", re.IGNORECASE), "Banned word 'Diagnostic'"),
    (re.compile(r"\bcomment\s+[\"']?[a-z0-9_-]{2,}[\"']?(?:\s+(?:below|to get|for))?", re.IGNORECASE), "Banned comment-token CTA"),
    (re.compile(r"\b(?:dm|message)\s+me\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Banned DM-token funnel"),
    (re.compile(r"\b(?:drop|type)\s+[\"'][a-z0-9_-]+[\"']", re.IGNORECASE), "Banned keyword-drop token"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "Raw URL"),
    (re.compile(r"\b(?:tier\s*[ab]|packet\.md|muse|generate_carousel|publish_carousel|groq|gemini|llama|gpt-oss)\b", re.IGNORECASE), "Internal-only name"),
    (re.compile(r"\b(?:synergy|game-changer|systemic leverage|operational blind spots|autonomous pipeline)\b", re.IGNORECASE), "Banned AI buzzword"),
    (re.compile(r"(?:make|earn|made|revenue|income|profit)\s*(?:of\s*)?\$\s*\d+|\b(?:six|seven|6|7)[-\s]figures?\b|\b\d+k\s*/\s*mo(?:nth)?\b|\bguaranteed\s+income\b", re.IGNORECASE), "Income claim"),
    (re.compile(r"(?:only|just|for|price|cost|buy|join)\s+\$\s*\d+|\$\s*\d+(?:\.\d{2})?\s*(?:/mo|per\s+month|usd|aud)\b|[£€]\s*\d+", re.IGNORECASE), "Price reference"),
]

now_aedt = lambda: datetime.now(SYDNEY_TZ)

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
        raise FileNotFoundError(f"Valid inventory not found at {INVENTORY_PATH}")
    return inv

def load_history() -> list[dict]:
    raw = load_json_safe(HISTORY_PATH, [])
    return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []

def save_history(entry: dict, history: list[dict]) -> None:
    HISTORY_PATH.write_text(json.dumps((history + [entry])[-60:], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def normalize_text(text: str) -> str:
    cleaned = re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", cleaned.lower())).strip()

def count_words(text: str) -> int:
    plain = re.sub(r"<[^>]+>", " ", re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE))
    return len(re.findall(r"[A-Za-z0-9']+", plain))

def sanitize_html_lines(text: str) -> str:
    escaped = html.escape(re.sub(r"<br\s*/?>", "[[BR]]", text or "", flags=re.IGNORECASE), quote=False)
    return escaped.replace("[[BR]]", "<br>")

def pick_next_door(inventory: dict, history: list[dict], force_door: str | None = None) -> dict:
    doors = inventory["cover_doors"]
    if force_door:
        for d in doors:
            if d["id"] == force_door:
                return d
        raise ValueError(f"Unknown door '{force_door}'")
    metrics = load_json_safe(METRICS_PATH, {})
    door_stats = metrics.get("doors", {}) if isinstance(metrics, dict) else {}
    recent_ids = [h.get("door_id") for h in history[-4:] if h.get("door_id")]
    cands = [d for d in doors if d["id"] not in recent_ids] or list(doors)
    weights = [max(0.4, min(3.0, float((door_stats.get(d["id"]) or {}).get("saves_plus_profile_per_1k", 1.0) or 1.0))) for d in cands]
    return random.choices(cands, weights=weights, k=1)[0]

def extract_json_object(raw_text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not m:
            raise
        return json.loads(m.group(0))

def build_prompt(door: dict, inventory: dict, slide_count: int, retry_feedback: list[str] | None = None) -> str:
    artefact = inventory["artefact_banks"][door["artefact_key"]]
    product_lines = "\n".join(f"- {p['name']} ({p.get('platform', 'Gumroad')}, {'FLAGSHIP' if p.get('flagship') else 'shelf'})" for p in inventory["products"])
    artefact_lines = "\n".join(f"- {c['title']}: {c['body']}" for c in artefact["cards"])
    fb = ("\nFIX THESE ERRORS:\n- " + "\n- ".join(retry_feedback) + "\n") if retry_feedback else ""
    s5_line = '- "slide5": {"setupLine": "ALREADY BUILT.", "redHeadline": "ALREADY LIVE.", "bottomNote": "Real products. Real shelf. No fake proof."},\n' if slide_count == 6 else ""

    return f"""
You are a sharp editorial strategist crafting a {slide_count}-slide faceless Instagram carousel for {inventory['brand_handle']}.

LOCKED FRONT DOOR:
- Setup Line: "{door['setup_line']}" | Desire Asset: "{normalize_text(door['desire_asset']).upper()}"
- Mechanism Pill: "{door['pill_text']}" | Search Hook: "{door['search_query']}"
- Angle (Context Lean -> Contrarian Snapback): {door['angle']}
- Slide 2 Visual Mode: "{door['slide2_mode']}"

VERIFIED ARTEFACT BANK (USE VERBATIM OR TIGHTEN SLIGHTLY):
{artefact_lines}
Remainder: {artefact['remainder_line']}

REAL LIVE PRODUCT SHELF (ONLY THESE REAL PRODUCTS):
{product_lines}

STRICT RULES: Never use "Diagnostic", prices ($), income claims, comment/DM-token bait, raw URLs, or internal codenames (Muse, Groq, Gemini, Tier A/B). Tools like Claude, ChatGPT, and Gumroad ARE allowed. Slide 2 MUST show a concrete map, artefact, or structural contrast—NEVER abstract philosophy or a text-only quote.

Return ONLY valid JSON:
- "slide2": {{"mode": "{door['slide2_mode']}", "setupLine": "THE SYSTEM:", "redHeadline": "ONE PRODUCT.", "nodes": [4 objects {{"step":"01","title":"SHORT CAPS","sub":"4-6 words","highlight":false}} last=true], "contrastLeft": {{"title":"OLD DEFAULT","items":["...","..."]}}, "contrastRight": {{"title":"THE SYSTEM","items":["...","..."]}}, "bottomTakeaway": "People don't pay for information. They pay to have what they didn't have."}}
- "slide3": {{"setupLine": "{artefact['setup_line']}", "redHeadline": "{artefact['red_headline']}", "cards": [3 objects {{"title":"...","body":"..."}}], "bottomNote": "{artefact['remainder_line']}"}}
- "slide4": {{"setupLine": "THEN BUILD IT IN", "redHeadline": "90 MINUTES", "steps": [4 objects {{"badge":"0-15","title":"1-2 words","sub":"5-8 words"}}], "bottomTakeaway": "Speed is the mechanism. Possession is what they pay for."}}
{s5_line}- "slideClose": {{"setupLine": "START WITH ONE.", "redHeadline": "MAKE IT PAY.", "bodyText": "2 short plain action sentences.", "ctaPill": "{inventory['cta_label']}", "subNote": "Save this. Send it to someone sitting on an idea."}}
- "captionHook": "1-2 short lines: Context Lean -> Contrarian Snapback + possession line."
- "captionQuestion": "1 crisp open-ended question (zero comment-token bait)."
- "firstComment": "Echo 'Full system in bio.' + 1 open question."
{fb}""".strip()

def format_structured_caption(data: dict, door: dict) -> str:
    hook = str(data.get("captionHook") or "People don't pay for information.\nThey pay to have what they didn't have.").strip()
    question = str(data.get("captionQuestion") or "What product have you been sitting on?").strip()
    if "?" not in question:
        question += "?"

    s2 = data.get("slide2") or {}
    if s2.get("mode") == "contrast" and s2.get("contrastRight"):
        map_lines = [f"→ {x}" for x in (s2["contrastRight"].get("items") or [])[:3]]
    else:
        map_lines = [f"→ {n.get('step', '')} {n.get('title', '').title()} — {n.get('sub', '')}" for n in (s2.get("nodes") or [])[:4]]

    s3_cards = (data.get("slide3") or {}).get("cards") or []
    s4_steps = (data.get("slide4") or {}).get("steps") or []
    inside_lines = [f"• {c.get('title', '')}" for c in s3_cards[:3]]
    if s4_steps:
        timeline = " → ".join(f"{st.get('title', '')} ({st.get('badge', '')})" for st in s4_steps[:4])
        inside_lines.append(f"• Build sprint: {timeline}")

    sections = [
        door["search_query"],
        hook,
        "The system:\n" + "\n".join(map_lines) if map_lines else "",
        "Inside this deck:\n" + "\n".join(inside_lines) if inside_lines else "",
        "Full system in bio.",
        question,
        " ".join(random.choice(HASHTAG_POOL)[:4]),
    ]
    return "\n\n".join(s for s in sections if s.strip())

def auto_repair_payload(data: dict, door: dict, inventory: dict, slide_count: int) -> dict:
    data.setdefault("slideClose", {})["ctaPill"] = inventory.get("cta_label", "FULL SYSTEM IN BIO")
    artefact = inventory["artefact_banks"][door["artefact_key"]]
    s3 = data.setdefault("slide3", {})
    if len(s3.get("cards") or []) < 3:
        s3.update({"setupLine": artefact["setup_line"], "redHeadline": artefact["red_headline"], "cards": artefact["cards"][:3], "bottomNote": artefact["remainder_line"]})
    if slide_count == 6:
        s5 = data.setdefault("slide5", {})
        s5.setdefault("setupLine", "ALREADY BUILT.")
        s5.setdefault("redHeadline", "ALREADY LIVE.")
        s5.setdefault("bottomNote", "Real products. Real shelf. No fake proof.")
        s5["products"] = inventory["products"]
    fc = str(data.get("firstComment") or "").strip()
    if not fc:
        fc = "Full system in bio. Which bottleneck hits you harder: picking the problem or shipping?"
    elif "?" not in fc:
        fc += " Which step are you building first?"
    data["firstComment"] = fc
    data["caption"] = format_structured_caption(data, door)
    return data

def validate_payload(data: dict, door: dict, slide_count: int) -> tuple[bool, list[str]]:
    errors = []
    if count_words(f"{door['setup_line']} {door['desire_asset']}") > 8:
        errors.append("Cover setup + desire exceeds 8-word Muse limit")
    req = ["slide2", "slide3", "slide4", "slideClose", "caption", "firstComment"] + (["slide5"] if slide_count == 6 else [])
    for k in req:
        if not data.get(k):
            errors.append(f"Missing '{k}'")
    s2 = data.get("slide2") or {}
    if len(s2.get("nodes") or []) < 3 and not (s2.get("contrastLeft") and s2.get("contrastRight")):
        errors.append("Slide 2 needs nodes or contrast blocks")
    if len((data.get("slide3") or {}).get("cards") or []) < 2:
        errors.append("Slide 3 needs >=2 artefact cards")
    if len((data.get("slide4") or {}).get("steps") or []) < 3:
        errors.append("Slide 4 needs >=3 steps")

    def walk(obj, loc="root"):
        if isinstance(obj, str):
            yield loc, obj
        elif isinstance(obj, dict):
            for k, v in obj.items():
                yield from walk(v, f"{loc}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                yield from walk(v, f"{loc}[{i}]")

    for loc, txt in walk(data):
        for pat, msg in BANNED_PATTERNS:
            if pat.search(txt):
                errors.append(f"{msg} at {loc}")
    return len(errors) == 0, errors

def generate_deck_content(door: dict, inventory: dict, slide_count: int) -> dict:
    def gemini_builder(model_name: str):
        return lambda: get_client().models.generate_content(model=model_name, contents=current_prompt).text

    def groq_builder(model_name: str):
        def execute():
            client = get_groq_client()
            msgs = [{"role": "system", "content": "Return ONLY valid JSON. No markdown."}, {"role": "user", "content": current_prompt}]
            try:
                r = client.chat.completions.create(model=model_name, messages=msgs, response_format={"type": "json_object"})
                c = (r.choices[0].message.content or "").strip()
                if c:
                    extract_json_object(c)
                    return c
            except Exception as exc:
                if "json_validate_failed" not in str(exc) and "400" not in str(exc) and not isinstance(exc, (ValueError, json.JSONDecodeError)):
                    raise
            r = client.chat.completions.create(model=model_name, messages=msgs)
            c = (r.choices[0].message.content or "").strip()
            extract_json_object(c)
            return c
        return execute

    last_errs: list[str] = []
    for attempt in range(1, 4):
        current_prompt = build_prompt(door, inventory, slide_count, last_errs or None)
        raw = call_with_fallback(gemini_api_func_builder=gemini_builder, groq_api_func_builder=groq_builder, model_chain=DEFAULT_HYBRID_CASCADE)
        repaired = auto_repair_payload(extract_json_object(raw), door, inventory, slide_count)
        ok, last_errs = validate_payload(repaired, door, slide_count)
        if ok:
            return {
                "door_id": door["id"], "scene_key": door["scene_key"], "accent": door.get("accent", "red"), "slide_count": slide_count,
                "brand_handle": inventory["brand_handle"],
                "cover": {"setupLine": door["setup_line"], "desireAsset": door["desire_asset"], "kickerText": door["kicker_text"], "pillText": door["pill_text"], "coverWordCount": count_words(f"{door['setup_line']} {door['desire_asset']}")},
                "content": repaired, "caption": repaired["caption"], "first_comment": repaired["firstComment"].strip(),
                "generated_at": now_aedt().isoformat(), "validation": {"passed": True, "attempts": attempt, "errors": []},
            }
        print(f"[VALIDATION] Attempt {attempt}/3 failed: {last_errs}")
    raise ValueError(f"Deck failed validation: {last_errs}")

def normalize_scene(raw_img: Path, out_img: Path) -> bool:
    if not shutil.which("ffmpeg"):
        shutil.copyfile(raw_img, out_img)
        return True
    vf = f"scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,crop={CANVAS_W}:{CANVAS_H},format=gray,eq=contrast=1.18:brightness=-0.05,format=rgb24"
    return subprocess.run(["ffmpeg", "-y", "-i", str(raw_img), "-vf", vf, "-frames:v", "1", str(out_img)], capture_output=True).returncode == 0 and out_img.exists()

def ensure_scene_image(scene_key: str, page, force_regen: bool = False) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    cached_path = ASSETS_DIR / f"{scene_key}.png"
    if cached_path.exists() and (force_regen or cached_path.stat().st_size < 45000):
        cached_path.unlink()
    if cached_path.exists():
        print(f"Using cached monochrome artwork: {cached_path.name}")
        return cached_path

    if genai_types is not None:
        client = get_client()
        raw_tmp = ASSETS_DIR / f"_{scene_key}_raw.png"
        prompt = SCENE_PROMPTS.get(scene_key, SCENE_PROMPTS["crowd_cube"])
        for model_name in IMAGE_GEN_MODELS:
            try:
                print(f"Generating bespoke monochrome artwork ({scene_key}) via {model_name}...")
                resp = client.models.generate_content(
                    model=model_name, contents=prompt,
                    config=genai_types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=genai_types.ImageConfig(aspect_ratio="4:5")),
                )
                for cand in getattr(resp, "candidates", []) or []:
                    for part in getattr(cand.content, "parts", []) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            raw_tmp.write_bytes(inline.data)
                            if normalize_scene(raw_tmp, cached_path):
                                raw_tmp.unlink(missing_ok=True)
                                return cached_path
            except Exception as exc:
                print(f"[SCENE GEN] {model_name} unavailable ({exc})")

        for img_model in IMAGEN_MODELS:
            try:
                print(f"Trying Imagen ({img_model}) for {scene_key}...")
                resp = client.models.generate_images(model=img_model, prompt=prompt, config=genai_types.GenerateImagesConfig(number_of_images=1, aspect_ratio="4:5"))
                imgs = getattr(resp, "generated_images", []) or []
                if imgs and getattr(imgs[0].image, "image_bytes", None):
                    raw_tmp.write_bytes(imgs[0].image.image_bytes)
                    if normalize_scene(raw_tmp, cached_path):
                        raw_tmp.unlink(missing_ok=True)
                        return cached_path
            except Exception as exc:
                print(f"[SCENE GEN] {img_model} unavailable ({exc})")
        raw_tmp.unlink(missing_ok=True)

    fallback_path = CAROUSEL_DIR / f"_fallback_{scene_key}.png"
    print(f"Rendering volumetric procedural monochrome scene for '{scene_key}'...")
    TEMPLATE_PATH.write_text(build_procedural_scene_html(scene_key), encoding="utf-8")
    page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="load")
    page.wait_for_timeout(80)
    page.screenshot(path=str(fallback_path), type="png")
    return fallback_path

def build_procedural_scene_html(scene_key: str) -> str:
    if scene_key == "timer_ring":
        extra = '<circle cx="540" cy="910" r="310" fill="none" stroke="rgba(255,255,255,0.34)" stroke-width="4" stroke-dasharray="3 14"/><circle cx="540" cy="910" r="248" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="1.5"/>'
    elif scene_key == "screen_wall":
        extra = '<g fill="rgba(255,255,255,0.05)" stroke="rgba(255,255,255,0.20)" stroke-width="1.8"><rect x="130" y="670" width="220" height="330" rx="8"/><rect x="430" y="640" width="220" height="360" rx="8"/><rect x="730" y="670" width="220" height="330" rx="8"/></g>'
    elif scene_key == "infinite_doors":
        extra = '<g fill="none" stroke="rgba(255,255,255,0.24)" stroke-width="2"><rect x="330" y="620" width="420" height="520"/><rect x="385" y="665" width="310" height="440" opacity="0.7"/><rect x="435" y="705" width="210" height="360" opacity="0.45"/></g>'
    else:
        extra = '<g fill="rgba(255,255,255,0.12)"><ellipse cx="260" cy="1180" rx="44" ry="52"/><ellipse cx="380" cy="1200" rx="40" ry="48"/><ellipse cx="700" cy="1200" rx="40" ry="48"/><ellipse cx="820" cy="1180" rx="44" ry="52"/></g><polygon points="540,795 595,826 595,888 540,919 485,888 485,826" fill="rgba(255,255,255,0.22)" stroke="#FFF" stroke-width="2.5"/><line x1="540" y1="795" x2="540" y2="857" stroke="#FFF" stroke-width="1.8"/><line x1="540" y1="857" x2="595" y2="826" stroke="#FFF" stroke-width="1.8"/><line x1="540" y1="857" x2="485" y2="826" stroke="#FFF" stroke-width="1.8"/>'

    svg = f"""<svg viewBox="0 0 1080 1350" width="1080" height="1350" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="aura" cx="50%" cy="66%" r="36%"><stop offset="0%" stop-color="#FFF" stop-opacity="0.38"/><stop offset="45%" stop-color="#B0B4BE" stop-opacity="0.10"/><stop offset="100%" stop-color="#050507" stop-opacity="0"/></radialGradient>
        <linearGradient id="beam" x1="50%" y1="35%" x2="50%" y2="100%"><stop offset="0%" stop-color="#FFF" stop-opacity="0.14"/><stop offset="100%" stop-color="#050507" stop-opacity="0"/></linearGradient>
      </defs>
      <rect width="1080" height="1350" fill="#050507"/><polygon points="540,460 180,1350 900,1350" fill="url(#beam)"/><rect width="1080" height="1350" fill="url(#aura)"/>
      {extra}
      <path d="M475 765 Q540 738 605 765 L635 1090 L445 1090 Z" fill="#08080A" stroke="rgba(255,255,255,0.34)" stroke-width="2"/>
      <path d="M518 756 L540 818 L562 756" fill="none" stroke="rgba(255,255,255,0.45)" stroke-width="2"/>
      <ellipse cx="540" cy="705" rx="25" ry="31" fill="#08080A" stroke="rgba(255,255,255,0.58)" stroke-width="2"/>
    </svg>"""
    return f"<!DOCTYPE html><html><body style='margin:0;background:#050507;overflow:hidden;'>{svg}</body></html>"

def base_css() -> str:
    return "@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=Playfair+Display:ital,wght@0,700;0,800;1,700;1,800&display=swap');*{box-sizing:border-box;margin:0;padding:0}:root{--fit-scale:1}html,body{width:1080px;height:1350px;overflow:hidden;font-family:'Inter',-apple-system,sans-serif;-webkit-font-smoothing:antialiased}"

def build_cover_html(deck: dict, scene_uri: str, transparent_mode: bool = False) -> str:
    c, th = deck["cover"], ACCENT_THEMES.get(deck.get("accent", "red"), ACCENT_THEMES["red"])
    bg_css = "background:transparent;" if transparent_mode else "background:#050507;"
    bg_layers = "" if transparent_mode else f'<div class="bg-scene" style="background-image:url(\'{scene_uri}\');"></div><div class="bg-vignette"></div>'
    css = f"""{base_css()}
html,body{{{bg_css}position:relative;color:#FFF}}
.bg-scene{{position:absolute;inset:0;background-size:cover;background-position:center bottom;filter:grayscale(100%) contrast(116%) brightness(92%);z-index:1}}
.bg-vignette{{position:absolute;inset:0;z-index:2;background:linear-gradient(180deg,rgba(5,5,7,0.98) 0%,rgba(5,5,7,0.92) 34%,rgba(5,5,7,0.34) 56%,rgba(5,5,7,0.22) 78%,rgba(5,5,7,0.88) 100%)}}
.cover-frame{{position:relative;z-index:3;width:1080px;height:1350px;padding:86px 56px 38px;display:flex;flex-direction:column;justify-content:space-between;align-items:center;text-align:center}}
.cover-stage{{width:100%;max-height:620px;display:flex;flex-direction:column;align-items:center;gap:calc(18px * var(--fit-scale))}}
.setup-chrome{{font-weight:800;font-size:calc(44px * var(--fit-scale));letter-spacing:0.22em;padding-left:0.22em;text-transform:uppercase;line-height:1.1;background:linear-gradient(180deg,#FFF 0%,#E5E7EB 55%,#9CA3AF 100%);-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 2px 10px rgba(255,255,255,0.18))}}
.desire-red{{font-family:'Playfair Display',Georgia,serif;font-weight:800;font-style:italic;font-size:calc(104px * var(--fit-scale));line-height:1.02;letter-spacing:-0.01em;padding:0 16px 0 8px;color:rgb({th['rgb']});text-shadow:0 0 32px rgba({th['rgb']},0.42),0 4px 16px rgba(0,0,0,0.85);max-width:960px;text-wrap:balance}}
.system-pill{{margin-top:calc(12px * var(--fit-scale));padding:13px 32px 13px calc(32px + 0.14em);border-radius:999px;border:1.8px solid rgba(255,255,255,0.72);background:rgba(8,8,12,0.58);font-weight:600;font-size:calc(26px * var(--fit-scale));letter-spacing:0.14em;color:#FFF;text-transform:uppercase}}
.cover-footer{{font-size:23px;color:rgba(190,195,205,0.85);padding-bottom:6px}}"""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><style>{css}</style></head>
<body>{bg_layers}<div class="cover-frame" id="slide-frame"><div class="cover-stage" id="body-stage">
<div class="setup-chrome">{html.escape(c['setupLine'].upper())}</div><div class="desire-red">{sanitize_html_lines(c['desireAsset'].upper())}</div><div class="system-pill">{html.escape(c['pillText'].upper())}</div>
</div><div class="cover-footer">{html.escape(deck['brand_handle'])}</div></div></body></html>"""

def build_cover_pulse_html(accent: str) -> str:
    th = ACCENT_THEMES.get(accent, ACCENT_THEMES["red"])
    glow = f'<div style="position:absolute;left:50%;top:64%;width:560px;height:560px;transform:translate(-50%,-50%);background:radial-gradient(circle,rgba(255,255,255,0.28) 0%,rgba({th["rgb"]},0.09) 44%,transparent 72%);filter:blur(16px);"></div>'
    return f'<!DOCTYPE html><html><body style="margin:0;width:1080px;height:1350px;background:transparent;position:relative;overflow:hidden;">{glow}</body></html>'

def build_interior_slide_html(deck: dict, idx: int, total: int, scene_uri: str) -> str:
    content, kicker, handle, is_close = deck["content"], html.escape(deck["cover"]["kickerText"].upper()), html.escape(deck["brand_handle"]), idx == total
    th = ACCENT_THEMES.get(deck.get("accent", "red"), ACCENT_THEMES["red"])

    if idx == 2:
        s = content["slide2"]
        setup, red_hl = html.escape(str(s.get("setupLine", "THE SYSTEM:")).upper()), sanitize_html_lines(str(s.get("redHeadline", "ONE PRODUCT.")).upper())
        if s.get("mode") == "contrast" and s.get("contrastLeft") and s.get("contrastRight"):
            l, r = s["contrastLeft"], s["contrastRight"]
            li = "".join(f"<div class='contrast-item muted'>{html.escape(str(x))}</div>" for x in l.get("items", [])[:4])
            ri = "".join(f"<div class='contrast-item'>{html.escape(str(x))}</div>" for x in r.get("items", [])[:4])
            body_html = f"<div class='contrast-grid'><div class='dark-card'><div class='card-title muted-head'>{html.escape(str(l.get('title','OLD DEFAULT')))}</div>{li}</div><div class='dark-card highlight-card'><div class='card-title red-head'>{html.escape(str(r.get('title','THE SYSTEM')))}</div>{ri}</div></div><div class='bottom-red-note'>{html.escape(str(s.get('bottomTakeaway','')))}</div>"
        else:
            nodes, blocks = s.get("nodes", [])[:4], []
            for i, n in enumerate(nodes):
                cls = "diagram-card highlight-card" if (bool(n.get("highlight")) or i == len(nodes) - 1) else "diagram-card"
                blocks.append(f"<div class='{cls}'><div class='diag-title'>{html.escape(str(n.get('step',f'0{i+1}')))} {html.escape(str(n.get('title','')).upper())}</div><div class='diag-sub'>{html.escape(str(n.get('sub','')))}</div></div>")
                if i < len(nodes) - 1:
                    blocks.append("<div class='diag-arrow'>&darr;</div>")
            body_html = f"<div class='diagram-stack'>{''.join(blocks)}</div><div class='bottom-red-note'>{html.escape(str(s.get('bottomTakeaway','')))}</div>"
    elif idx == 3:
        s = content["slide3"]
        setup, red_hl = html.escape(str(s.get("setupLine", "")).upper()), sanitize_html_lines(str(s.get("redHeadline", "")).upper())
        cards = "".join(f"<div class='dark-card artefact-card'><div class='artefact-title'>{html.escape(str(c.get('title','')))}</div><div class='artefact-body'>{html.escape(str(c.get('body','')))}</div></div>" for c in (s.get("cards") or [])[:3])
        body_html = f"<div class='cards-stack'>{cards}</div><div class='bottom-red-note'>{html.escape(str(s.get('bottomNote','')))}</div>"
    elif idx == 4:
        s = content["slide4"]
        setup, red_hl = html.escape(str(s.get("setupLine", "")).upper()), sanitize_html_lines(str(s.get("redHeadline", "")).upper())
        steps = "".join(f"<div class='timeline-row'><div class='step-badge'>{html.escape(str(st.get('badge','')))}</div><div class='step-copy'><div class='step-title'>{html.escape(str(st.get('title','')))}</div><div class='step-sub'>{html.escape(str(st.get('sub','')))}</div></div></div>" for st in (s.get("steps") or [])[:4])
        body_html = f"<div class='timeline-list'>{steps}</div><div class='bottom-red-note'>{html.escape(str(s.get('bottomTakeaway','')))}</div>"
    elif idx == 5 and not is_close:
        s = content["slide5"]
        setup, red_hl = html.escape(str(s.get("setupLine", "ALREADY BUILT.")).upper()), sanitize_html_lines(str(s.get("redHeadline", "ALREADY LIVE.")).upper())
        prods = s.get("products") or []
        grid = "".join(f"<div class='shelf-card'>{html.escape(str(p.get('name','')))}</div>" for p in [x for x in prods if not x.get("flagship")][:6])
        fl = [x for x in prods if x.get("flagship")]
        f_html = f"<div class='shelf-flagship'>{html.escape(str(fl[0].get('name','')))}</div>" if fl else ""
        body_html = f"<div class='shelf-grid'>{grid}</div>{f_html}<div class='bottom-red-note'>{html.escape(str(s.get('bottomNote','Real products. Real shelf. No fake proof.')))}</div>"
    else:
        s = content["slideClose"]
        setup, red_hl = html.escape(str(s.get("setupLine", "START WITH ONE.")).upper()), sanitize_html_lines(str(s.get("redHeadline", "MAKE IT PAY.")).upper())
        body_html = f"<div class='close-body'>{sanitize_html_lines(str(s.get('bodyText','')))}</div><div class='close-pill-wrap'><div class='close-pill'>{html.escape(str(s.get('ctaPill','FULL SYSTEM IN BIO')).upper())}</div></div><div class='close-sub'>{html.escape(str(s.get('subNote','Save this. Send it to someone sitting on an idea.')))}</div>"

    op = "0.42" if is_close or idx in (2, 4, 5) else "0.24"
    css = f"""{base_css()}
html,body{{background:#060608;color:#FFF;position:relative}}
.ambient-red{{position:absolute;inset:0;z-index:1;background:radial-gradient(ellipse 90% 34% at 50% 0%,rgba({th['rgb']},0.16) 0%,transparent 70%)}}
.bottom-scene{{position:absolute;left:0;right:0;bottom:0;height:520px;z-index:1;background-size:cover;background-position:center bottom;filter:grayscale(100%) contrast(115%) brightness(65%);opacity:{op};-webkit-mask-image:linear-gradient(180deg,transparent 0%,rgba(0,0,0,0.9) 55%,#000 100%);mask-image:linear-gradient(180deg,transparent 0%,rgba(0,0,0,0.9) 55%,#000 100%)}}
.slide-frame{{position:relative;z-index:3;width:1080px;height:1350px;padding:58px 72px 36px;display:flex;flex-direction:column;justify-content:space-between}}
.top-bar{{display:flex;justify-content:space-between;align-items:center;flex-shrink:0}}
.kicker-red{{font-size:21px;font-weight:600;color:rgb({th['kicker']});letter-spacing:0.04em;text-transform:uppercase}}
.page-counter{{font-size:21px;font-weight:500;color:rgb(170,175,185)}}
.content-stage{{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:flex-start;padding-top:calc(44px * var(--fit-scale));gap:calc(28px * var(--fit-scale))}}
.header-block{{display:flex;flex-direction:column;gap:6px;flex-shrink:0}}
.setup-white{{font-size:calc(40px * var(--fit-scale));font-weight:800;line-height:1.15;letter-spacing:0.02em;color:#FFF;text-transform:uppercase}}
.headline-red{{font-family:'Playfair Display',Georgia,serif;font-weight:800;font-style:italic;font-size:calc(86px * var(--fit-scale));line-height:1.02;color:rgb({th['rgb']});text-shadow:0 0 26px rgba({th['rgb']},0.28)}}
.diagram-stack{{display:flex;flex-direction:column;align-items:center;gap:calc(8px * var(--fit-scale));width:100%}}
.diagram-card,.dark-card{{width:100%;background:rgba(14,15,20,0.88);border:1.5px solid rgba(255,255,255,0.20);border-radius:14px;padding:calc(22px * var(--fit-scale)) calc(26px * var(--fit-scale));display:flex;flex-direction:column;gap:8px}}
.highlight-card{{border-color:rgb({th['border']})!important;box-shadow:0 0 24px rgba({th['rgb']},0.16)}}
.diag-title{{font-size:calc(30px * var(--fit-scale));font-weight:700;color:#FFF}}.highlight-card .diag-title{{color:rgb({th['kicker']})}}
.diag-sub{{font-size:calc(25px * var(--fit-scale));color:rgb(195,200,210)}}.diag-arrow{{font-size:calc(28px * var(--fit-scale));font-weight:800;color:rgb({th['border']});line-height:0.95}}
.contrast-grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px;width:100%}}
.card-title{{font-size:calc(26px * var(--fit-scale));font-weight:700;letter-spacing:0.04em;text-transform:uppercase}}.muted-head{{color:rgb(170,175,185)}}.red-head{{color:rgb({th['kicker']})}}
.contrast-item{{font-size:calc(28px * var(--fit-scale));line-height:1.38;color:rgb(232,236,242)}}.contrast-item.muted{{color:rgb(170,175,185)}}
.cards-stack{{display:flex;flex-direction:column;gap:calc(18px * var(--fit-scale));width:100%}}
.artefact-title{{font-size:calc(30px * var(--fit-scale));font-weight:700;color:#FFF}}.artefact-body{{font-size:calc(26px * var(--fit-scale));line-height:1.42;color:rgb(210,215,224);font-style:italic}}
.timeline-list{{display:flex;flex-direction:column;gap:calc(28px * var(--fit-scale));margin-top:8px}}.timeline-row{{display:flex;align-items:flex-start;gap:22px}}
.step-badge{{min-width:64px;height:64px;border-radius:999px;border:2px solid rgb({th['border']});background:rgba({th['rgb']},0.08);display:flex;align-items:center;justify-content:center;font-size:calc(19px * var(--fit-scale));font-weight:700;color:rgb({th['kicker']});flex-shrink:0}}
.step-copy{{display:flex;flex-direction:column;gap:6px}}.step-title{{font-size:calc(38px * var(--fit-scale));font-weight:700;color:#FFF;line-height:1.15}}.step-sub{{font-size:calc(31px * var(--fit-scale));color:rgb(205,210,220);line-height:1.38}}
.shelf-grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px;width:100%}}.shelf-card{{background:rgba(14,15,20,0.88);border:1.5px solid rgba(255,255,255,0.22);border-radius:14px;padding:calc(24px * var(--fit-scale));font-size:calc(28px * var(--fit-scale));font-weight:600;line-height:1.28;color:#FFF;display:flex;align-items:center}}
.shelf-flagship{{align-self:center;width:54%;text-align:center;background:rgba(24,10,12,0.90);border:1.8px solid rgb({th['border']});border-radius:14px;padding:calc(26px * var(--fit-scale)) 28px;font-size:calc(29px * var(--fit-scale));font-weight:700;color:rgb({th['kicker']})}}
.bottom-red-note{{font-size:calc(29px * var(--fit-scale));font-weight:500;line-height:1.4;color:rgb({th['kicker']});margin-top:4px}}
.close-body{{font-size:calc(36px * var(--fit-scale));line-height:1.45;color:rgb(225,230,238);max-width:936px;margin-top:10px}}
.close-pill-wrap{{display:flex;justify-content:center;width:100%;margin:22px 0 8px}}.close-pill{{padding:20px 48px;border-radius:999px;border:2px solid rgba(255,255,255,0.85);background:rgba(12,12,16,0.72);font-size:calc(28px * var(--fit-scale));font-weight:600;letter-spacing:0.08em;color:#FFF;text-transform:uppercase}}
.close-sub{{font-size:calc(27px * var(--fit-scale));color:rgb(200,206,216);line-height:1.4}}.slide-footer{{text-align:center;font-size:23px;color:rgba(175,180,190,0.85);flex-shrink:0;padding-top:10px}}"""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><style>{css}</style></head>
<body><div class="ambient-red"></div><div class="bottom-scene" style="background-image:url('{scene_uri}');"></div>
<div class="slide-frame" id="slide-frame"><div class="top-bar"><div class="kicker-red">{kicker}</div><div class="page-counter">{idx} / {total}</div></div>
<div class="content-stage" id="body-stage"><div class="header-block"><div class="setup-white">{setup}</div><div class="headline-red">{red_hl}</div></div>{body_html}</div>
<div class="slide-footer">{handle}</div></div></body></html>"""

def autofit_and_check_overflow(page) -> dict:
    js = """()=>{const f=document.getElementById('slide-frame'),s=document.getElementById('body-stage');if(!f||!s)return{ok:true,overflow:false,overlap:false};
    const o=document.documentElement.scrollHeight>1350||document.documentElement.scrollWidth>1080||f.scrollHeight>f.clientHeight+2||s.scrollHeight>s.clientHeight+2;
    let ov=false;const ch=Array.from(s.children);for(let i=0;i<ch.length-1;i++){if(ch[i].getBoundingClientRect().bottom>ch[i+1].getBoundingClientRect().top+2){ov=true;break;}}
    return{ok:!o&&!ov,overflow:o,overlap:ov};}"""
    res, used = {"ok": False, "overflow": True, "overlap": False}, 1.0
    for sc in (1.0, 0.94, 0.88, 0.82, 0.76, 0.70):
        used = sc
        page.evaluate(f"document.documentElement.style.setProperty('--fit-scale','{sc}');")
        page.wait_for_timeout(40)
        res = page.evaluate(js)
        if res["ok"]:
            break
    return {"passed": bool(res["ok"]), "overflow": bool(res["overflow"]), "overlap": bool(res["overlap"]), "fit_scale": used}

def render_animated_cover_mp4(scene_path: Path, typo_path: Path, pulse_path: Path, out_mp4: Path) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    fc = (
        f"[0:v]scale={CANVAS_W}:{CANVAS_H},format=rgb24,eq=brightness='0.03*sin(2*PI*t/2)+0.014*sin(2*PI*t/0.5)':contrast='1+0.06*sin(2*PI*t/4)':eval=frame[bg];"
        f"[1:v]scale={CANVAS_W}:{CANVAS_H},format=rgba[pulse];"
        f"[bg][pulse]overlay=x=0:y='18*sin(2*PI*t/4)':shortest=1[lit];"
        f"[2:v]scale={CANVAS_W}:{CANVAS_H},format=rgba[typo];"
        f"[lit][typo]overlay=0:0:shortest=1,format=yuv420p[out]"
    )
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(scene_path),
        "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(pulse_path),
        "-loop", "1", "-framerate", str(LOOP_FPS), "-t", str(LOOP_SECONDS), "-i", str(typo_path),
        "-filter_complex", fc, "-map", "[out]", "-r", str(LOOP_FPS), "-t", str(LOOP_SECONDS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[ERROR] ffmpeg failed: {res.stderr[-300:]}")
        return False
    print(f"Exported animated 4s cover loop: {out_mp4.name}")
    return True

def render_carousel(deck: dict, force_regen_bg: bool = False, skip_video: bool = False) -> dict:
    CAROUSEL_DIR.mkdir(parents=True, exist_ok=True)
    for old in list(CAROUSEL_DIR.glob("output-slide-*.png")) + list(CAROUSEL_DIR.glob("output-slide-*.mp4")) + list(CAROUSEL_DIR.glob("_fallback_*.png")):
        old.unlink()

    total, scene_key, qa_logs = int(deck["slide_count"]), deck["scene_key"], []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox"])
        page = browser.new_page(viewport={"width": CANVAS_W, "height": CANVAS_H})
        scene_path = ensure_scene_image(scene_key, page, force_regen=force_regen_bg)
        scene_uri = scene_path.resolve().as_uri()

        TEMPLATE_PATH.write_text(build_cover_html(deck, scene_uri, transparent_mode=False), encoding="utf-8")
        page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(120)
        qa1 = autofit_and_check_overflow(page)
        qa1["slide"] = 1
        qa_logs.append(qa1)
        page.screenshot(path=str(CAROUSEL_DIR / "output-slide-1.png"), type="png")

        slide1_mp4, video_ok = CAROUSEL_DIR / "output-slide-1.mp4", False
        if not skip_video:
            typo_tmp, pulse_tmp = CAROUSEL_DIR / "_cover_typo_overlay.png", CAROUSEL_DIR / "_cover_pulse_layer.png"
            TEMPLATE_PATH.write_text(build_cover_html(deck, scene_uri, transparent_mode=True), encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.evaluate(f"document.documentElement.style.setProperty('--fit-scale','{qa1['fit_scale']}');")
            page.wait_for_timeout(80)
            page.screenshot(path=str(typo_tmp), type="png", omit_background=True)
            TEMPLATE_PATH.write_text(build_cover_pulse_html(deck.get("accent", "red")), encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="load")
            page.wait_for_timeout(40)
            page.screenshot(path=str(pulse_tmp), type="png", omit_background=True)
            video_ok = render_animated_cover_mp4(scene_path, typo_tmp, pulse_tmp, slide1_mp4)
            typo_tmp.unlink(missing_ok=True)
            pulse_tmp.unlink(missing_ok=True)

        for idx in range(2, total + 1):
            TEMPLATE_PATH.write_text(build_interior_slide_html(deck, idx, total, scene_uri), encoding="utf-8")
            page.goto(TEMPLATE_PATH.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(120)
            qa = autofit_and_check_overflow(page)
            qa["slide"] = idx
            qa_logs.append(qa)
            page.screenshot(path=str(CAROUSEL_DIR / f"output-slide-{idx}.png"), type="png")
            print(f"Saved output-slide-{idx}.png (fit_scale={qa['fit_scale']}, passed={qa['passed']})")

        browser.close()

    deck["render_qa"] = qa_logs
    deck["assets"] = {"cover_mp4": slide1_mp4.name if video_ok else None, "slides": [(slide1_mp4.name if (i == 1 and video_ok) else f"output-slide-{i}.png") for i in range(1, total + 1)]}
    METADATA_PATH.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Rendered {total} slides and wrote {METADATA_PATH.name}.")
    return deck

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Faceless Luxury Editorial Carousel Engine")
    parser.add_argument("--door", default=None)
    parser.add_argument("--slides", type=int, choices=[5, 6], default=6)
    parser.add_argument("--regen-bg", action="store_true")
    parser.add_argument("--skip-video", action="store_true")
    args = parser.parse_args()

    inv, hist = load_inventory(), load_history()
    door = pick_next_door(inv, hist, force_door=args.door)
    print(f"Selected door '{door['id']}' (scene={door['scene_key']}, slides={args.slides})")
    deck = generate_deck_content(door, inv, slide_count=args.slides)
    render_carousel(deck, force_regen_bg=args.regen_bg, skip_video=args.skip_video)
    save_history({"door_id": door["id"], "scene_key": door["scene_key"], "desire_asset": door["kicker_text"], "slide_count": args.slides, "timestamp": deck["generated_at"]}, hist)

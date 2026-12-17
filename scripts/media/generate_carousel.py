import html
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright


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
TEMPLATE_PATH = CAROUSEL_DIR / "template.html"
METADATA_PATH = CAROUSEL_DIR / "carousel_metadata.json"
HISTORY_PATH = CAROUSEL_DIR / "carousel_history.json"

BACKGROUND_POOL = [
    "https://images.unsplash.com/photo-1518458028785-8fbcd101ebb9?q=80&w=1080&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1513694203232-719a280e022f?q=80&w=1080&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?q=80&w=1080&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1507652313519-d4e9174996dd?q=80&w=1080&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?q=80&w=1080&auto=format&fit=crop",
]

TOPIC_MATRIX = [
    {
        "id": "salary-ceiling-trap",
        "pillar": "WEALTH & OWNERSHIP",
        "archetype": "Loss Aversion",
        "angle": "Why trading all your best morning hours for a capped paycheck leaves zero assets you own—and how 90 morning minutes flips the math.",
    },
    {
        "id": "unpaid-expertise-bleed",
        "pillar": "WEALTH & OWNERSHIP",
        "archetype": "Loss Aversion",
        "angle": "You already solve problems people pay to fix; giving shortcuts away free while waiting to feel qualified costs years of side income.",
    },
    {
        "id": "morning-focus-theft",
        "pillar": "GETTING AHEAD",
        "archetype": "Loss Aversion",
        "angle": "Giving your sharpest morning hours to inboxes and feeds guarantees exhausted afternoons and zero personal assets built.",
    },
    {
        "id": "eighty-percent-graveyard",
        "pillar": "EXECUTION & SHIPPING",
        "archetype": "Loss Aversion",
        "angle": "An 80%-finished product or goal earns $0 and steals months of focus. Perfectionism at the finish line is fear in a suit.",
    },
    {
        "id": "credentials-vs-proof",
        "pillar": "STATUS & AUTHORITY",
        "archetype": "Industry Lie",
        "angle": "Extra certificates and courses prove compliance; shipped public proof commands instant trust, status, and income.",
    },
    {
        "id": "zero-follower-income",
        "pillar": "WEALTH & OWNERSHIP",
        "archetype": "Industry Lie",
        "angle": "You don't need 10,000 followers to earn independent income—buyers searching for a real fix only care if your solution works.",
    },
    {
        "id": "motivation-myth",
        "pillar": "SELF-RESPECT",
        "archetype": "Industry Lie",
        "angle": "Motivation gives 3-day bursts followed by 2 weeks of guilt. Unbreakable self-trust comes from one non-negotiable daily rule.",
    },
    {
        "id": "six-week-launch-lie",
        "pillar": "EXECUTION & SHIPPING",
        "archetype": "Industry Lie",
        "angle": "Complex 6-week launch calendars exist to sell expensive coaching. Solo operators validate real demand in one 90-minute sprint.",
    },
    {
        "id": "quiet-proof-vs-loud-talk",
        "pillar": "STATUS & AUTHORITY",
        "archetype": "Asymmetric Contrast",
        "angle": "Announcing big goals gives cheap applause now and quiet embarrassment later. Quiet daily shipping builds real authority.",
    },
    {
        "id": "owned-asset-vs-overtime",
        "pillar": "WEALTH & OWNERSHIP",
        "archetype": "Asymmetric Contrast",
        "angle": "Grinding 60 hours a week hits a physical wall; one useful digital asset packaged once works every hour you don't.",
    },
    {
        "id": "zero-overhead-vs-bloat",
        "pillar": "WEALTH & OWNERSHIP",
        "archetype": "Asymmetric Contrast",
        "angle": "Paying monthly software rent before making $1 puts you in the red. Zero-overhead execution makes sale #1 pure upside.",
    },
    {
        "id": "ninety-day-135-hours",
        "pillar": "GETTING AHEAD",
        "archetype": "Asymmetric Contrast",
        "angle": "90 focused minutes every morning for 90 days = 135 hours of deep asset building—more than most distracted adults do in 3 years.",
    },
    {
        "id": "busywork-comfort-trap",
        "pillar": "GETTING AHEAD",
        "archetype": "Diagnostic Callout",
        "angle": "Feeling exhausted for 10 hours a day while moving zero personal needles means low-risk busywork replaced real leverage.",
    },
    {
        "id": "consumption-dopamine-loop",
        "pillar": "SELF-RESPECT",
        "archetype": "Diagnostic Callout",
        "angle": "Bingeing podcasts, threads, and self-improvement videos mimics progress with zero risk. Freeze consumption and ship for 90 minutes.",
    },
    {
        "id": "fifteen-min-fragmentation",
        "pillar": "DEEP FOCUS",
        "archetype": "Diagnostic Callout",
        "angle": "Checking feeds every 15 minutes destroys working memory for 20 minutes after. High-value output lives past minute 30 of sealed focus.",
    },
    {
        "id": "workspace-switching-avoidance",
        "pillar": "EXECUTION & SHIPPING",
        "archetype": "Diagnostic Callout",
        "angle": "Rebuilding Notion, apps, or planners twice a month feels disciplined while hiding fear of publishing real work.",
    },
    {
        "id": "binary-kept-promises",
        "pillar": "SELF-RESPECT",
        "archetype": "Binary Ultimatum",
        "angle": "Every morning you bargain out of your standard teaches your brain your word is optional. Make one 90-min block strictly binary: pass or 0.",
    },
    {
        "id": "ninety-min-ship-or-kill",
        "pillar": "EXECUTION & SHIPPING",
        "archetype": "Binary Ultimatum",
        "angle": "Half-finished ideas charge mental rent every day. Put your best draft on a 90-minute clock: go live today or archive it permanently.",
    },
]

HASHTAG_POOL = [
    ["#DeepWork", "#PersonalLeverage", "#DigitalAssets", "#SelfMastery", "#Execution"],
    ["#WealthBuilding", "#SoloOperator", "#FocusProtocol", "#HighAgency", "#Discipline"],
    ["#BuildInPublic", "#OnePersonBusiness", "#MentalClarity", "#AssetOwnership", "#90MinuteRule"],
    ["#ProductivityMindset", "#FinancialFreedom", "#DigitalProducts", "#NoExcuses", "#CompoundDaily"],
]

CAROUSEL_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700;800&family=Inter:wght@400;500;600;700&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  width: 1080px;
  height: 1350px;
  background: #000000;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  position: relative;
  overflow: hidden;
  font-family: 'Inter', sans-serif;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
.bg-image {
  position: absolute;
  inset: 0;
  background-size: cover;
  background-position: center;
  filter: grayscale(100%) contrast(125%) brightness(38%);
  z-index: 1;
}
.bg-overlay {
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at center, rgba(10, 10, 12, 0.35) 0%, rgba(5, 5, 7, 0.92) 100%);
  z-index: 2;
}
.content-wrapper {
  position: relative;
  z-index: 3;
  width: 88%;
  max-width: 940px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 0 36px;
}
.top-meta {
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 0.98rem;
  letter-spacing: 0.28em;
  text-transform: uppercase;
  color: rgba(255, 255, 255, 0.58);
  margin-bottom: 42px;
  font-weight: 600;
}
.kicker-pill {
  font-size: 0.92rem;
  font-weight: 700;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: #38bdf8;
  border: 1px solid rgba(56, 189, 248, 0.45);
  background: rgba(56, 189, 248, 0.10);
  padding: 8px 18px;
  border-radius: 999px;
  margin-bottom: 34px;
}
.hook-main {
  font-family: 'Playfair Display', serif;
  font-weight: 700;
  font-size: clamp(2.85rem, 4.4vw, 4.35rem);
  line-height: 1.09;
  text-transform: uppercase;
  color: #ffffff;
  letter-spacing: -0.015em;
  text-shadow: 0 4px 28px rgba(0, 0, 0, 0.92);
  margin-bottom: 36px;
  word-break: break-word;
  overflow-wrap: break-word;
}
.hook-main.body-slide {
  font-size: clamp(2.45rem, 3.8vw, 3.6rem);
  margin-bottom: 32px;
}
.hook-sub {
  font-family: 'Inter', sans-serif;
  font-size: 1.55rem;
  font-weight: 500;
  line-height: 1.48;
  color: rgba(244, 244, 246, 0.88);
  text-shadow: 0 2px 14px rgba(0, 0, 0, 0.92);
  max-width: 820px;
  word-break: break-word;
  overflow-wrap: break-word;
}
.hook-sub.cover-sub {
  font-size: 1.15rem;
  font-weight: 600;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: rgba(255, 255, 255, 0.82);
}
.cta-box {
  margin-top: 14px;
  padding: 18px 34px;
  border-radius: 10px;
  background: #38bdf8;
  color: #05070a;
  font-family: 'Inter', sans-serif;
  font-size: 1.25rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.swipe-cue {
  margin-top: 48px;
  font-size: 0.92rem;
  letter-spacing: 0.26em;
  text-transform: uppercase;
  color: #34d399;
  font-weight: 700;
}
""".strip()


def load_history() -> list[str]:
    if not HISTORY_PATH.exists():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception:
        pass
    return []


def save_history(topic_id: str, history: list[str]) -> None:
    updated = (history + [topic_id])[-15:]
    HISTORY_PATH.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")


def pick_next_topic() -> tuple[dict, list[str]]:
    history = load_history()
    recent = set(history[-10:])
    available = [t for t in TOPIC_MATRIX if t["id"] not in recent]
    if not available:
        available = TOPIC_MATRIX
    return random.choice(available), history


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


def sanitize_main_text(text: str) -> str:
    normalized = re.sub(r"<br\s*/?>", "[[BR]]", text or "", flags=re.IGNORECASE)
    escaped = html.escape(normalized, quote=False)
    return escaped.replace("[[BR]]", "<br>")


def generate_carousel_deck(selected_topic: dict) -> dict:
    """Generates a 6-slide high-retention carousel deck + natural sentence-case caption."""
    prompt = f"""
You are a sharp, plain-spoken writer crafting a 6-slide Instagram carousel that earns high swipe-through rate, saves, and profile clicks.

ASSIGNED TOPIC:
- Pillar: {selected_topic['pillar']}
- Hook Archetype: {selected_topic['archetype']}
- Core Angle: {selected_topic['angle']}

STRICT STYLE RULES:
- Write in plain, sharp, human language about money, status, getting ahead, time, focus, and self-respect.
- NEVER use AI/corporate buzzwords like "systemic leverage", "operational blind spots", "autonomous pipeline", "synergy", or "game-changer".
- NEVER put raw URLs anywhere in the caption or firstComment. Route people to "link in bio" instead.
- Slides: mainText uses 2-3 short stacked ALL-CAPS lines with <br>. Slides 2-5 subText uses natural sentence case (12-22 words of concrete insight).

CAPTION RULES (CRITICAL — READ CAREFULLY):
- Write the ENTIRE caption in natural sentence case (NEVER ALL-CAPS, NEVER broken fragments).
- Follow this exact 4-part structure separated by blank lines:
  1) Line 1: One punchy sentence under 90 characters that sparks curiosity before the "...more" cutoff.
  2) 2-3 short, complete, grammatical sentences unpacking why this matters in real life.
  3) Closing line: "Save this for tomorrow morning — free 90-Minute Diagnostic at the link in bio."
- Do NOT include hashtags (we append rotated hashtags separately).

SLIDE ARCHITECTURE (EXACTLY 6 SLIDES, numbered 1 to 6):
- Slide 1 (Cover Hook): <=10-word hook hitting the human tension + 4-6 word teaser subText.
- Slide 2 (The Hidden Cost): What staying stuck in the old habit costs over months/years.
- Slide 3 (The Contrarian Shift): Why conventional advice fails and what actually works.
- Slide 4 (Tactical Rule #1): Concrete behavior or contrast with real numbers (90 minutes, 30 days, $0 cost).
- Slide 5 (Saveable Rule #2): A crisp principle worth bookmarking.
- Slide 6 (Value Bridge CTA): Guide them to the free 90-Minute Execution Diagnostic at the Link in Bio + save reminder.

Return ONLY valid JSON matching this exact tone and schema:
{{
  "slides": [
    {{"slideNumber": 1, "kicker": "{selected_topic['pillar']}", "mainText": "SHORT HOOK<br>LINE TWO<br>LINE THREE", "subText": "4 TO 6 WORD TEASER"}},
    {{"slideNumber": 2, "kicker": "01 // THE COST", "mainText": "...", "subText": "..."}},
    {{"slideNumber": 3, "kicker": "02 // THE SHIFT", "mainText": "...", "subText": "..."}},
    {{"slideNumber": 4, "kicker": "03 // THE PROTOCOL", "mainText": "...", "subText": "..."}},
    {{"slideNumber": 5, "kicker": "04 // SAVE THIS RULE", "mainText": "...", "subText": "..."}},
    {{"slideNumber": 6, "kicker": "NEXT STEP", "mainText": "TAKE THE FREE<br>90-MINUTE<br>DIAGNOSTIC", "subText": "Find your #1 execution bottleneck in 60 seconds and deploy the fix.", "ctaLabel": "LINK IN BIO • SAVE THIS POST"}}
  ],
  "caption": "Most people work hard all week and still own zero assets by Friday.\\n\\nWhen 100% of your best morning focus goes to someone else's priorities, you stay permanently dependent on one paycheck. Protecting just 90 minutes before the noise starts gives you 135 hours of real asset-building every quarter.\\n\\nSave this for tomorrow morning — free 90-Minute Diagnostic at the link in bio.",
  "firstComment": "What is the #1 distraction stealing your first 90 minutes each morning?"
}}
""".strip()

    def gemini_builder(model_name: str):
        def execute():
            client = get_client()
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            return response.text
        return execute

    def groq_builder(model_name: str):
        def execute():
            client = get_groq_client()
            messages = [
                {
                    "role": "system",
                    "content": "You are a JSON API. Return ONLY one valid JSON object with no markdown fences or extra commentary.",
                },
                {"role": "user", "content": prompt},
            ]

            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    response_format={"type": "json_object"},
                )
                content = (response.choices[0].message.content or "").strip()
                if content:
                    extract_json_object(content)
                    return content
            except Exception as exc:
                err_str = str(exc)
                if "json_validate_failed" not in err_str and "400" not in err_str and not isinstance(exc, (ValueError, json.JSONDecodeError)):
                    raise
                print(f"[GROQ] Strict json_object failed on {model_name}; retrying without strict mode...")

            # Retry same model without strict json_object validation
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                )
                content = (response.choices[0].message.content or "").strip()
                if content:
                    extract_json_object(content)
                    return content
            except Exception as exc2:
                err_str2 = str(exc2)
                if "json_validate_failed" not in err_str2 and "400" not in err_str2 and not isinstance(exc2, (ValueError, json.JSONDecodeError)):
                    raise
                print(f"[GROQ] {model_name} failed without strict mode; falling back to llama-3.3-70b-versatile...")

            fallback_model = "llama-3.3-70b-versatile" if model_name != "llama-3.3-70b-versatile" else "openai/gpt-oss-120b"
            response = client.chat.completions.create(
                model=fallback_model,
                messages=messages,
                response_format={"type": "json_object"},
            )
            return response.choices[0].message.content or ""
        return execute

    raw_response = call_with_fallback(
        gemini_api_func_builder=gemini_builder,
        groq_api_func_builder=groq_builder,
        model_chain=DEFAULT_HYBRID_CASCADE,
    )

    data = extract_json_object(raw_response)
    raw_slides = data.get("slides", [])
    if len(raw_slides) < 4:
        raise ValueError(f"Expected 6 slides, got {len(raw_slides)}")

    sorted_slides = sorted(raw_slides, key=lambda x: int(x.get("slideNumber", 1)))[:6]
    tags = random.choice(HASHTAG_POOL)
    caption_body = (data.get("caption") or "").strip()
    if not caption_body:
        caption_body = (
            f"{selected_topic['angle']}\n\n"
            "Save this for tomorrow morning — free 90-Minute Diagnostic at the link in bio."
        )
    full_caption = f"{caption_body}\n\n{' '.join(tags)}"

    first_comment = (data.get("firstComment") or "").strip()
    if not first_comment:
        first_comment = "Which slide hit closest to where you're stalling right now?"

    return {
        "topic_id": selected_topic["id"],
        "pillar": selected_topic["pillar"],
        "archetype": selected_topic["archetype"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "slides": sorted_slides,
        "caption": full_caption,
        "first_comment": first_comment,
    }


def render_carousel(deck: dict):
    """Renders all slides to PNG using 1 cohesive background image per deck."""
    CAROUSEL_DIR.mkdir(parents=True, exist_ok=True)

    for old_png in CAROUSEL_DIR.glob("output-slide-*.png"):
        old_png.unlink()

    slides = deck["slides"]
    total = len(slides)
    raw_bg_url = random.choice(BACKGROUND_POOL)
    selected_bg_url = f"{raw_bg_url}&cb={int(time.time())}"

    print(f"Launching headless Playwright browser for {total} slides (topic: {deck['topic_id']})...")
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox"])
        page = browser.new_page(viewport={"width": 1080, "height": 1350})

        for index, slide in enumerate(slides, start=1):
            is_cover = index == 1
            is_cta = index == total

            kicker = html.escape(str(slide.get("kicker") or deck["pillar"]).upper())
            main_html = sanitize_main_text(str(slide.get("mainText") or ""))
            sub_html = html.escape(str(slide.get("subText") or ""))
            cta_label = html.escape(str(slide.get("ctaLabel") or "LINK IN BIO • SAVE THIS POST"))

            main_cls = "hook-main" if is_cover else "hook-main body-slide"
            sub_cls = "hook-sub cover-sub" if is_cover else "hook-sub"

            extra_bottom = ""
            if is_cover:
                extra_bottom = '<div class="swipe-cue">SWIPE FOR THE BREAKDOWN &rarr;</div>'
            elif is_cta:
                extra_bottom = f'<div class="cta-box">{cta_label}</div>'

            embedded_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Editorial IG Carousel Studio - Slide {index}</title>
  <style>
{CAROUSEL_CSS}
  </style>
</head>
<body>
  <div class="bg-image" style="background-image: url('{selected_bg_url}');"></div>
  <div class="bg-overlay"></div>
  <div class="content-wrapper">
    <div class="top-meta">@FMMEDIAENTERPRISES &bull; {index}/{total}</div>
    <div class="kicker-pill">{kicker}</div>
    <div class="{main_cls}">{main_html}</div>
    <div class="{sub_cls}">{sub_html}</div>
    {extra_bottom}
  </div>
</body>
</html>"""

            TEMPLATE_PATH.write_text(embedded_template, encoding="utf-8")
            file_url = f"file://{TEMPLATE_PATH.resolve()}"
            page.goto(file_url, wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(200)

            output_path = CAROUSEL_DIR / f"output-slide-{index}.png"
            page.screenshot(path=str(output_path), type="png")
            print(f"Saved {output_path.name}")

        browser.close()

    METADATA_PATH.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Rendered {total} cohesive slides and wrote {METADATA_PATH.name}.")


if __name__ == "__main__":
    print("Initializing Upgraded Evergreen Carousel Engine...")
    topic, history = pick_next_topic()
    print(f"Selected topic '{topic['id']}' ({topic['pillar']} | {topic['archetype']})")
    deck_payload = generate_carousel_deck(topic)
    render_carousel(deck_payload)
    save_history(topic["id"], history)

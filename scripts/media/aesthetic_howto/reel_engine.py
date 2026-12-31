#!/usr/bin/env python3
"""
Standalone Aesthetic How-To Instagram Reels Engine & Publisher
Location: scripts/media/aesthetic_howto/reel_engine.py

Design & Constraints:
- Completely isolated from scripts/media/generate_reel.py and publish_reel.py.
- Uses scripts/core/llm_router.py (Gemini -> Groq -> OpenRouter fallback + telemetry).
- Zero heavy video/browser frameworks (no Playwright, MoviePy, Pillow, or Edge-TTS).
- Deterministic Decimal arithmetic for timing, pacing, xfade offsets, and layout budgets.
- Fixed AEDT (UTC+11) timestamps and 2-hour idempotent cron guard.
- Ephemeral intermediate rendering in /tmp; stages final_reel.mp4 + manifest.json into
  DistributionPlatforms/Instagram/ReelsAestheticHowTo/ for GitHub Raw CDN -> Meta IG API.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, getcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import time
from typing import Any
import urllib.error
import urllib.request
import zlib

# Precision & Timezone
getcontext().prec = 28
AEDT = timezone(timedelta(hours=11), name="AEDT")

# Locked Video Spec
WIDTH = 1080
HEIGHT = 1920
FPS = 30
XFADE_SEC = Decimal("0.30")  # Exact 9 frames at 30fps

# Instagram 9:16 Safe Zone
SAFE_TOP = 250
SAFE_BOTTOM = 1480
SAFE_LEFT = 84
SAFE_RIGHT = 936
SAFE_WIDTH = SAFE_RIGHT - SAFE_LEFT  # 852px

# Paths
def resolve_project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts" / "core" / "llm_router.py").exists() or (parent / ".github").exists():
            return parent
    return current.parents[3] if len(current.parents) >= 4 else current.parent


PROJECT_ROOT = resolve_project_root()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

STAGING_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Instagram" / "ReelsAestheticHowTo"
MAX_IG_HASHTAGS = 5
WATERMARK_BLOCKLIST = ("tiktok", "capcut", "snaptik", "watermark", "repost", "musically")

# Mood & Editorial Palette
PALETTE: dict[str, tuple[int, int, int]] = {
    "sky_top": (12, 18, 28),
    "sky_mid": (32, 44, 62),
    "ground_bot": (6, 8, 12),
    "tower_far": (22, 30, 44),
    "tower_mid": (13, 18, 28),
    "tower_near": (8, 11, 17),
    "surface": (16, 21, 32),
    "surface_alt": (24, 31, 46),
    "surface_code": (11, 15, 23),
    "border": (56, 68, 94),
    "accent": (148, 197, 255),
    "accent_soft": (22, 40, 66),
    "emerald": (52, 211, 153),
    "emerald_bg": (14, 42, 36),
    "crimson": (248, 113, 113),
    "crimson_bg": (52, 20, 26),
    "amber": (251, 191, 36),
    "violet": (167, 139, 250),
    "text_primary": (248, 250, 252),
    "text_secondary": (196, 206, 224),
    "text_muted": (128, 142, 168),
}

PALETTE_HEX: dict[str, str] = {
    k: "#{:02X}{:02X}{:02X}".format(*v) for k, v in PALETTE.items()
}


# ---------------------------------------------------------------------------
# Data Contracts
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BeatSpec:
    beat_id: str
    card_type: str  # "hook" | "before_after" | "three_step" | "flow_boxes" | "cta"
    duration_sec: Decimal
    motion: str     # "zoom_in" | "zoom_out" | "pan_up" | "pan_drift"
    kicker: str
    headline: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class TopicSpec:
    slug: str
    hook: str
    cta_mode: str       # "follow_for_more" | "link_in_bio"
    cta_keyword: str
    hashtags: tuple[str, ...]
    beats: tuple[BeatSpec, ...]


@dataclass(frozen=True)
class TextLayer:
    text: str
    x: int              # ignored if align == "center"
    y: int
    fontsize: int
    color_hex: str
    font_role: str = "regular"  # "bold" | "regular" | "italic_serif" | "mono"
    align: str = "left"         # "left" | "center"
    chrome: bool = False        # render with metallic silver gradient + shadow


@dataclass(frozen=True)
class RenderedCard:
    beat: BeatSpec
    png_path: Path
    chrome_grad_path: Path | None
    text_layers: tuple[TextLayer, ...]
    frames: int


@dataclass(frozen=True)
class DirectorPlan:
    topic_slug: str
    hook: str
    cta_mode: str
    cta_keyword: str
    caption: str
    beats: tuple[BeatSpec, ...]
    xfade_sec: Decimal
    total_duration_sec: Decimal
    content_hash: str
    aedt_timestamp: str
    slot_key: str
    llm_meta: dict[str, Any]


# ---------------------------------------------------------------------------
# Deterministic Curated Topic Presets (Seeds + Fallback)
# ---------------------------------------------------------------------------

def curated_presets() -> list[dict[str, Any]]:
    return [
        {
            "slug": "claude-and-gumroad-from-zero",
            "hook": "How to get started with Claude & Gumroad from zero",
            "eyebrow": "How to get started with",
            "chrome_title": "Claude &\nGumroad",
            "italic_sub": "from zero",
            "icons": ["claude", "gumroad"],
            "hashtags": ["#ClaudeAI", "#Gumroad", "#DigitalProducts", "#FacelessBusiness", "#SoloBuilder"],
            "beats": [
                {
                    "beat_id": "02_flow_boxes",
                    "card_type": "flow_boxes",
                    "duration_sec": "3.60",
                    "motion": "zoom_in",
                    "kicker": "01 / ZERO-CODE STACK",
                    "headline": "From blank screen to live checkout",
                    "payload": {
                        "nodes": [
                            ("CLAUDE", "Pick 1 painful problem", "Ask Claude for 5 buyer checklists people pay $9-$29 to skip."),
                            ("BUILD", "Package a 1-page asset", "Turn the checklist into a clean PDF, Notion sheet, or prompt kit."),
                            ("GUMROAD", "Publish & price in 10 min", "Upload file, add 3 clear bullets, and link it in your bio."),
                        ]
                    },
                },
                {
                    "beat_id": "03_before_after",
                    "card_type": "before_after",
                    "duration_sec": "3.80",
                    "motion": "pan_drift",
                    "kicker": "02 / PROMPT FOR SELLABLE OUTPUT",
                    "headline": "Never ask Claude for 'ebook ideas'",
                    "payload": {
                        "before_label": "BEFORE · UNSELLABLE FLUFF",
                        "before_text": "Give me 10 digital product ideas I can sell on Gumroad.",
                        "before_note": "Result: Broad topics nobody searches or pays for.",
                        "after_label": "AFTER · SPECIFIC BUYER PAIN",
                        "after_text": "Audience: Freelance designers\nPain: Client onboarding delays\nBuild: 15-min intake kit + email scripts",
                        "after_note": "Result: Specific tool ready to list in 1 afternoon.",
                    },
                },
                {
                    "beat_id": "04_three_step",
                    "card_type": "three_step",
                    "duration_sec": "3.80",
                    "motion": "pan_up",
                    "kicker": "03 / DAY-ONE LAUNCH",
                    "headline": "Ship your first listing tonight",
                    "payload": {
                        "steps": [
                            ("01", "Draft the asset in Claude", "Use XML tags for structure, checklist format, and real examples."),
                            ("02", "Export clean PDF cover", "Keep layout minimal: dark cover, bold promise, zero clutter."),
                            ("03", "Set $9-$19 starter price", "Publish on Gumroad and share 1 faceless how-to Reel daily."),
                        ]
                    },
                },
            ],
        },
        {
            "slug": "digital-products-under-90-minutes",
            "hook": "Here's how you create digital products in under 90 minutes",
            "eyebrow": "Here's how you create",
            "chrome_title": "Digital\nProducts",
            "italic_sub": "in under 90 minutes",
            "icons": ["timer90", "product"],
            "hashtags": ["#DigitalProducts", "#90MinuteSprint", "#CreatorEconomy", "#Gumroad", "#AIWorkflows"],
            "beats": [
                {
                    "beat_id": "02_three_step",
                    "card_type": "three_step",
                    "duration_sec": "3.90",
                    "motion": "pan_up",
                    "kicker": "01 / 90-MIN SPRINT CLOCK",
                    "headline": "Three timed blocks, one finished asset",
                    "payload": {
                        "steps": [
                            ("01", "Min 0-20: Lock the outcome", "Solve 1 repeatable bottleneck (tracker, SOP, or template pack)."),
                            ("02", "Min 20-65: Build the core sheet", "Write concise steps, add a worked example, cut all filler."),
                            ("03", "Min 65-90: Package & list", "Export PDF/link, write 3 outcome bullets, publish live."),
                        ]
                    },
                },
                {
                    "beat_id": "03_before_after",
                    "card_type": "before_after",
                    "duration_sec": "3.70",
                    "motion": "pan_drift",
                    "kicker": "02 / SCOPE DISCIPLINE",
                    "headline": "Mini-tools outsell 100-page courses",
                    "payload": {
                        "before_label": "BEFORE · OVERBUILT COURSE",
                        "before_text": "Spend 6 weeks filming 14 modules before checking if anyone wants it.",
                        "before_note": "High burnout, zero validation.",
                        "after_label": "AFTER · 90-MIN UTILITY",
                        "after_text": "1 interactive checklist + 5 copy-paste prompts\nSolves a 3-hour headache in 10 minutes",
                        "after_note": "Fast to ship, easy impulse buy.",
                    },
                },
                {
                    "beat_id": "04_flow_boxes",
                    "card_type": "flow_boxes",
                    "duration_sec": "3.60",
                    "motion": "zoom_in",
                    "kicker": "03 / PRODUCT PIPELINE",
                    "headline": "Build once, distribute daily",
                    "payload": {
                        "nodes": [
                            ("PAIN", "1 Searchable Question", "Pull exact phrasing buyers already ask"),
                            ("ASSET", "1-Page Solution Kit", "Checklist + template + quick-start guide"),
                            ("TRAFFIC", "Faceless How-To Reels", "Show the workflow, point to link in bio"),
                        ]
                    },
                },
            ],
        },
        {
            "slug": "how-to-do-faceless-content",
            "hook": "How to do faceless content that actually grows",
            "eyebrow": "How to do",
            "chrome_title": "Faceless\nContent",
            "italic_sub": "without filming yourself",
            "icons": ["faceless", "ai"],
            "hashtags": ["#FacelessContent", "#FacelessMarketing", "#ContentSystems", "#InstagramReels", "#DigitalProducts"],
            "beats": [
                {
                    "beat_id": "02_before_after",
                    "card_type": "before_after",
                    "duration_sec": "3.80",
                    "motion": "pan_drift",
                    "kicker": "01 / VISUAL HOOK SHIFT",
                    "headline": "Stop posting generic quotes over B-roll",
                    "payload": {
                        "before_label": "BEFORE · PASSIVE WALLPAPER",
                        "before_text": "Vague motivational quote over random city footage with zero takeaway.",
                        "before_note": "Viewers scroll past in under 1 second.",
                        "after_label": "AFTER · SAVEABLE CHEAT SHEET",
                        "after_text": "Frame 1: Clear search hook + icons\nBody: 3 concrete steps or Before/After\nClose: Clean loop + direct CTA",
                        "after_note": "Drives saves, shares, and profile clicks.",
                    },
                },
                {
                    "beat_id": "03_three_step",
                    "card_type": "three_step",
                    "duration_sec": "3.80",
                    "motion": "pan_up",
                    "kicker": "02 / FACELESS ENGINE",
                    "headline": "The 3-card faceless Reel formula",
                    "payload": {
                        "steps": [
                            ("01", "Moody contrast Frame 1", "Lead with a broad-door how-to search line inside IG safe zones."),
                            ("02", "Show the system visually", "Use numbered steps, prompt comparisons, or 3-box flows."),
                            ("03", "Pair with calm ambient audio", "Let viewers read, save, and replay without noisy distractions."),
                        ]
                    },
                },
                {
                    "beat_id": "04_flow_boxes",
                    "card_type": "flow_boxes",
                    "duration_sec": "3.60",
                    "motion": "zoom_in",
                    "kicker": "03 / MONETIZATION LOOP",
                    "headline": "Turn views into digital product clicks",
                    "payload": {
                        "nodes": [
                            ("HOOK", "Searchable How-To Reel", "Attract high-intent learners, not random views"),
                            ("PROOF", "Step-by-Step Cheat Sheet", "Build trust in 12-16 seconds flat"),
                            ("CONVERT", "Follow or Link in Bio", "Route warm viewers straight to your offer"),
                        ]
                    },
                },
            ],
        },
        {
            "slug": "how-to-create-digital-products",
            "hook": "How to create digital products from scratch",
            "eyebrow": "How to create",
            "chrome_title": "Digital\nProducts",
            "italic_sub": "from scratch",
            "icons": ["claude", "product"],
            "hashtags": ["#CreateDigitalProducts", "#PassiveIncomeSystems", "#Gumroad", "#ClaudeAI", "#SoloCreator"],
            "beats": [
                {
                    "beat_id": "02_three_step",
                    "card_type": "three_step",
                    "duration_sec": "3.80",
                    "motion": "pan_up",
                    "kicker": "01 / VALIDATE BEFORE DESIGN",
                    "headline": "Build what people already search for",
                    "payload": {
                        "steps": [
                            ("01", "Mine real how-to queries", "Look for 'how to organize / automate / calculate X' phrases."),
                            ("02", "Compress into 1 deliverable", "Choose a template, Notion hub, or prompt pack over long theory."),
                            ("03", "Test with a 15-sec Reel", "Publish a visual walkthrough and track saves + link clicks."),
                        ]
                    },
                },
                {
                    "beat_id": "03_flow_boxes",
                    "card_type": "flow_boxes",
                    "duration_sec": "3.70",
                    "motion": "zoom_in",
                    "kicker": "02 / ASSET ARCHITECTURE",
                    "headline": "Every high-converting kit has 3 parts",
                    "payload": {
                        "nodes": [
                            ("QUICKSTART", "1-Page Execution Map", "Show buyers how to get a win in 10 minutes"),
                            ("TEMPLATES", "Copy-Paste Frameworks", "Remove blank-page friction completely"),
                            ("CHECKLIST", "Pre-Launch Verification", "Ensure repeatable results every run"),
                        ]
                    },
                },
                {
                    "beat_id": "04_before_after",
                    "card_type": "before_after",
                    "duration_sec": "3.70",
                    "motion": "pan_drift",
                    "kicker": "03 / OFFER POSITIONING",
                    "headline": "Sell the shortcut, not the format",
                    "payload": {
                        "before_label": "BEFORE · GENERIC TITLE",
                        "before_text": "My 25-page Productivity PDF Guide",
                        "before_note": "Sounds like homework.",
                        "after_label": "AFTER · OUTCOME TITLE",
                        "after_text": "The 90-Minute Digital Product Launch Kit\n(Checklist + AI Prompts + Listing Copy)",
                        "after_note": "Clear outcome + instant utility.",
                    },
                },
            ],
        },
    ]


# ---------------------------------------------------------------------------
# LLM Router Integration (scripts/core/llm_router.py)
# ---------------------------------------------------------------------------

def _load_history(history_path: Path) -> list[dict[str, Any]]:
    if not history_path.exists():
        return []
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_history(history_path: Path, entry: dict[str, Any]) -> None:
    history = _load_history(history_path)
    history.append(entry)
    history = history[-30:]
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _build_topic_from_dict(raw: dict[str, Any], cta_mode: str) -> TopicSpec:
    eyebrow = str(raw.get("eyebrow") or "How to master").strip()
    chrome_title = str(raw.get("chrome_title") or raw.get("hook", "AI\nSystems")).strip()
    italic_sub = str(raw.get("italic_sub") or "from zero").strip()
    icons = list(raw.get("icons") or ["claude", "gumroad"])[:2]

    hook_beat = BeatSpec(
        beat_id="01_hook",
        card_type="hook",
        duration_sec=Decimal("2.50"),
        motion="zoom_in",
        kicker="SEARCH HOOK",
        headline=str(raw.get("hook") or f"{eyebrow} {chrome_title.replace(chr(10), ' ')} {italic_sub}").strip(),
        payload={
            "eyebrow": eyebrow,
            "chrome_title": chrome_title,
            "italic_sub": italic_sub,
            "icons": icons,
        },
    )

    body_beats: list[BeatSpec] = []
    for idx, b in enumerate(raw.get("beats", [])[:3], start=2):
        dur = Decimal(str(b.get("duration_sec", "3.70")))
        if dur < Decimal("2.40"):
            dur = Decimal("2.40")
        elif dur > Decimal("4.50"):
            dur = Decimal("4.50")
        body_beats.append(
            BeatSpec(
                beat_id=str(b.get("beat_id") or f"{idx:02d}_{b.get('card_type', 'three_step')}"),
                card_type=str(b.get("card_type", "three_step")),
                duration_sec=dur,
                motion=str(b.get("motion", "pan_up")),
                kicker=str(b.get("kicker", f"0{idx-1} / SYSTEM")),
                headline=str(b.get("headline", "Execute step by step")),
                payload=dict(b.get("payload", {})),
            )
        )

    if cta_mode == "follow_for_more":
        cta_keyword = "FOLLOW"
        cta_beat = BeatSpec(
            beat_id="05_cta",
            card_type="cta",
            duration_sec=Decimal("2.60"),
            motion="zoom_out",
            kicker="SAVE THIS BREAKDOWN",
            headline="Follow for more step-by-step systems",
            payload={
                "cta_mode": "follow_for_more",
                "badge_text": "Save + Follow for more",
                "subtext": "Daily faceless workflows, Claude systems & 90-minute digital product builds.",
                "loop_note": "Looping back to Frame 1 ->",
            },
        )
    else:
        cta_keyword = "BIO"
        cta_beat = BeatSpec(
            beat_id="05_cta",
            card_type="cta",
            duration_sec=Decimal("2.60"),
            motion="zoom_out",
            kicker="START TODAY",
            headline="Grab the full system at the link in bio",
            payload={
                "cta_mode": "link_in_bio",
                "badge_text": "Go to the link in bio",
                "subtext": "Save this Reel and tap the link in bio for templates, checklists & kits.",
                "loop_note": "Looping back to Frame 1 ->",
            },
        )

    tags = tuple(str(t) for t in raw.get("hashtags", [])[:MAX_IG_HASHTAGS]) or (
        "#FacelessContent", "#DigitalProducts", "#ClaudeAI", "#Gumroad", "#CreatorSystems"
    )
    return TopicSpec(
        slug=re.sub(r"[^a-z0-9-]+", "-", str(raw.get("slug") or "aesthetic-howto").lower()).strip("-") or "aesthetic-howto",
        hook=hook_beat.headline,
        cta_mode=cta_mode,
        cta_keyword=cta_keyword,
        hashtags=tags,
        beats=(hook_beat, *body_beats, cta_beat),
    )


def _generate_topic_via_llm(
    seed: dict[str, Any],
    recent_hooks: list[str],
    preferred_tier: str = "gemini",
) -> tuple[dict[str, Any], dict[str, Any]]:
    from scripts.core.llm_router import parse_json_response, route_llm_call

    system_prompt = (
        "You are an elite faceless Instagram Reels creative director.\n"
        "Generate a crisp, concrete, editorial how-to Reel specification in STRICT JSON.\n"
        "Focus pillars: faceless content systems, creating digital products, 90-minute digital product builds, "
        "and getting started with Claude & Gumroad from zero.\n"
        "Rules:\n"
        "- No fluff, no hype promises, concrete actionable steps.\n"
        "- chrome_title must be 2-4 words split across max 2 lines with '\\n' (e.g. 'Claude &\\nGumroad').\n"
        "- Keep text concise so it fits cleanly inside 1080x1920 IG safe zones.\n"
        "- Allowed icons (pick exactly 2): 'claude', 'gumroad', 'faceless', 'timer90', 'product', 'ai'.\n"
        "- Return 3 body beats using a mix of card_type: 'before_after', 'three_step', and 'flow_boxes'."
    )

    user_prompt = json.dumps(
        {
            "seed_reference": {
                "hook": seed["hook"],
                "eyebrow": seed["eyebrow"],
                "chrome_title": seed["chrome_title"],
                "italic_sub": seed["italic_sub"],
                "icons": seed["icons"],
            },
            "avoid_repeating_recent_hooks": recent_hooks[-10:],
            "required_json_schema": {
                "slug": "kebab-case-slug",
                "hook": "Full searchable how-to hook line",
                "eyebrow": "3-5 word top line (e.g. 'How to get started with')",
                "chrome_title": "2-4 word hero title with 1 newline (e.g. 'Claude &\\nGumroad')",
                "italic_sub": "2-5 word italic kicker (e.g. 'from zero')",
                "icons": ["icon_a", "icon_b"],
                "hashtags": ["#Tag1", "#Tag2", "#Tag3", "#Tag4", "#Tag5"],
                "beats": [
                    {
                        "card_type": "before_after",
                        "motion": "pan_drift",
                        "duration_sec": "3.70",
                        "kicker": "01 / SECTION",
                        "headline": "Short punchy headline (<= 45 chars)",
                        "payload": {
                            "before_label": "BEFORE · WEAK APPROACH",
                            "before_text": "Concrete weak example (<= 90 chars)",
                            "before_note": "Short consequence (<= 55 chars)",
                            "after_label": "AFTER · STRUCTURED SYSTEM",
                            "after_text": "Concrete prompt or framework (<= 110 chars)",
                            "after_note": "Short outcome (<= 55 chars)",
                        },
                    },
                    {
                        "card_type": "three_step",
                        "motion": "pan_up",
                        "duration_sec": "3.80",
                        "kicker": "02 / EXECUTION",
                        "headline": "Short punchy headline (<= 45 chars)",
                        "payload": {
                            "steps": [
                                ["01", "Step title (<= 26 chars)", "Concrete action (<= 78 chars)"],
                                ["02", "Step title (<= 26 chars)", "Concrete action (<= 78 chars)"],
                                ["03", "Step title (<= 26 chars)", "Concrete action (<= 78 chars)"],
                            ]
                        },
                    },
                    {
                        "card_type": "flow_boxes",
                        "motion": "zoom_in",
                        "duration_sec": "3.60",
                        "kicker": "03 / PIPELINE",
                        "headline": "Short punchy headline (<= 45 chars)",
                        "payload": {
                            "nodes": [
                                ["STAGE1", "Node title (<= 26 chars)", "Short detail (<= 52 chars)"],
                                ["STAGE2", "Node title (<= 26 chars)", "Short detail (<= 52 chars)"],
                                ["STAGE3", "Node title (<= 26 chars)", "Short detail (<= 52 chars)"],
                            ]
                        },
                    },
                ],
            },
        },
        indent=2,
    )

    resp = route_llm_call(
        task_name="aesthetic_howto_reel_topic",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        preferred_tier=preferred_tier,
        json_mode=True,
        temperature=0.35,
        max_tokens=1600,
    )
    parsed = parse_json_response(resp["text"])
    if not isinstance(parsed, dict) or not parsed.get("beats"):
        raise ValueError("LLM returned invalid beat structure")
    llm_meta = {
        "source": "llm_router",
        "provider": resp["provider"],
        "model": resp["model"],
        "latency_ms": resp["latency_ms"],
    }
    return parsed, llm_meta


def resolve_topic_and_cta(
    dt_aedt: datetime,
    history_path: Path,
    preset_index: int | None,
    use_llm: bool,
    preferred_tier: str,
    forced_cta: str | None,
) -> tuple[TopicSpec, dict[str, Any]]:
    presets = curated_presets()
    history = _load_history(history_path)
    recent_hooks = [str(item.get("hook", "")) for item in history]

    # Deterministic 2-hour slot index in AEDT
    slot_num = ((dt_aedt.toordinal() * 12) + ((dt_aedt - timedelta(hours=1)).hour // 2))

    if forced_cta in ("follow_for_more", "link_in_bio"):
        cta_mode = forced_cta
    else:
        cta_mode = "follow_for_more" if (slot_num % 2 == 0) else "link_in_bio"

    chosen_idx = (preset_index % len(presets)) if preset_index is not None else (slot_num % len(presets))
    seed = presets[chosen_idx]

    if use_llm:
        try:
            raw_llm, llm_meta = _generate_topic_via_llm(seed, recent_hooks, preferred_tier)
            return _build_topic_from_dict(raw_llm, cta_mode), llm_meta
        except Exception as exc:
            print(f"[WARN] LLM router fallback to curated preset ({exc})")
            return _build_topic_from_dict(seed, cta_mode), {
                "source": "curated_fallback",
                "error": str(exc)[:220],
            }

    return _build_topic_from_dict(seed, cta_mode), {"source": "curated_preset", "preset_index": chosen_idx}


# ---------------------------------------------------------------------------
# Pure-Stdlib Atmospheric PNG Rasterizer & Vector Icons (1080x1920 RGB)
# ---------------------------------------------------------------------------

class PurePngCanvas:
    def __init__(self, width: int = WIDTH, height: int = HEIGHT) -> None:
        self.width = width
        self.height = height
        self.stride = 1 + width * 3
        self.buf = bytearray(height * self.stride)

    def _blend_pixel(self, x: int, y: int, color: tuple[int, int, int], alpha: float) -> None:
        if x < 0 or x >= self.width or y < 0 or y >= self.height or alpha <= 0.0:
            return
        p = y * self.stride + 1 + x * 3
        if alpha >= 1.0:
            self.buf[p], self.buf[p + 1], self.buf[p + 2] = color
            return
        inv = 1.0 - alpha
        self.buf[p] = int(self.buf[p] * inv + color[0] * alpha)
        self.buf[p + 1] = int(self.buf[p + 1] * inv + color[1] * alpha)
        self.buf[p + 2] = int(self.buf[p + 2] * inv + color[2] * alpha)

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.width, x + w), min(self.height, y + h)
        cw = x1 - x0
        if cw <= 0 or y1 <= y0:
            return
        row = bytes(color) * cw
        for yy in range(y0, y1):
            pos = yy * self.stride + 1 + x0 * 3
            self.buf[pos : pos + cw * 3] = row

    def fill_rect_alpha(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int], alpha: float) -> None:
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.width, x + w), min(self.height, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        cr, cg, cb = color
        inv = 1.0 - alpha
        for yy in range(y0, y1):
            base = yy * self.stride + 1
            for xx in range(x0, x1):
                p = base + xx * 3
                self.buf[p] = int(self.buf[p] * inv + cr * alpha)
                self.buf[p + 1] = int(self.buf[p + 1] * inv + cg * alpha)
                self.buf[p + 2] = int(self.buf[p + 2] * inv + cb * alpha)

    def fill_metallic_chrome_gradient(self) -> None:
        """Multi-stop brushed silver-chrome vertical gradient for Frame 1 display typography."""
        stops = [
            (0.00, (255, 255, 255)),
            (0.28, (236, 241, 248)),
            (0.47, (112, 122, 140)),
            (0.55, (74, 82, 98)),
            (0.72, (218, 226, 238)),
            (1.00, (248, 250, 252)),
        ]
        # Repeat metallic reflection cycle every 180px vertically so multi-line titles shine evenly
        cycle = 160
        for y in range(self.height):
            t = (y % cycle) / float(cycle)
            col = stops[-1][1]
            for i in range(len(stops) - 1):
                t0, c0 = stops[i]
                t1, c1 = stops[i + 1]
                if t0 <= t <= t1:
                    k = (t - t0) / max(t1 - t0, 1e-6)
                    col = (
                        int(c0[0] + (c1[0] - c0[0]) * k),
                        int(c0[1] + (c1[1] - c0[1]) * k),
                        int(c0[2] + (c1[2] - c0[2]) * k),
                    )
                    break
            pos = y * self.stride + 1
            self.buf[pos : pos + self.width * 3] = bytes(col) * self.width

    def draw_moody_skyline_backdrop(self, dim_strength: float = 0.0) -> None:
        """Procedural moody night cityscape silhouette matching editorial dark aesthetic."""
        # 1. Twilight sky-to-noir gradient
        for y in range(self.height):
            t = y / float(self.height - 1)
            if t < 0.48:
                k = t / 0.48
                c0, c1 = PALETTE["sky_top"], PALETTE["sky_mid"]
            else:
                k = (t - 0.48) / 0.52
                c0, c1 = PALETTE["sky_mid"], PALETTE["ground_bot"]
            r = int(c0[0] + (c1[0] - c0[0]) * k)
            g = int(c0[1] + (c1[1] - c0[1]) * k)
            b = int(c0[2] + (c1[2] - c0[2]) * k)
            pos = y * self.stride + 1
            self.buf[pos : pos + self.width * 3] = bytes((r, g, b)) * self.width

        # 2. Soft horizon haze band
        for y in range(520, 1140):
            dist = abs(y - 780) / 360.0
            a = max(0.0, 0.22 * (1.0 - dist * dist))
            if a > 0.005:
                self.fill_rect_alpha(0, y, self.width, 1, (82, 102, 130), a)

        # 3. Layered skyline towers (far -> mid -> near)
        far_towers = [
            (20, 360, 130), (140, 290, 145), (300, 420, 120),
            (460, 380, 150), (630, 310, 140), (790, 250, 165), (950, 330, 140),
        ]
        for tx, ty, tw in far_towers:
            self.fill_rect(tx, ty, tw, 1520 - ty, PALETTE["tower_far"])

        mid_towers = [
            (-10, 440, 160), (170, 510, 140), (350, 470, 135),
            (550, 500, 150), (730, 420, 170), (920, 390, 175),
        ]
        for tx, ty, tw in mid_towers:
            self.fill_rect(tx, ty, tw, 1560 - ty, PALETTE["tower_mid"])
            # Subtle muted window slits
            for wy in range(ty + 40, 1280, 46):
                for wx in range(tx + 20, tx + tw - 24, 34):
                    if ((wx * 13 + wy * 7) % 11) < 3:
                        self.fill_rect_alpha(wx, wy, 14, 18, (140, 165, 198), 0.16)

        near_towers = [
            (0, 590, 125), (150, 680, 110), (840, 620, 130), (970, 530, 120),
        ]
        for tx, ty, tw in near_towers:
            self.fill_rect(tx, ty, tw, self.height - ty, PALETTE["tower_near"])

        # 4. Soft distant warm streetlamp / ambient bokeh glows
        for cx, cy, rad, col in [
            (250, 780, 42, (165, 185, 210)),
            (815, 760, 48, (190, 175, 155)),
            (540, 1020, 140, (25, 34, 48)),
        ]:
            for dy in range(-rad, rad + 1, 2):
                for dx in range(-rad, rad + 1, 2):
                    d = math.hypot(dx, dy)
                    if d <= rad:
                        a = 0.16 * ((1.0 - d / rad) ** 2)
                        self._blend_pixel(cx + dx, cy + dy, col, a)
                        self._blend_pixel(cx + dx + 1, cy + dy, col, a)

        # 5. Deep bottom & center readability gradient so typography pops
        for y in range(1180, self.height):
            a = min(0.92, ((y - 1180) / float(self.height - 1180)) * 0.92)
            self.fill_rect_alpha(0, y, self.width, 1, (4, 6, 10), a)

        if dim_strength > 0.0:
            self.fill_rect_alpha(0, 0, self.width, self.height, (5, 7, 11), min(0.92, dim_strength))

    def draw_rounded_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        radius: int,
        fill: tuple[int, int, int],
        border: tuple[int, int, int] | None = None,
        border_px: int = 2,
    ) -> None:
        r = max(0, min(radius, w // 2, h // 2))
        if border is not None and border_px > 0:
            self._fill_rounded_aa(x, y, w, h, r, border)
            self._fill_rounded_aa(
                x + border_px,
                y + border_px,
                w - border_px * 2,
                h - border_px * 2,
                max(0, r - border_px),
                fill,
            )
        else:
            self._fill_rounded_aa(x, y, w, h, r, fill)

    def _fill_rounded_aa(self, x: int, y: int, w: int, h: int, r: int, color: tuple[int, int, int]) -> None:
        if w <= 0 or h <= 0:
            return
        if r <= 0:
            self.fill_rect(x, y, w, h, color)
            return
        self.fill_rect(x, y + r, w, h - 2 * r, color)
        self.fill_rect(x + r, y, w - 2 * r, r, color)
        self.fill_rect(x + r, y + h - r, w - 2 * r, r, color)
        for dy in range(r):
            for dx in range(r):
                dist = math.hypot((r - 0.5) - dx, (r - 0.5) - dy)
                cov = max(0.0, min(1.0, (r - dist) + 0.5))
                if cov <= 0.0:
                    continue
                self._blend_pixel(x + dx, y + dy, color, cov)
                self._blend_pixel(x + w - 1 - dx, y + dy, color, cov)
                self._blend_pixel(x + dx, y + h - 1 - dy, color, cov)
                self._blend_pixel(x + w - 1 - dx, y + h - 1 - dy, color, cov)

    def draw_circle(self, cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
        r2 = radius + 1
        for dy in range(-r2, r2 + 1):
            for dx in range(-r2, r2 + 1):
                d = math.hypot(dx, dy)
                cov = max(0.0, min(1.0, (radius - d) + 0.5))
                if cov > 0.0:
                    self._blend_pixel(cx + dx, cy + dy, color, cov)

    def draw_thick_line(self, x0: float, y0: float, x1: float, y1: float, width: float, color: tuple[int, int, int]) -> None:
        min_x = int(math.floor(min(x0, x1) - width))
        max_x = int(math.ceil(max(x0, x1) + width))
        min_y = int(math.floor(min(y0, y1) - width))
        max_y = int(math.ceil(max(y0, y1) + width))
        vx, vy = x1 - x0, y1 - y0
        seg_len2 = vx * vx + vy * vy
        half_w = width / 2.0
        for yy in range(min_y, max_y + 1):
            for xx in range(min_x, max_x + 1):
                if seg_len2 <= 1e-6:
                    dist = math.hypot(xx - x0, yy - y0)
                else:
                    t = max(0.0, min(1.0, ((xx - x0) * vx + (yy - y0) * vy) / seg_len2))
                    px, py = x0 + t * vx, y0 + t * vy
                    dist = math.hypot(xx - px, yy - py)
                cov = max(0.0, min(1.0, (half_w - dist) + 0.6))
                if cov > 0.0:
                    self._blend_pixel(xx, yy, color, cov)

    def draw_down_arrow(
        self,
        cx: int,
        y_start: int,
        y_end: int,
        color: tuple[int, int, int],
        shaft_w: int = 5,
        head_w: int = 26,
        head_h: int = 18,
    ) -> None:
        if y_end - y_start <= head_h:
            return
        self.fill_rect(cx - shaft_w // 2, y_start, shaft_w, (y_end - head_h) - y_start, color)
        base_y = y_end - head_h
        for i in range(head_h):
            ratio = 1.0 - (i / max(head_h - 1, 1))
            half = max(1, int(round((head_w / 2.0) * ratio)))
            self.fill_rect(cx - half, base_y + i, half * 2, 1, color)

    def draw_brand_icon(self, icon_name: str, cx: int, cy: int, size: int = 112) -> None:
        """Draws crisp rounded icon badges matching the Claude + Gumroad style."""
        x0 = cx - size // 2
        y0 = cy - size // 2
        r = int(size * 0.24)
        name = icon_name.lower().strip()

        if name == "claude":
            self.draw_rounded_rect(x0, y0, size, size, r, (246, 241, 232), (255, 255, 255), border_px=2)
            coral = (214, 114, 78)
            for k in range(12):
                ang = (2.0 * math.pi * k) / 12.0
                outer_r = size * (0.34 if k % 2 == 0 else 0.27)
                inner_r = size * 0.08
                self.draw_thick_line(
                    cx + math.cos(ang) * inner_r,
                    cy + math.sin(ang) * inner_r,
                    cx + math.cos(ang) * outer_r,
                    cy + math.sin(ang) * outer_r,
                    width=size * 0.068,
                    color=coral,
                )
            self.draw_circle(cx, cy, int(size * 0.10), coral)
        elif name == "gumroad":
            self.draw_rounded_rect(x0, y0, size, size, r, (255, 144, 232), (255, 255, 255), border_px=3)
            ink = (14, 14, 18)
            # Stylized vector 'G' arc + crossbar
            arc_r = size * 0.24
            stroke = size * 0.105
            steps = 48
            for i in range(steps):
                a0 = math.radians(-30 + (315.0 * i) / steps)
                a1 = math.radians(-30 + (315.0 * (i + 1)) / steps)
                self.draw_thick_line(
                    cx + math.cos(a0) * arc_r,
                    cy + math.sin(a0) * arc_r,
                    cx + math.cos(a1) * arc_r,
                    cy + math.sin(a1) * arc_r,
                    width=stroke,
                    color=ink,
                )
            self.draw_thick_line(cx, cy + 2, cx + arc_r * 0.92, cy + 2, width=stroke, color=ink)
        elif name == "timer90":
            self.draw_rounded_rect(x0, y0, size, size, r, (14, 52, 42), (52, 211, 153), border_px=3)
            mint = (52, 211, 153)
            arc_r = size * 0.26
            for i in range(44):
                a0 = (2.0 * math.pi * i) / 44.0
                a1 = (2.0 * math.pi * (i + 1)) / 44.0
                self.draw_thick_line(
                    cx + math.cos(a0) * arc_r,
                    cy + math.sin(a0) * arc_r,
                    cx + math.cos(a1) * arc_r,
                    cy + math.sin(a1) * arc_r,
                    width=size * 0.065,
                    color=mint,
                )
            self.draw_thick_line(cx, cy, cx, cy - arc_r * 0.68, width=size * 0.065, color=(248, 250, 252))
            self.draw_thick_line(cx, cy, cx + arc_r * 0.55, cy + arc_r * 0.25, width=size * 0.065, color=mint)
        elif name == "faceless":
            self.draw_rounded_rect(x0, y0, size, size, r, (24, 24, 48), (167, 139, 250), border_px=3)
            self.draw_circle(cx, cy - int(size * 0.08), int(size * 0.16), (226, 232, 240))
            self.draw_rounded_rect(
                cx - int(size * 0.26),
                cy + int(size * 0.12),
                int(size * 0.52),
                int(size * 0.20),
                int(size * 0.10),
                (167, 139, 250),
            )
        elif name == "product":
            self.draw_rounded_rect(x0, y0, size, size, r, (245, 247, 250), (148, 163, 184), border_px=3)
            slate = (30, 41, 59)
            self.fill_rect(cx - int(size * 0.24), cy - int(size * 0.22), int(size * 0.48), int(size * 0.08), (56, 189, 248))
            self.fill_rect(cx - int(size * 0.24), cy - int(size * 0.04), int(size * 0.48), int(size * 0.07), slate)
            self.fill_rect(cx - int(size * 0.24), cy + int(size * 0.12), int(size * 0.34), int(size * 0.07), slate)
        else:  # "ai" sparkle
            self.draw_rounded_rect(x0, y0, size, size, r, (14, 44, 68), (56, 189, 248), border_px=3)
            cyan = (56, 189, 248)
            for dx, dy in [(0, -0.28), (0.28, 0), (0, 0.28), (-0.28, 0)]:
                self.draw_thick_line(cx, cy, cx + size * dx, cy + size * dy, width=size * 0.09, color=cyan)
            self.draw_circle(cx, cy, int(size * 0.11), (248, 250, 252))

    def draw_plus_symbol(self, cx: int, cy: int, size: int = 24, color: tuple[int, int, int] = (240, 244, 250)) -> None:
        half = size // 2
        self.fill_rect(cx - half, cy - 3, size, 6, color)
        self.fill_rect(cx - 3, cy - half, 6, size, color)

    def write_png(self, path: Path) -> None:
        def _chunk(ctype: bytes, data: bytes) -> bytes:
            length = struct.pack(">I", len(data))
            crc = struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
            return length + ctype + data + crc

        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        compressed = zlib.compress(bytes(self.buf), level=3)
        path.write_bytes(
            b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", compressed) + _chunk(b"IEND", b"")
        )


# ---------------------------------------------------------------------------
# Deterministic Timing, Wrapping & Card Rendering
# ---------------------------------------------------------------------------

def fmt_dec(val: Decimal, places: str = "0.001") -> str:
    return format(val.quantize(Decimal(places), rounding=ROUND_HALF_UP), "f")


def dec_frames(duration_sec: Decimal) -> int:
    return max(15, int((duration_sec * Decimal(FPS)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def wrap_for_box(text: str, box_width_px: int, font_size: int, mono: bool = False) -> list[str]:
    factor = Decimal("0.60") if mono else Decimal("0.53")
    char_px = Decimal(font_size) * factor
    max_chars = max(12, int((Decimal(box_width_px) / char_px).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
    lines: list[str] = []
    for raw_line in text.splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        lines.extend(textwrap.wrap(raw_line, width=max_chars, break_long_words=True))
    return lines


def _draw_body_header(canvas: PurePngCanvas, layers: list[TextLayer], beat_idx: int, total_beats: int, kicker: str) -> int:
    bar_y = SAFE_TOP + 10
    dot_w, gap = 44, 12
    for i in range(total_beats):
        col = PALETTE["accent"] if i == beat_idx else PALETTE["border"]
        canvas.draw_rounded_rect(SAFE_LEFT + i * (dot_w + gap), bar_y, dot_w, 8, 4, col)

    pill_y = bar_y + 34
    pill_w = min(SAFE_WIDTH, max(280, len(kicker) * 16 + 52))
    canvas.draw_rounded_rect(SAFE_LEFT, pill_y, pill_w, 46, 23, PALETTE["accent_soft"], PALETTE["accent"], border_px=1)
    layers.append(TextLayer(text=kicker, x=SAFE_LEFT + 24, y=pill_y + 12, fontsize=22, color_hex=PALETTE_HEX["accent"], font_role="bold"))
    return pill_y + 76


def _render_hook_card(canvas: PurePngCanvas, beat: BeatSpec) -> tuple[TextLayer, ...]:
    """Editorial metallic-chrome hook card matching the visual reference."""
    layers: list[TextLayer] = []
    eyebrow = beat.payload.get("eyebrow", "How to get started with")
    chrome_title = beat.payload.get("chrome_title", beat.headline)
    italic_sub = beat.payload.get("italic_sub", "from zero")
    icons = list(beat.payload.get("icons", ["claude", "gumroad"]))[:2]

    # Eyebrow line centered around y=740
    layers.append(
        TextLayer(
            text=eyebrow,
            x=0,
            y=735,
            fontsize=46,
            color_hex=PALETTE_HEX["text_primary"],
            font_role="regular",
            align="center",
        )
    )

    # Metallic Chrome Display Headline (1-2 centered lines)
    chrome_lines = [ln.strip() for ln in chrome_title.splitlines() if ln.strip()][:2]
    if len(chrome_lines) == 1 and len(chrome_lines[0]) > 14:
        chrome_lines = wrap_for_box(chrome_lines[0], 780, 118)[:2]

    cy = 815
    for line in chrome_lines:
        layers.append(
            TextLayer(
                text=line,
                x=0,
                y=cy,
                fontsize=124,
                color_hex="#FFFFFF",
                font_role="bold",
                align="center",
                chrome=True,
            )
        )
        cy += 126

    # Italic serif kicker underneath chrome headline
    layers.append(
        TextLayer(
            text=italic_sub,
            x=0,
            y=cy + 10,
            fontsize=56,
            color_hex=PALETTE_HEX["text_primary"],
            font_role="italic_serif",
            align="center",
        )
    )

    # Crisp icon badge pair below italic subline
    icon_y = cy + 150
    if len(icons) >= 2:
        canvas.draw_brand_icon(icons[0], WIDTH // 2 - 118, icon_y, size=116)
        canvas.draw_plus_symbol(WIDTH // 2, icon_y, size=24)
        canvas.draw_brand_icon(icons[1], WIDTH // 2 + 118, icon_y, size=116)
    elif len(icons) == 1:
        canvas.draw_brand_icon(icons[0], WIDTH // 2, icon_y, size=120)

    return tuple(layers)


def _render_before_after_card(canvas: PurePngCanvas, beat: BeatSpec, idx: int, total: int) -> tuple[TextLayer, ...]:
    layers: list[TextLayer] = []
    y = _draw_body_header(canvas, layers, idx, total, beat.kicker)

    for line in wrap_for_box(beat.headline, SAFE_WIDTH, 48)[:2]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT, y=y, fontsize=48, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        y += 58
    y += 22

    before_h = 310
    canvas.draw_rounded_rect(SAFE_LEFT, y, SAFE_WIDTH, before_h, 24, PALETTE["crimson_bg"], PALETTE["crimson"], border_px=2)
    layers.append(TextLayer(text=beat.payload.get("before_label", "BEFORE"), x=SAFE_LEFT + 28, y=y + 24, fontsize=24, color_hex=PALETTE_HEX["crimson"], font_role="bold"))
    by = y + 72
    for line in wrap_for_box(beat.payload.get("before_text", ""), SAFE_WIDTH - 64, 30)[:4]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT + 28, y=by, fontsize=30, color_hex=PALETTE_HEX["text_primary"], font_role="regular"))
        by += 40
    if beat.payload.get("before_note"):
        layers.append(TextLayer(text=beat.payload["before_note"], x=SAFE_LEFT + 28, y=y + before_h - 48, fontsize=24, color_hex=PALETTE_HEX["text_secondary"], font_role="regular"))

    arrow_top = y + before_h + 12
    arrow_bot = arrow_top + 64
    canvas.draw_down_arrow(SAFE_LEFT + SAFE_WIDTH // 2, arrow_top, arrow_bot, PALETTE["accent"])

    after_y = arrow_bot + 14
    after_h = 380
    canvas.draw_rounded_rect(SAFE_LEFT, after_y, SAFE_WIDTH, after_h, 24, PALETTE["emerald_bg"], PALETTE["emerald"], border_px=2)
    layers.append(TextLayer(text=beat.payload.get("after_label", "AFTER"), x=SAFE_LEFT + 28, y=after_y + 24, fontsize=24, color_hex=PALETTE_HEX["emerald"], font_role="bold"))
    canvas.draw_rounded_rect(SAFE_LEFT + 24, after_y + 68, SAFE_WIDTH - 48, 226, 16, PALETTE["surface_code"], PALETTE["border"], border_px=1)
    ay = after_y + 92
    for line in wrap_for_box(beat.payload.get("after_text", ""), SAFE_WIDTH - 96, 26, mono=True)[:5]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT + 44, y=ay, fontsize=26, color_hex=PALETTE_HEX["text_primary"], font_role="mono"))
        ay += 38
    if beat.payload.get("after_note"):
        layers.append(TextLayer(text=beat.payload["after_note"], x=SAFE_LEFT + 28, y=after_y + after_h - 48, fontsize=24, color_hex=PALETTE_HEX["emerald"], font_role="bold"))

    return tuple(layers)


def _render_three_step_card(canvas: PurePngCanvas, beat: BeatSpec, idx: int, total: int) -> tuple[TextLayer, ...]:
    layers: list[TextLayer] = []
    y = _draw_body_header(canvas, layers, idx, total, beat.kicker)

    for line in wrap_for_box(beat.headline, SAFE_WIDTH, 48)[:2]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT, y=y, fontsize=48, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        y += 58
    y += 26

    cols = [PALETTE["accent"], PALETTE["violet"], PALETTE["emerald"]]
    hexes = [PALETTE_HEX["accent"], PALETTE_HEX["violet"], PALETTE_HEX["emerald"]]
    card_h, gap = 232, 26

    for s_idx, step in enumerate(beat.payload.get("steps", [])[:3]):
        num, title, desc = step[0], step[1], step[2]
        cy = y + s_idx * (card_h + gap)
        col, col_hex = cols[s_idx % 3], hexes[s_idx % 3]
        canvas.draw_rounded_rect(SAFE_LEFT, cy, SAFE_WIDTH, card_h, 24, PALETTE["surface"], PALETTE["border"], border_px=2)
        canvas.draw_rounded_rect(SAFE_LEFT + 24, cy + 26, 76, 56, 14, PALETTE["surface_code"], col, border_px=2)
        layers.append(TextLayer(text=str(num), x=SAFE_LEFT + 44, y=cy + 39, fontsize=30, color_hex=col_hex, font_role="bold"))
        layers.append(TextLayer(text=str(title), x=SAFE_LEFT + 122, y=cy + 36, fontsize=34, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        dy = cy + 104
        for dline in wrap_for_box(str(desc), SAFE_WIDTH - 64, 28)[:3]:
            layers.append(TextLayer(text=dline, x=SAFE_LEFT + 28, y=dy, fontsize=28, color_hex=PALETTE_HEX["text_secondary"], font_role="regular"))
            dy += 38

    return tuple(layers)


def _render_flow_boxes_card(canvas: PurePngCanvas, beat: BeatSpec, idx: int, total: int) -> tuple[TextLayer, ...]:
    layers: list[TextLayer] = []
    y = _draw_body_header(canvas, layers, idx, total, beat.kicker)

    for line in wrap_for_box(beat.headline, SAFE_WIDTH, 48)[:2]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT, y=y, fontsize=48, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        y += 58
    y += 30

    nodes = beat.payload.get("nodes", [])[:3]
    box_h, arrow_gap = 200, 72
    cols = [PALETTE["amber"], PALETTE["accent"], PALETTE["emerald"]]
    hexes = [PALETTE_HEX["amber"], PALETTE_HEX["accent"], PALETTE_HEX["emerald"]]

    for n_idx, node in enumerate(nodes):
        tag, title, detail = str(node[0]), str(node[1]), str(node[2])
        ny = y + n_idx * (box_h + arrow_gap)
        col, col_hex = cols[n_idx % 3], hexes[n_idx % 3]
        canvas.draw_rounded_rect(SAFE_LEFT, ny, SAFE_WIDTH, box_h, 24, PALETTE["surface"], col, border_px=2)
        tag_w = max(160, len(tag) * 16 + 44)
        canvas.draw_rounded_rect(SAFE_LEFT + 24, ny + 22, tag_w, 38, 19, PALETTE["surface_code"], col, border_px=1)
        layers.append(TextLayer(text=tag, x=SAFE_LEFT + 42, y=ny + 30, fontsize=20, color_hex=col_hex, font_role="bold"))
        layers.append(TextLayer(text=title, x=SAFE_LEFT + 24, y=ny + 78, fontsize=36, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        layers.append(TextLayer(text=detail, x=SAFE_LEFT + 24, y=ny + 130, fontsize=28, color_hex=PALETTE_HEX["text_secondary"], font_role="regular"))
        if n_idx < len(nodes) - 1:
            canvas.draw_down_arrow(SAFE_LEFT + SAFE_WIDTH // 2, ny + box_h + 8, ny + box_h + arrow_gap - 8, PALETTE["text_muted"])

    return tuple(layers)


def _render_cta_card(canvas: PurePngCanvas, beat: BeatSpec, idx: int, total: int) -> tuple[TextLayer, ...]:
    layers: list[TextLayer] = []
    y = _draw_body_header(canvas, layers, idx, total, beat.kicker)

    card_y = y + 90
    canvas.draw_rounded_rect(SAFE_LEFT, card_y, SAFE_WIDTH, 500, 30, PALETTE["surface"], PALETTE["accent"], border_px=2)

    hy = card_y + 48
    for line in wrap_for_box(beat.headline, SAFE_WIDTH - 72, 52)[:2]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT + 36, y=hy, fontsize=52, color_hex=PALETTE_HEX["text_primary"], font_role="bold"))
        hy += 64

    badge_text = str(beat.payload.get("badge_text", "Follow for more"))
    badge_y = card_y + 210
    canvas.draw_rounded_rect(SAFE_LEFT + 36, badge_y, SAFE_WIDTH - 72, 114, 20, PALETTE["accent_soft"], PALETTE["accent"], border_px=2)
    layers.append(TextLayer(text=badge_text, x=SAFE_LEFT + 68, y=badge_y + 34, fontsize=44, color_hex=PALETTE_HEX["accent"], font_role="bold"))

    sy = badge_y + 148
    for line in wrap_for_box(beat.payload.get("subtext", ""), SAFE_WIDTH - 72, 29)[:2]:
        layers.append(TextLayer(text=line, x=SAFE_LEFT + 36, y=sy, fontsize=29, color_hex=PALETTE_HEX["text_secondary"], font_role="regular"))
        sy += 40

    if beat.payload.get("loop_note"):
        layers.append(TextLayer(text=beat.payload["loop_note"], x=SAFE_LEFT + 12, y=card_y + 544, fontsize=25, color_hex=PALETTE_HEX["text_muted"], font_role="mono"))

    return tuple(layers)


def stage_render_cards(plan: DirectorPlan, work_dir: Path) -> list[RenderedCard]:
    cards: list[RenderedCard] = []
    total = len(plan.beats)
    chrome_grad_path = work_dir / "chrome_grad.png"
    grad_canvas = PurePngCanvas(WIDTH, HEIGHT)
    grad_canvas.fill_metallic_chrome_gradient()
    grad_canvas.write_png(chrome_grad_path)

    for idx, beat in enumerate(plan.beats):
        canvas = PurePngCanvas(WIDTH, HEIGHT)
        if beat.card_type == "hook":
            canvas.draw_moody_skyline_backdrop(dim_strength=0.14)
            layers = _render_hook_card(canvas, beat)
        elif beat.card_type == "before_after":
            canvas.draw_moody_skyline_backdrop(dim_strength=0.80)
            layers = _render_before_after_card(canvas, beat, idx, total)
        elif beat.card_type == "three_step":
            canvas.draw_moody_skyline_backdrop(dim_strength=0.80)
            layers = _render_three_step_card(canvas, beat, idx, total)
        elif beat.card_type == "flow_boxes":
            canvas.draw_moody_skyline_backdrop(dim_strength=0.80)
            layers = _render_flow_boxes_card(canvas, beat, idx, total)
        elif beat.card_type == "cta":
            canvas.draw_moody_skyline_backdrop(dim_strength=0.62)
            layers = _render_cta_card(canvas, beat, idx, total)
        else:
            raise ValueError(f"Unsupported card_type: {beat.card_type}")

        png_path = work_dir / f"card_{idx:02d}_{beat.beat_id}.png"
        canvas.write_png(png_path)
        has_chrome = any(layer.chrome for layer in layers)
        cards.append(
            RenderedCard(
                beat=beat,
                png_path=png_path,
                chrome_grad_path=chrome_grad_path if has_chrome else None,
                text_layers=layers,
                frames=dec_frames(beat.duration_sec),
            )
        )
    return cards


# ---------------------------------------------------------------------------
# FFmpeg Rendering, Chrome Text Compositing & Post-Layer
# ---------------------------------------------------------------------------

def _discover_fonts() -> dict[str, str | None]:
    candidates = {
        "bold": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
            Path("/System/Library/Fonts/Helvetica.ttc"),
        ],
        "regular": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/System/Library/Fonts/Helvetica.ttc"),
        ],
        "italic_serif": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"),
            Path("/System/Library/Fonts/Times.ttc"),
        ],
        "mono": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
            Path("/System/Library/Fonts/Menlo.ttc"),
        ],
    }
    out: dict[str, str | None] = {}
    for role, paths in candidates.items():
        out[role] = next((str(p) for p in paths if p.exists()), None)
    return out


def _esc_ff(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{proc.stderr.strip()}")


def _motion_expr(motion: str, frames: int) -> tuple[str, str, str]:
    d1 = max(1, frames - 1)
    if motion == "zoom_out":
        return f"1.05-0.05*(on/{d1})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "pan_up":
        return "1.04", "iw/2-(iw/zoom/2)", f"clip(ih/2-(ih/zoom/2)+(1-(on/{d1}))*22-11,0,ih-ih/zoom)"
    if motion == "pan_drift":
        return f"1.03+0.03*(on/{d1})", f"clip(iw/2-(iw/zoom/2)+sin((on/{d1})*PI)*14,0,iw-iw/zoom)", "ih/2-(ih/zoom/2)"
    return f"1+0.05*(on/{d1})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"


def _font_opt(fonts: dict[str, str | None], role: str) -> str:
    fp = fonts.get(role)
    if fp:
        return f"fontfile={_esc_ff(fp)}"
    if role == "mono":
        return "font=Monospace"
    if role == "italic_serif":
        return "font=Serif"
    return "font=Sans"


def _render_single_beat_clip(card: RenderedCard, idx: int, work_dir: Path, fonts: dict[str, str | None]) -> Path:
    normal_layers = [l for l in card.text_layers if not l.chrome]
    chrome_layers = [l for l in card.text_layers if l.chrome]

    base_filters: list[str] = []
    mask_filters: list[str] = []

    # Drop shadows on base for chrome text
    for c_idx, layer in enumerate(chrome_layers):
        txt_file = work_dir / f"txt_{idx:02d}_c{c_idx:02d}.txt"
        txt_file.write_text(layer.text, encoding="utf-8")
        x_expr = "(w-text_w)/2+4" if layer.align == "center" else str(layer.x + 4)
        base_filters.append(
            f"drawtext={_font_opt(fonts, layer.font_role)}:"
            f"textfile={_esc_ff(str(txt_file))}:reload=0:"
            f"fontsize={layer.fontsize}:fontcolor=black@0.72:x={x_expr}:y={layer.y + 6}"
        )
        mx_expr = "(w-text_w)/2" if layer.align == "center" else str(layer.x)
        mask_filters.append(
            f"drawtext={_font_opt(fonts, layer.font_role)}:"
            f"textfile={_esc_ff(str(txt_file))}:reload=0:"
            f"fontsize={layer.fontsize}:fontcolor=white:x={mx_expr}:y={layer.y}"
        )

    for t_idx, layer in enumerate(normal_layers):
        txt_file = work_dir / f"txt_{idx:02d}_{t_idx:02d}.txt"
        txt_file.write_text(layer.text, encoding="utf-8")
        x_expr = "(w-text_w)/2" if layer.align == "center" else str(layer.x)
        base_filters.append(
            f"drawtext={_font_opt(fonts, layer.font_role)}:"
            f"textfile={_esc_ff(str(txt_file))}:reload=0:"
            f"fontsize={layer.fontsize}:fontcolor={layer.color_hex}:x={x_expr}:y={layer.y}"
        )

    z_expr, x_expr, y_expr = _motion_expr(card.beat.motion, card.frames)
    motion_chain = (
        f"scale=3240:5760:flags=lanczos,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={card.frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"setsar=1,format=yuv420p"
    )

    clip_path = work_dir / f"beat_{idx:02d}.mp4"
    script_path = work_dir / f"beat_{idx:02d}.ffscript"

    if chrome_layers and card.chrome_grad_path is not None:
        base_chain = "[0:v]" + ",".join(base_filters) + "[base]" if base_filters else "[0:v]copy[base]"
        mask_chain = "[2:v]format=gray," + ",".join(mask_filters) + "[mask]"
        full_graph = ";\n".join(
            [
                base_chain,
                "[1:v]format=rgba[grad]",
                mask_chain,
                "[grad][mask]alphamerge[chrome_txt]",
                "[base][chrome_txt]overlay=0:0[comp]",
                f"[comp]{motion_chain}[vout]",
            ]
        )
        script_path.write_text(full_graph, encoding="utf-8")
        _run_ffmpeg(
            [
                "-i", str(card.png_path),
                "-i", str(card.chrome_grad_path),
                "-f", "lavfi", "-i", f"color=c=black:s={WIDTH}x{HEIGHT}:d=1",
                "-filter_complex_script", str(script_path),
                "-map", "[vout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-an",
                str(clip_path),
            ]
        )
    else:
        vf_str = (",".join(base_filters) + "," if base_filters else "") + motion_chain
        script_path.write_text(vf_str, encoding="utf-8")
        _run_ffmpeg(
            [
                "-i", str(card.png_path),
                "-filter_script:v", str(script_path),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-an",
                str(clip_path),
            ]
        )

    return clip_path


def stage_assemble_video(
    plan: DirectorPlan,
    cards: list[RenderedCard],
    work_dir: Path,
    final_mp4: Path,
    audio_file: Path | None,
    no_audio: bool,
) -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH")

    fonts = _discover_fonts()
    beat_clips = [_render_single_beat_clip(card, idx, work_dir, fonts) for idx, card in enumerate(cards)]

    cmd_inputs: list[str] = []
    for clip in beat_clips:
        cmd_inputs.extend(["-i", str(clip)])

    filter_parts: list[str] = [
        f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS},setsar=1[v{i}]" for i in range(len(beat_clips))
    ]

    if len(beat_clips) == 1:
        v_chain_out = "v0"
    else:
        prev = "v0"
        running = Decimal(cards[0].frames) / Decimal(FPS)
        for i in range(1, len(beat_clips)):
            offset = (running - plan.xfade_sec).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            nxt = f"vx{i}"
            filter_parts.append(
                f"[{prev}][v{i}]xfade=transition=fade:duration={fmt_dec(plan.xfade_sec)}:offset={fmt_dec(offset)}[{nxt}]"
            )
            running = running + (Decimal(cards[i].frames) / Decimal(FPS)) - plan.xfade_sec
            prev = nxt
        v_chain_out = prev

    filter_parts.append(
        f"[{v_chain_out}]vignette=angle=PI/5,noise=alls=3:allf=t+u,fps={FPS},setsar=1,format=yuv420p[vout]"
    )

    total_str = fmt_dec(plan.total_duration_sec)
    fade_out_start = fmt_dec(max(Decimal("0"), plan.total_duration_sec - Decimal("0.35")))
    map_args = ["-map", "[vout]"]
    audio_codec_args: list[str] = []

    if not no_audio:
        a_idx = len(beat_clips)
        if audio_file is not None and audio_file.exists():
            cmd_inputs.extend(["-stream_loop", "-1", "-i", str(audio_file)])
            filter_parts.append(
                f"[{a_idx}:a]atrim=0:{total_str},asetpts=PTS-STARTPTS,"
                f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_start}:d=0.35,"
                f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
        else:
            # Moody lo-fi ambient bed (normalized with loudnorm at -18 LUFS)
            cmd_inputs.extend(
                [
                    "-f", "lavfi", "-i", f"anoisesrc=color=pink:amplitude=0.05:sample_rate=48000:duration={total_str}",
                    "-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={total_str}",
                    "-f", "lavfi", "-i", f"sine=frequency=164.81:sample_rate=48000:duration={total_str}",
                ]
            )
            filter_parts.append(
                f"[{a_idx}:a]lowpass=f=360,volume=0.50[apink];"
                f"[{a_idx + 1}:a]lowpass=f=220,volume=0.14[as1];"
                f"[{a_idx + 2}:a]lowpass=f=260,volume=0.10[as2];"
                f"[apink][as1][as2]amix=inputs=3:duration=shortest,"
                f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_start}:d=0.35,"
                f"loudnorm=I=-18:TP=-1.5:LRA=11[aout]"
            )
        map_args.extend(["-map", "[aout]"])
        audio_codec_args = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]

    graph_script = work_dir / "stitch.ffscript"
    graph_script.write_text(";\n".join(filter_parts), encoding="utf-8")

    tmp_mp4 = work_dir / "final_reel.tmp.mp4"
    _run_ffmpeg(
        [
            *cmd_inputs,
            "-filter_complex_script", str(graph_script),
            *map_args,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            *audio_codec_args,
            "-t", total_str,
            str(tmp_mp4),
        ]
    )
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp_mp4), str(final_mp4))


# ---------------------------------------------------------------------------
# Caption, Manifest & Idempotent 2-Hour AEDT Cron Guard
# ---------------------------------------------------------------------------

def now_aedt() -> datetime:
    return datetime.now(AEDT)


def build_2h_slot_key(dt_aedt: datetime) -> str:
    """Aligns 2h AEDT slot centered on odd-hour ticks (e.g. 11:11, 13:11) for delay tolerance."""
    shifted = dt_aedt - timedelta(hours=1)
    bucket_start_hour = ((shifted.hour // 2) * 2 + 1) % 24
    return f"{shifted.strftime('%Y-%m-%d')}-H{bucket_start_hour:02d}-AEDT"


def build_caption_and_comment(topic: TopicSpec) -> tuple[str, str]:
    takeaways = [f"• {b.headline}" for b in topic.beats if b.card_type in ("before_after", "three_step", "flow_boxes")]
    bullets = "\n".join(takeaways[:3])

    if topic.cta_mode == "follow_for_more":
        cta_line = "Save this breakdown & follow for more faceless AI + digital product systems."
        comment_line = "Save this for later and follow for more daily 90-minute systems."
    else:
        cta_line = "Save this breakdown & grab the templates at the link in my bio."
        comment_line = "Link in my bio for the templates and 90-minute launch systems."

    tags = " ".join(topic.hashtags[:MAX_IG_HASHTAGS])
    caption = f"{topic.hook}\n\n{bullets}\n\n{cta_line}\n\n{tags}".strip()
    return caption, comment_line


def compute_content_hash(topic: TopicSpec) -> str:
    canonical = {
        "slug": topic.slug,
        "hook": topic.hook,
        "cta_mode": topic.cta_mode,
        "beats": [
            {
                "beat_id": b.beat_id,
                "card_type": b.card_type,
                "duration_sec": fmt_dec(b.duration_sec, "0.01"),
                "headline": b.headline,
                "payload": b.payload,
            }
            for b in topic.beats
        ],
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def stage_plan_topic(topic: TopicSpec, dt_aedt: datetime, llm_meta: dict[str, Any]) -> DirectorPlan:
    beat_sum = sum((b.duration_sec for b in topic.beats), Decimal("0"))
    total_dur = (beat_sum - XFADE_SEC * Decimal(max(0, len(topic.beats) - 1))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    caption, _ = build_caption_and_comment(topic)
    return DirectorPlan(
        topic_slug=topic.slug,
        hook=topic.hook,
        cta_mode=topic.cta_mode,
        cta_keyword=topic.cta_keyword,
        caption=caption,
        beats=topic.beats,
        xfade_sec=XFADE_SEC,
        total_duration_sec=total_dur,
        content_hash=compute_content_hash(topic),
        aedt_timestamp=dt_aedt.isoformat(timespec="seconds"),
        slot_key=build_2h_slot_key(dt_aedt),
        llm_meta=llm_meta,
    )


def check_and_record_cron_state(state_file: Path, slot_key: str, force: bool) -> dict[str, Any]:
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {"slots": {}}
    else:
        state = {"slots": {}}

    if not force and state.get("slots", {}).get(slot_key, {}).get("status") == "completed":
        return {"skip": True, "state": state}
    return {"skip": False, "state": state}


def mark_cron_completed(state_file: Path, state: dict[str, Any], plan: DirectorPlan) -> None:
    slots = state.setdefault("slots", {})
    slots[plan.slot_key] = {
        "status": "completed",
        "aedt_timestamp": plan.aedt_timestamp,
        "topic_slug": plan.topic_slug,
        "cta_mode": plan.cta_mode,
        "content_hash": plan.content_hash,
    }
    if len(slots) > 48:
        for old in sorted(slots.keys())[:-48]:
            slots.pop(old, None)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def write_manifest(plan: DirectorPlan, manifest_path: Path, audio_mode: str, final_mp4: Path) -> dict[str, Any]:
    _, comment_msg = build_caption_and_comment(
        TopicSpec(plan.topic_slug, plan.hook, plan.cta_mode, plan.cta_keyword, (), plan.beats)
    )
    beats_summary: list[dict[str, Any]] = []
    cursor = Decimal("0")
    for idx, beat in enumerate(plan.beats):
        start_s = cursor
        end_s = cursor + beat.duration_sec
        beats_summary.append(
            {
                "beat_id": beat.beat_id,
                "card_type": beat.card_type,
                "headline": beat.headline,
                "motion": beat.motion,
                "duration_sec": fmt_dec(beat.duration_sec, "0.01"),
                "start_sec": fmt_dec(start_s, "0.01"),
                "end_sec": fmt_dec(end_s, "0.01"),
            }
        )
        cursor = end_s - (plan.xfade_sec if idx < len(plan.beats) - 1 else Decimal("0"))

    payload: dict[str, Any] = {
        "hook": plan.hook,
        "beats": beats_summary,
        "caption": plan.caption,
        "comment_msg": comment_msg,
        "cta_mode": plan.cta_mode,
        "cta_keyword": plan.cta_keyword,
        "content_hash": plan.content_hash,
        "aedt_timestamp": plan.aedt_timestamp,
        "slot_key": plan.slot_key,
        "topic_slug": plan.topic_slug,
        "duration_sec": fmt_dec(plan.total_duration_sec, "0.01"),
        "resolution": f"{WIDTH}x{HEIGHT}",
        "fps": FPS,
        "audio_mode": audio_mode,
        "llm_meta": plan.llm_meta,
        "output_video": final_mp4.name,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Instagram Graph API Publisher (Isolated for ReelsAestheticHowTo)
# ---------------------------------------------------------------------------

def _http_json(url: str, method: str = "GET", form_data: dict[str, str] | None = None, timeout: int = 30) -> dict[str, Any]:
    data_bytes = None
    if form_data is not None:
        from urllib.parse import urlencode
        data_bytes = urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(url, data=data_bytes, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"error": {"http_status": exc.code, "body": body[:300]}}


def _wait_for_cdn(url: str, max_retries: int = 12, delay: int = 5) -> None:
    print(f"Checking GitHub Raw CDN availability: {url}")
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(url, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                clen = int(resp.headers.get("Content-Length", "0"))
                if resp.status == 200 and clen > 10_000:
                    print("CDN URL verified and ready for Meta ingestion.")
                    return
        except Exception:
            pass
        print(f"Waiting for CDN propagation... ({attempt}/{max_retries})")
        time.sleep(delay)
    raise TimeoutError(f"Video URL did not propagate on CDN: {url}")


def stage_publish_to_ig(output_dir: Path) -> None:
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    if not access_token or not ig_user_id:
        raise ValueError("IG_ACCESS_TOKEN or IG_USER_ID environment variables are missing.")

    video_path = output_dir / "final_reel.mp4"
    manifest_path = output_dir / "manifest.json"
    if not video_path.exists() or video_path.stat().st_size < 10_000:
        raise FileNotFoundError(f"Invalid or missing final_reel.mp4 at: {video_path}")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest.json at: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if any(marker in json.dumps(manifest).lower() for marker in WATERMARK_BLOCKLIST):
        raise ValueError("Blocked potentially watermarked metadata marker.")

    repo = os.getenv("GITHUB_REPOSITORY", "samsivaji1297-byte/FMMediaEnterprises-Hub")
    video_url = f"https://raw.githubusercontent.com/{repo}/main/DistributionPlatforms/Instagram/ReelsAestheticHowTo/final_reel.mp4"
    _wait_for_cdn(video_url)

    container_url = f"https://graph.facebook.com/v19.0/{ig_user_id}/media"
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": manifest["caption"],
        "share_to_feed": "true",
        "thumb_offset": "0",
        "access_token": access_token,
    }

    resp: dict[str, Any] = {}
    for attempt in range(1, 4):
        resp = _http_json(container_url, method="POST", form_data=payload, timeout=30)
        if "id" in resp:
            break
        print(f"Transient Meta API error; retrying in 10s ({attempt}/3): {resp}")
        time.sleep(10)
    if "id" not in resp:
        raise RuntimeError(f"Failed to create IG Reel container: {resp}")

    creation_id = resp["id"]
    status_url = f"https://graph.facebook.com/v19.0/{creation_id}?fields=status_code,status&access_token={access_token}"
    for attempt in range(1, 16):
        sres = _http_json(status_url, method="GET", timeout=15)
        if sres.get("status_code") == "FINISHED":
            break
        if sres.get("status_code") == "ERROR":
            raise RuntimeError(f"Meta Reel processing failed: {sres}")
        print(f"Meta processing container... ({attempt}/15)")
        time.sleep(10)
    else:
        raise TimeoutError("Meta Reel container timed out.")

    time.sleep(10)
    pub_resp = _http_json(
        f"https://graph.facebook.com/v19.0/{ig_user_id}/media_publish",
        method="POST",
        form_data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    if "id" not in pub_resp:
        raise RuntimeError(f"Failed to publish IG Reel: {pub_resp}")

    media_id = pub_resp["id"]
    print(f"Published Aesthetic How-To Reel! IG Post ID: {media_id}")

    comment_msg = manifest.get("comment_msg", "")
    if comment_msg:
        cres = _http_json(
            f"https://graph.facebook.com/v19.0/{media_id}/comments",
            method="POST",
            form_data={"message": comment_msg, "access_token": access_token},
            timeout=15,
        )
        print(f"Engagement comment response: {cres}")

    summary_file = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as fh:
            fh.write(
                "\n".join(
                    [
                        "### Aesthetic How-To Reel Published",
                        "| Field | Value |",
                        "|---|---|",
                        f"| **IG Post ID** | `{media_id}` |",
                        f"| **Hook** | {manifest.get('hook')} |",
                        f"| **CTA Mode** | `{manifest.get('cta_mode')}` |",
                        f"| **Duration** | {manifest.get('duration_sec')}s |",
                        f"| **Slot AEDT** | `{manifest.get('slot_key')}` |",
                        "",
                    ]
                )
            )


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Aesthetic How-To Reels Engine (Generate + Publish)")
    p.add_argument("--mode", choices=["generate", "publish"], default="generate", help="Run generation or IG publishing")
    p.add_argument("--output-dir", type=Path, default=STAGING_DIR, help="Staging output folder")
    p.add_argument("--preset-index", type=int, default=None, help="Force curated preset index (0-3)")
    p.add_argument("--no-llm", action="store_true", help="Use curated presets directly without calling llm_router")
    p.add_argument("--preferred-tier", choices=["gemini", "groq", "openrouter"], default="gemini")
    p.add_argument("--cta-mode", choices=["follow_for_more", "link_in_bio"], default=None, help="Override rotated CTA mode")
    p.add_argument("--audio", type=Path, default=None, help="Optional custom audio file (trimmed/looped + loudnorm)")
    p.add_argument("--no-audio", action="store_true", help="Omit audio stream entirely")
    p.add_argument("--force", action="store_true", help="Bypass 2-hour AEDT idempotent cron guard")
    p.add_argument("--plan-only", action="store_true", help="Write manifest.json only without FFmpeg render")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.mode == "publish":
        stage_publish_to_ig(args.output_dir)
        return 0

    dt_aedt = now_aedt()
    slot_key = build_2h_slot_key(dt_aedt)
    state_file = args.output_dir / "cron_state.json"
    history_file = args.output_dir / "topic_history.json"

    guard_res = check_and_record_cron_state(state_file, slot_key, args.force)
    if guard_res["skip"]:
        print(json.dumps({"skipped": True, "reason": "idempotent_2h_aedt_guard", "slot_key": slot_key}))
        return 0

    topic, llm_meta = resolve_topic_and_cta(
        dt_aedt=dt_aedt,
        history_path=history_file,
        preset_index=args.preset_index,
        use_llm=not args.no_llm,
        preferred_tier=args.preferred_tier,
        forced_cta=args.cta_mode,
    )
    plan = stage_plan_topic(topic, dt_aedt, llm_meta)

    final_mp4 = args.output_dir / "final_reel.mp4"
    manifest_path = args.output_dir / "manifest.json"
    audio_mode = "none" if args.no_audio else ("file_loudnorm" if args.audio else "ambient_loudnorm")

    if args.plan_only:
        manifest = write_manifest(plan, manifest_path, audio_mode, final_mp4)
        print(json.dumps({"planned_only": True, "manifest": manifest}, indent=2))
        return 0

    with tempfile.TemporaryDirectory(prefix="aesthetic_reel_", dir="/tmp") as tmp:
        work_dir = Path(tmp)
        cards = stage_render_cards(plan, work_dir)
        stage_assemble_video(
            plan=plan,
            cards=cards,
            work_dir=work_dir,
            final_mp4=final_mp4,
            audio_file=args.audio,
            no_audio=args.no_audio,
        )

    manifest = write_manifest(plan, manifest_path, audio_mode, final_mp4)
    mark_cron_completed(state_file, guard_res["state"], plan)
    _save_history(
        history_file,
        {
            "aedt_timestamp": plan.aedt_timestamp,
            "slot_key": plan.slot_key,
            "slug": plan.topic_slug,
            "hook": plan.hook,
            "cta_mode": plan.cta_mode,
        },
    )
    print(json.dumps({"skipped": False, "final_reel": str(final_mp4), "manifest": manifest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

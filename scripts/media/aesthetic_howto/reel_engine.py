#!/usr/bin/env python3
"""
Kallaway-Style Voiced Visual Explainer Reels Engine & Publisher
Location: scripts/media/aesthetic_howto/reel_engine.py
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, getcontext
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

try:
    import edge_tts
except ImportError:
    edge_tts = None

getcontext().prec = 28
AEDT = timezone(timedelta(hours=11), name="AEDT")

WIDTH, HEIGHT, FPS = 1080, 1920, 30
XFADE_SEC = Decimal("0.25")
VOICE_NAME = "en-US-AndrewNeural"
VOICE_RATE = "+10%"
SAFE_LEFT, SAFE_RIGHT, SAFE_TOP = 84, 936, 252
SAFE_WIDTH = SAFE_RIGHT - SAFE_LEFT  # 852px
CAPTION_Y = 1265

KNOWN_COMPOUND_BRANDS = {
    "ChatGPT", "OpenAI", "YouTube", "TikTok", "GitHub", "JavaScript",
    "TypeScript", "PayPal", "LinkedIn", "WordPress", "iOS", "macOS",
}


def resolve_project_root() -> Path:
    cur = Path(__file__).resolve()
    for p in cur.parents:
        if (p / "scripts" / "core" / "llm_router.py").exists() or (p / ".github").exists():
            return p
    return cur.parents[3] if len(cur.parents) >= 4 else cur.parent


PROJECT_ROOT = resolve_project_root()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

STAGING_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Instagram" / "ReelsAestheticHowTo"
WATERMARK_BLOCKLIST = ("tiktok", "capcut", "snaptik", "watermark", "repost", "musically")

PAL: dict[str, tuple[int, int, int]] = {
    "sky_top": (12, 18, 28), "sky_mid": (32, 44, 62), "ground_bot": (6, 8, 12),
    "tower_far": (22, 30, 44), "tower_mid": (13, 18, 28), "tower_near": (8, 11, 17),
    "grid_bg": (10, 13, 20), "grid_line": (24, 31, 46),
    "surface": (17, 23, 36), "surface_alt": (26, 34, 52), "code": (10, 14, 22),
    "border": (58, 70, 96), "accent": (148, 197, 255), "accent_soft": (22, 44, 74),
    "emerald": (52, 211, 153), "emerald_bg": (14, 46, 38),
    "pink": (255, 144, 232), "amber": (251, 191, 36), "violet": (167, 139, 250),
    "txt": (248, 250, 252), "sub": (196, 206, 224), "muted": (128, 142, 168),
}
HEX = {k: "#{:02X}{:02X}{:02X}".format(*v) for k, v in PAL.items()}


@dataclass(frozen=True)
class BeatSpec:
    beat_id: str
    card_type: str
    min_duration_sec: Decimal
    motion: str
    kicker: str
    headline: str
    voiceover: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class TopicSpec:
    slug: str
    hook: str
    cta_mode: str
    cta_keyword: str
    hashtags: tuple[str, ...]
    beats: tuple[BeatSpec, ...]


@dataclass(frozen=True)
class TextLayer:
    text: str
    x: int
    y: int
    fontsize: int
    color_hex: str
    font_role: str = "regular"
    align: str = "left"


@dataclass(frozen=True)
class Sprite:
    png_path: Path
    x: int
    y: int
    enter_sec: Decimal
    slide_px: int = 32
    fade_sec: Decimal = Decimal("0.18")
    slide_sec: Decimal = Decimal("0.24")


@dataclass(frozen=True)
class CursorMove:
    t_start: Decimal
    t_arrive: Decimal
    x0: int
    y0: int
    x1: int
    y1: int
    click_sec: Decimal | None = None
    ripple_rgb: tuple[int, int, int] = (148, 197, 255)


@dataclass(frozen=True)
class TypingLine:
    text: str
    x: int
    y: int
    fontsize: int
    start_sec: Decimal
    end_sec: Decimal


@dataclass(frozen=True)
class CaptionChunk:
    text: str
    start_sec: Decimal
    end_sec: Decimal


@dataclass(frozen=True)
class SceneVoice:
    audio_path: Path | None
    duration_sec: Decimal
    captions: tuple[CaptionChunk, ...]


@dataclass(frozen=True)
class RenderedCard:
    beat: BeatSpec
    bg_png: Path
    frames: int
    duration_sec: Decimal
    voice: SceneVoice
    header_texts: tuple[TextLayer, ...]
    sprites: tuple[Sprite, ...]
    cursor_moves: tuple[CursorMove, ...]
    typing_lines: tuple[TypingLine, ...]
    chrome_lines: tuple[TextLayer, ...] = ()
    chrome_box_y: int = 615
    chrome_box_h: int = 300


@dataclass(frozen=True)
class DirectorPlan:
    topic_slug: str
    hook: str
    cta_mode: str
    cta_keyword: str
    caption: str
    beats: tuple[BeatSpec, ...]
    xfade_sec: Decimal
    content_hash: str
    aedt_timestamp: str
    slot_key: str
    llm_meta: dict[str, Any]


def _clean_text(raw: str, keep_newlines: bool = False) -> str:
    """Fix literal \\n, collapse spaces, and split accidental CamelCase joins like FacelessBusiness."""
    txt = str(raw or "").replace("\\n", "\n")

    def _split_tok(m: re.Match[str]) -> str:
        tok = m.group(0)
        if tok in KNOWN_COMPOUND_BRANDS or tok.startswith("#") or "://" in tok or "." in tok or "_" in tok:
            return tok
        return re.sub(r"([a-z])([A-Z])", r"\1 \2", tok)

    txt = re.sub(r"[A-Za-z0-9#./:_-]+", _split_tok, txt)
    if keep_newlines:
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.splitlines()]
        return "\n".join(ln for ln in lines if ln)
    return re.sub(r"\s+", " ", txt).strip()


def curated_presets() -> list[dict[str, Any]]:
    return [
        {
            "slug": "claude-and-gumroad-from-zero",
            "hook": "How to get started with Claude & Gumroad from zero",
            "eyebrow": "How to get started with",
            "chrome_title": "Claude &\nGumroad",
            "italic_sub": "from zero",
            "icons": ["claude", "gumroad"],
            "hook_voiceover": "Here is how to launch your first digital product from zero using Claude and Gumroad.",
            "hashtags": ["#ClaudeAI", "#Gumroad", "#DigitalProducts", "#FacelessCreator", "#SoloBuilder"],
            "beats": [
                {
                    "card_type": "ui_prompt", "kicker": "STEP 01 · PROMPT CLAUDE",
                    "headline": "Generate a specific buyer checklist",
                    "voiceover": "First, ask Claude for a one-page checklist that solves one specific workflow pain.",
                    "payload": {
                        "window_title": "claude.ai — New Project",
                        "prompt_lines": ["Role: Ops Lead. Build a 1-page", "client onboarding checklist", "finished in under 15 minutes."],
                        "btn_label": "Run Prompt",
                        "response_title": "Claude Output · 5-Step Kit Ready",
                        "response_lines": ["01. Intake Form + Scope Guard", "02. Automated Welcome Script", "03. Day-One Kickoff Checklist"],
                    },
                },
                {
                    "card_type": "ui_build", "kicker": "STEP 02 · PACKAGE ASSET",
                    "headline": "Assemble and export a clean PDF",
                    "voiceover": "Next, drop that structure into a one-page template and hit export as a PDF.",
                    "payload": {
                        "window_title": "Asset Builder — Onboarding_Kit.pdf",
                        "blocks": [("HEADER", "15-Min Client Onboarding Kit"), ("STEPS", "5 Action Checkboxes + Scripts"), ("BONUS", "Copy-Paste Welcome Template")],
                        "btn_idle": "Export PDF", "btn_done": "EXPORTED",
                    },
                },
                {
                    "card_type": "ui_publish", "kicker": "STEP 03 · PUBLISH ON GUMROAD",
                    "headline": "Upload, price at $19, go live",
                    "voiceover": "Finally, upload your PDF to Gumroad, set a starter price, and click publish live.",
                    "payload": {
                        "window_title": "gumroad.com/products/new",
                        "product_name": "Client Onboarding Kit", "price": "$19",
                        "file_name": "Onboarding_Kit.pdf attached",
                        "btn_idle": "Publish Product", "btn_done": "LIVE ON GUMROAD",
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
            "hook_voiceover": "Here is how to build and ship a sellable digital product in under ninety minutes.",
            "hashtags": ["#DigitalProducts", "#90MinuteSprint", "#CreatorEconomy", "#Gumroad", "#AIWorkflows"],
            "beats": [
                {
                    "card_type": "ui_prompt", "kicker": "MIN 0-20 · LOCK THE PAIN",
                    "headline": "Compress one pain into a kit",
                    "voiceover": "Minutes zero to twenty: prompt Claude to turn a three-hour task into a ten-minute sheet.",
                    "payload": {
                        "window_title": "claude.ai — Product Scope",
                        "prompt_lines": ["Compress weekly client reporting", "into a 1-page scorecard +", "3 copy-paste AI prompts."],
                        "btn_label": "Generate",
                        "response_title": "Scope Locked · Mini-Tool Ready",
                        "response_lines": ["01. 1-Page KPI Scorecard", "02. 3 Copy-Paste Prompts", "03. Zero Fluff, Fast Result"],
                    },
                },
                {
                    "card_type": "ui_build", "kicker": "MIN 20-65 · BUILD CORE",
                    "headline": "Stack three blocks and export",
                    "voiceover": "Minutes twenty to sixty-five: assemble the quickstart, worked example, and export PDF.",
                    "payload": {
                        "window_title": "Sprint Builder — Weekly_Kit.pdf",
                        "blocks": [("01", "1-Page Quickstart Map"), ("02", "Worked Example + Benchmarks"), ("03", "Copy-Paste Prompt Sheet")],
                        "btn_idle": "Export PDF", "btn_done": "READY TO SHIP",
                    },
                },
                {
                    "card_type": "ui_publish", "kicker": "MIN 65-90 · GO LIVE",
                    "headline": "List the outcome and publish",
                    "voiceover": "Last twenty-five minutes: attach your file, list three outcomes, and hit publish.",
                    "payload": {
                        "window_title": "gumroad.com/checkout",
                        "product_name": "90-Min Reporting Kit", "price": "$15",
                        "file_name": "Weekly_Kit.pdf attached",
                        "btn_idle": "Publish Now", "btn_done": "LIVE IN 90 MIN",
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
            "hook_voiceover": "Stop posting static quotes. Here is how faceless reels actually get views and shares.",
            "hashtags": ["#FacelessContent", "#FacelessMarketing", "#ContentSystems", "#InstagramReels", "#DigitalProducts"],
            "beats": [
                {
                    "card_type": "ui_prompt", "kicker": "01 · SEARCHABLE SCRIPT",
                    "headline": "Script a visual how-to in 3 scenes",
                    "voiceover": "First, give Claude an exact search query and ask for three visual screen actions.",
                    "payload": {
                        "window_title": "claude.ai — Reel Script",
                        "prompt_lines": ["Hook: How to automate invoices", "Show: 3 live UI actions +", "15-second voiceover script."],
                        "btn_label": "Build Script",
                        "response_title": "3-Scene Visual Script Ready",
                        "response_lines": ["01. Search Hook + Icons", "02. Show Steps Happening", "03. Clean Loop + Direct CTA"],
                    },
                },
                {
                    "card_type": "ui_build", "kicker": "02 · VISUAL TIMELINE",
                    "headline": "Pair voice with live UI motion",
                    "voiceover": "Next, pair a crisp voiceover with moving screens, cursor clicks, and synced captions.",
                    "payload": {
                        "window_title": "Timeline — Render_v1.mp4",
                        "blocks": [("VOICE", "Natural Narration (-14 LUFS)"), ("MOTION", "Cursor Clicks + Live Typing"), ("LOOP", "Clean Close Back to Frame 1")],
                        "btn_idle": "Render 1080p", "btn_done": "RENDERED 30FPS",
                    },
                },
                {
                    "card_type": "ui_publish", "kicker": "03 · CONVERT ATTENTION",
                    "headline": "Route viewers to your offer",
                    "voiceover": "Then publish daily and point warm viewers straight to your link in bio or follow CTA.",
                    "payload": {
                        "window_title": "instagram.com/reels/publish",
                        "product_name": "Daily Faceless Funnel", "price": "Auto",
                        "file_name": "final_reel.mp4 ready",
                        "btn_idle": "Share Reel", "btn_done": "PUBLISHED LIVE",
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
            "hook_voiceover": "Want to create digital products from scratch without guessing? Follow this three-step build.",
            "hashtags": ["#CreateDigitalProducts", "#PassiveIncomeSystems", "#Gumroad", "#ClaudeAI", "#SoloCreator"],
            "beats": [
                {
                    "card_type": "ui_prompt", "kicker": "01 · EXTRACT DEMAND",
                    "headline": "Turn real queries into a blueprint",
                    "voiceover": "Step one: take a question buyers already search and have Claude outline the shortcut.",
                    "payload": {
                        "window_title": "claude.ai — Offer Architect",
                        "prompt_lines": ["Query: How to track freelance", "tax deductions easily.", "Output: 1-page tracker spec."],
                        "btn_label": "Run Spec",
                        "response_title": "Product Blueprint Generated",
                        "response_lines": ["01. Auto-Categorized Sheet", "02. Quarterly Tax Formula", "03. 5-Min Setup Walkthrough"],
                    },
                },
                {
                    "card_type": "ui_build", "kicker": "02 · PACKAGE FOR SPEED",
                    "headline": "Deliver a ten-minute win",
                    "voiceover": "Step two: bundle it as a template and checklist so buyers get a win in ten minutes.",
                    "payload": {
                        "window_title": "Kit Studio — Tax_Tracker_Pack",
                        "blocks": [("SHEET", "Plug-and-Play Tracker"), ("GUIDE", "5-Minute Quickstart PDF"), ("PROMPTS", "Receipt Sorting Prompts")],
                        "btn_idle": "Bundle Kit", "btn_done": "KIT BUNDLED",
                    },
                },
                {
                    "card_type": "ui_publish", "kicker": "03 · LAUNCH & ITERATE",
                    "headline": "Publish once, sell every week",
                    "voiceover": "Step three: list it on Gumroad with an outcome title and share a how-to reel.",
                    "payload": {
                        "window_title": "gumroad.com/listings",
                        "product_name": "Freelance Tax Tracker Kit", "price": "$24",
                        "file_name": "Tax_Tracker_Pack.zip",
                        "btn_idle": "Publish Listing", "btn_done": "LIVE & SELLING",
                    },
                },
            ],
        },
    ]


def _load_history(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_history(path: Path, entry: dict[str, Any]) -> None:
    hist = _load_history(path)
    hist.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(hist[-30:], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _build_topic_from_dict(raw: dict[str, Any], cta_mode: str) -> TopicSpec:
    eyebrow = _clean_text(raw.get("eyebrow") or "How to get started with")
    chrome_title = _clean_text(raw.get("chrome_title") or raw.get("hook", "Claude &\nGumroad"), keep_newlines=True)
    italic_sub = _clean_text(raw.get("italic_sub") or "from zero")
    icons = list(raw.get("icons") or ["claude", "gumroad"])[:2]
    hook_txt = _clean_text(raw.get("hook") or f"{eyebrow} {chrome_title.replace(chr(10), ' ')} {italic_sub}")
    hook_vo = _clean_text(raw.get("hook_voiceover") or f"{eyebrow} {chrome_title.replace(chr(10), ' ')} {italic_sub}.")

    hook_beat = BeatSpec(
        beat_id="01_hook", card_type="hook", min_duration_sec=Decimal("2.60"),
        motion="zoom_in", kicker="SEARCH HOOK", headline=hook_txt, voiceover=hook_vo,
        payload={"eyebrow": eyebrow, "chrome_title": chrome_title, "italic_sub": italic_sub, "icons": icons},
    )

    body_beats: list[BeatSpec] = []
    types_cycle = ("ui_prompt", "ui_build", "ui_publish")
    for idx, b in enumerate(raw.get("beats", [])[:3], start=2):
        ctype = str(b.get("card_type", types_cycle[(idx - 2) % 3]))
        if ctype not in types_cycle:
            ctype = types_cycle[(idx - 2) % 3]
        raw_p = dict(b.get("payload", {}))
        # Sanitize all string fields inside payload
        cleaned_p: dict[str, Any] = {}
        for k, v in raw_p.items():
            if isinstance(v, str):
                cleaned_p[k] = _clean_text(v)
            elif isinstance(v, list):
                new_list = []
                for item in v:
                    if isinstance(item, str):
                        new_list.append(_clean_text(item))
                    elif isinstance(item, (list, tuple)):
                        new_list.append([_clean_text(str(x)) for x in item])
                    else:
                        new_list.append(item)
                cleaned_p[k] = new_list
            else:
                cleaned_p[k] = v

        body_beats.append(
            BeatSpec(
                beat_id=f"{idx:02d}_{ctype}", card_type=ctype, min_duration_sec=Decimal("3.40"),
                motion=str(b.get("motion", "zoom_in" if ctype != "ui_build" else "pan_up")),
                kicker=_clean_text(b.get("kicker") or f"STEP 0{idx - 1}"),
                headline=_clean_text(b.get("headline") or "Execute step by step"),
                voiceover=_clean_text(b.get("voiceover") or b.get("headline", "")),
                payload=cleaned_p,
            )
        )

    if cta_mode == "follow_for_more":
        kw = "FOLLOW"
        cta_beat = BeatSpec(
            beat_id="05_cta", card_type="cta", min_duration_sec=Decimal("2.70"), motion="zoom_out",
            kicker="SAVE THIS SYSTEM", headline="Follow for more step-by-step builds",
            voiceover="Save this breakdown and follow for more daily workflows and product systems.",
            payload={"cta_mode": "follow_for_more", "badge_text": "Save + Follow for more",
                     "subtext": "Daily faceless workflows, Claude systems & 90-minute digital product builds."},
        )
    else:
        kw = "BIO"
        cta_beat = BeatSpec(
            beat_id="05_cta", card_type="cta", min_duration_sec=Decimal("2.70"), motion="zoom_out",
            kicker="START TODAY", headline="Grab the templates at the link in bio",
            voiceover="Save this reel and tap the link in my bio to grab the starter templates.",
            payload={"cta_mode": "link_in_bio", "badge_text": "Go to the link in bio",
                     "subtext": "Save this Reel and tap the link in bio for templates, checklists & kits."},
        )

    tags = tuple(str(t) for t in raw.get("hashtags", [])[:5]) or (
        "#FacelessContent", "#DigitalProducts", "#ClaudeAI", "#Gumroad", "#CreatorSystems"
    )
    return TopicSpec(
        slug=re.sub(r"[^a-z0-9-]+", "-", str(raw.get("slug") or "aesthetic-howto").lower()).strip("-") or "aesthetic-howto",
        hook=hook_beat.headline, cta_mode=cta_mode, cta_keyword=kw, hashtags=tags,
        beats=(hook_beat, *body_beats, cta_beat),
    )


def resolve_topic_and_cta(
    dt_aedt: datetime, history_path: Path, preset_index: int | None,
    use_llm: bool, preferred_tier: str, forced_cta: str | None,
) -> tuple[TopicSpec, dict[str, Any]]:
    presets = curated_presets()
    recent_hooks = [str(i.get("hook", "")) for i in _load_history(history_path)]
    slot_num = (dt_aedt.toordinal() * 12) + ((dt_aedt - timedelta(hours=1)).hour // 2)
    cta_mode = forced_cta if forced_cta in ("follow_for_more", "link_in_bio") else (
        "follow_for_more" if slot_num % 2 == 0 else "link_in_bio"
    )
    idx = (preset_index % len(presets)) if preset_index is not None else (slot_num % len(presets))
    seed = presets[idx]

    if use_llm:
        try:
            from scripts.core.llm_router import parse_json_response, route_llm_call
            sys_p = (
                "You are a Kallaway-style faceless Instagram Reels creative director.\n"
                "Return STRICT valid JSON only (no markdown). Focus: faceless content, digital products, "
                "90-minute builds, and Claude + Gumroad from zero.\n"
                "CRITICAL: Always put normal spaces between every word (never join words like FacelessBusiness).\n"
                "Each beat needs a 10-15 word spoken 'voiceover'.\n"
                "chrome_title: 2-4 words split across max 2 lines using \\n (max 11 chars per line). "
                "Icons (pick 2): claude, gumroad, faceless, timer90, product, ai."
            )
            usr_p = json.dumps({
                "seed_hook": seed["hook"],
                "avoid_hooks": recent_hooks[-6:],
                "required_keys": {
                    "slug": "kebab-slug", "hook": "str", "eyebrow": "3-5 words", "chrome_title": "Word1\\nWord2",
                    "italic_sub": "2-4 words", "icons": ["claude", "gumroad"], "hook_voiceover": "12-15 words",
                    "hashtags": ["#Tag1", "#Tag2", "#Tag3", "#Tag4", "#Tag5"],
                    "beats": [
                        {"card_type": "ui_prompt", "kicker": "STEP 01", "headline": "<=36 chars", "voiceover": "12-15 words",
                         "payload": {"window_title": "claude.ai", "prompt_lines": ["line1<=28c", "line2<=28c", "line3<=28c"],
                                     "btn_label": "Run Prompt", "response_title": "Output Ready", "response_lines": ["01. x", "02. y", "03. z"]}},
                        {"card_type": "ui_build", "kicker": "STEP 02", "headline": "<=36 chars", "voiceover": "12-15 words",
                         "payload": {"window_title": "Builder.pdf", "blocks": [["01", "x<=26c"], ["02", "y<=26c"], ["03", "z<=26c"]],
                                     "btn_idle": "Export PDF", "btn_done": "EXPORTED"}},
                        {"card_type": "ui_publish", "kicker": "STEP 03", "headline": "<=36 chars", "voiceover": "12-15 words",
                         "payload": {"window_title": "gumroad.com", "product_name": "<=22c", "price": "$19",
                                     "file_name": "Kit.pdf attached", "btn_idle": "Publish", "btn_done": "LIVE"}},
                    ],
                },
            })
            resp = route_llm_call("aesthetic_howto_kallaway_reel", sys_p, usr_p, preferred_tier=preferred_tier, json_mode=True, temperature=0.35, max_tokens=2800)
            parsed = parse_json_response(resp["text"])
            if isinstance(parsed, dict) and parsed.get("beats"):
                return _build_topic_from_dict(parsed, cta_mode), {
                    "source": "llm_router", "provider": resp["provider"], "model": resp["model"], "latency_ms": resp["latency_ms"]
                }
        except Exception as exc:
            print(f"[WARN] LLM router fallback ({exc})")
            return _build_topic_from_dict(seed, cta_mode), {"source": "curated_fallback", "error": str(exc)[:200]}

    return _build_topic_from_dict(seed, cta_mode), {"source": "curated_preset", "preset_index": idx}


# ---------------------------------------------------------------------------
# Pure-Stdlib PNG Rasterizer
# ---------------------------------------------------------------------------

class PurePngCanvas:
    def __init__(self, width: int, height: int, rgba: bool = False) -> None:
        self.width, self.height, self.rgba = width, height, rgba
        self.bpp = 4 if rgba else 3
        self.stride = 1 + width * self.bpp
        self.buf = bytearray(height * self.stride)

    def _blend(self, x: int, y: int, col: tuple[int, int, int], a: float) -> None:
        if x < 0 or x >= self.width or y < 0 or y >= self.height or a <= 0.0:
            return
        p = y * self.stride + 1 + x * self.bpp
        if not self.rgba:
            if a >= 1.0:
                self.buf[p], self.buf[p + 1], self.buf[p + 2] = col
                return
            inv = 1.0 - a
            self.buf[p] = int(self.buf[p] * inv + col[0] * a)
            self.buf[p + 1] = int(self.buf[p + 1] * inv + col[1] * a)
            self.buf[p + 2] = int(self.buf[p + 2] * inv + col[2] * a)
            return
        sa = min(1.0, max(0.0, a))
        da = self.buf[p + 3] / 255.0
        oa = sa + da * (1.0 - sa)
        if oa <= 1e-6:
            return
        if sa >= 0.999 or da <= 1e-6:
            self.buf[p], self.buf[p + 1], self.buf[p + 2], self.buf[p + 3] = col[0], col[1], col[2], int(round(oa * 255))
            return
        inv = da * (1.0 - sa)
        self.buf[p] = int(round((col[0] * sa + self.buf[p] * inv) / oa))
        self.buf[p + 1] = int(round((col[1] * sa + self.buf[p + 1] * inv) / oa))
        self.buf[p + 2] = int(round((col[2] * sa + self.buf[p + 2] * inv) / oa))
        self.buf[p + 3] = int(round(oa * 255))

    def fill_rect(self, x: int, y: int, w: int, h: int, col: tuple[int, int, int], alpha: int = 255) -> None:
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + w), min(self.height, y + h)
        cw = x1 - x0
        if cw <= 0 or y1 <= y0:
            return
        row = (bytes((*col, alpha)) if self.rgba else bytes(col)) * cw
        for yy in range(y0, y1):
            pos = yy * self.stride + 1 + x0 * self.bpp
            self.buf[pos : pos + cw * self.bpp] = row

    def fill_rect_alpha(self, x: int, y: int, w: int, h: int, col: tuple[int, int, int], a: float) -> None:
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + w), min(self.height, y + h)
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                self._blend(xx, yy, col, a)

    def draw_rounded_rect(self, x: int, y: int, w: int, h: int, r: int, fill: tuple[int, int, int],
                          border: tuple[int, int, int] | None = None, border_px: int = 2) -> None:
        rad = max(0, min(r, w // 2, h // 2))
        if border and border_px > 0:
            self._rounded_aa(x, y, w, h, rad, border)
            self._rounded_aa(x + border_px, y + border_px, w - border_px * 2, h - border_px * 2, max(0, rad - border_px), fill)
        else:
            self._rounded_aa(x, y, w, h, rad, fill)

    def _rounded_aa(self, x: int, y: int, w: int, h: int, r: int, col: tuple[int, int, int]) -> None:
        if w <= 0 or h <= 0:
            return
        if r <= 0:
            self.fill_rect(x, y, w, h, col)
            return
        self.fill_rect(x, y + r, w, h - 2 * r, col)
        self.fill_rect(x + r, y, w - 2 * r, r, col)
        self.fill_rect(x + r, y + h - r, w - 2 * r, r, col)
        for dy in range(r):
            for dx in range(r):
                cov = max(0.0, min(1.0, (r - math.hypot((r - 0.5) - dx, (r - 0.5) - dy)) + 0.5))
                if cov > 0.0:
                    self._blend(x + dx, y + dy, col, cov)
                    self._blend(x + w - 1 - dx, y + dy, col, cov)
                    self._blend(x + dx, y + h - 1 - dy, col, cov)
                    self._blend(x + w - 1 - dx, y + h - 1 - dy, col, cov)

    def draw_circle(self, cx: int, cy: int, rad: int, col: tuple[int, int, int]) -> None:
        for dy in range(-rad - 1, rad + 2):
            for dx in range(-rad - 1, rad + 2):
                cov = max(0.0, min(1.0, (rad - math.hypot(dx, dy)) + 0.5))
                if cov > 0.0:
                    self._blend(cx + dx, cy + dy, col, cov)

    def draw_thick_line(self, x0: float, y0: float, x1: float, y1: float, w: float, col: tuple[int, int, int]) -> None:
        vx, vy = x1 - x0, y1 - y0
        l2 = max(1e-6, vx * vx + vy * vy)
        hw = w / 2.0
        for yy in range(int(math.floor(min(y0, y1) - w)), int(math.ceil(max(y0, y1) + w)) + 1):
            for xx in range(int(math.floor(min(x0, x1) - w)), int(math.ceil(max(x0, x1) + w)) + 1):
                t = max(0.0, min(1.0, ((xx - x0) * vx + (yy - y0) * vy) / l2))
                cov = max(0.0, min(1.0, (hw - math.hypot(xx - (x0 + t * vx), yy - (y0 + t * vy))) + 0.6))
                if cov > 0.0:
                    self._blend(xx, yy, col, cov)

    def draw_chrome_gradient(self) -> None:
        stops = [(0.0, (255, 255, 255)), (0.28, (236, 241, 248)), (0.48, (110, 120, 138)),
                 (0.56, (72, 80, 96)), (0.74, (220, 228, 240)), (1.0, (248, 250, 252))]
        for y in range(self.height):
            t = (y % 160) / 160.0
            col = stops[-1][1]
            for i in range(len(stops) - 1):
                t0, c0 = stops[i]
                t1, c1 = stops[i + 1]
                if t0 <= t <= t1:
                    k = (t - t0) / max(t1 - t0, 1e-6)
                    col = (int(c0[0] + (c1[0] - c0[0]) * k), int(c0[1] + (c1[1] - c0[1]) * k), int(c0[2] + (c1[2] - c0[2]) * k))
                    break
            self.fill_rect(0, y, self.width, 1, col)

    def draw_shimmer_streak(self) -> None:
        for y in range(self.height):
            cx = self.width * 0.5 + (y - self.height * 0.5) * 0.35
            for x in range(self.width):
                d = abs(x - cx) / (self.width * 0.34)
                if d < 1.0:
                    self._blend(x, y, (255, 255, 255), 0.78 * ((1.0 - d * d) ** 2))

    def draw_mouse_cursor(self) -> None:
        poly = [(8.0, 6.0), (8.0, 56.0), (20.0, 44.0), (29.0, 64.0), (37.0, 60.0), (28.0, 41.0), (46.0, 41.0)]

        def _in_poly(px: float, py: float) -> bool:
            ins, j = False, len(poly) - 1
            for i, (xi, yi) in enumerate(poly):
                xj, yj = poly[j]
                if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-9) + xi):
                    ins = not ins
                j = i
            return ins

        def _edge_d(px: float, py: float) -> float:
            best = 1e9
            for i in range(len(poly)):
                x0, y0 = poly[i]
                x1, y1 = poly[(i + 1) % len(poly)]
                vx, vy = x1 - x0, y1 - y0
                t = max(0.0, min(1.0, ((px - x0) * vx + (py - y0) * vy) / max(vx * vx + vy * vy, 1e-9)))
                best = min(best, math.hypot(px - (x0 + t * vx), py - (y0 + t * vy)))
            return best

        for y in range(self.height):
            for x in range(self.width):
                if _in_poly(x - 3.0, y - 4.0) or _edge_d(x - 3.0, y - 4.0) < 2.2:
                    self._blend(x, y, (4, 8, 16), 0.45)
                ins = _in_poly(x + 0.5, y + 0.5)
                d = _edge_d(x + 0.5, y + 0.5)
                if ins:
                    self._blend(x, y, (15, 23, 42) if d < 2.3 else (248, 250, 252), 1.0)
                elif d < 2.6:
                    self._blend(x, y, (15, 23, 42), max(0.0, min(1.0, (2.6 - d) / 1.2)))

    def draw_moody_skyline(self) -> None:
        for y in range(self.height):
            t = y / float(self.height - 1)
            c0, c1 = (PAL["sky_top"], PAL["sky_mid"]) if t < 0.48 else (PAL["sky_mid"], PAL["ground_bot"])
            k = (t / 0.48) if t < 0.48 else ((t - 0.48) / 0.52)
            self.fill_rect(0, y, self.width, 1, (int(c0[0] + (c1[0] - c0[0]) * k), int(c0[1] + (c1[1] - c0[1]) * k), int(c0[2] + (c1[2] - c0[2]) * k)))
        for y in range(520, 1140):
            dist = abs(y - 780) / 360.0
            a = max(0.0, 0.22 * (1.0 - dist * dist))
            if a > 0.005:
                self.fill_rect_alpha(0, y, self.width, 1, (82, 102, 130), a)
        for tx, ty, tw in [(20, 360, 130), (140, 290, 145), (300, 420, 120), (460, 380, 150), (630, 310, 140), (790, 250, 165), (950, 330, 140)]:
            self.fill_rect(tx, ty, tw, 1520 - ty, PAL["tower_far"])
        for tx, ty, tw in [(-10, 440, 160), (170, 510, 140), (350, 470, 135), (550, 500, 150), (730, 420, 170), (920, 390, 175)]:
            self.fill_rect(tx, ty, tw, 1560 - ty, PAL["tower_mid"])
        for tx, ty, tw in [(0, 590, 125), (150, 680, 110), (840, 620, 130), (970, 530, 120)]:
            self.fill_rect(tx, ty, tw, self.height - ty, PAL["tower_near"])
        for y in range(1180, self.height):
            self.fill_rect_alpha(0, y, self.width, 1, (4, 6, 10), min(0.92, ((y - 1180) / float(self.height - 1180)) * 0.92))

    def draw_blueprint_grid(self) -> None:
        self.fill_rect(0, 0, self.width, self.height, PAL["grid_bg"])
        for x in range(0, self.width, 72):
            self.fill_rect(x, 0, 1, self.height, PAL["grid_line"])
        for y in range(0, self.height, 72):
            self.fill_rect(0, y, self.width, 1, PAL["grid_line"])
        for y in range(0, 220):
            self.fill_rect_alpha(0, y, self.width, 1, (4, 6, 10), 0.55 * (1.0 - y / 220.0))
        for y in range(1500, self.height):
            self.fill_rect_alpha(0, y, self.width, 1, (4, 6, 10), 0.70 * ((y - 1500) / float(self.height - 1500)))

    def draw_brand_icon(self, name: str, cx: int, cy: int, size: int = 112) -> None:
        x0, y0, r, n = cx - size // 2, cy - size // 2, int(size * 0.24), name.lower().strip()
        if n == "claude":
            self.draw_rounded_rect(x0, y0, size, size, r, (246, 241, 232), (255, 255, 255), 2)
            coral = (214, 114, 78)
            for k in range(12):
                ang = (2.0 * math.pi * k) / 12.0
                self.draw_thick_line(cx + math.cos(ang) * size * 0.08, cy + math.sin(ang) * size * 0.08,
                                     cx + math.cos(ang) * size * (0.34 if k % 2 == 0 else 0.27),
                                     cy + math.sin(ang) * size * (0.34 if k % 2 == 0 else 0.27), size * 0.068, coral)
            self.draw_circle(cx, cy, int(size * 0.10), coral)
        elif n == "gumroad":
            self.draw_rounded_rect(x0, y0, size, size, r, (255, 144, 232), (255, 255, 255), 3)
            ink, ar, st = (14, 14, 18), size * 0.24, size * 0.105
            for i in range(44):
                a0, a1 = math.radians(-30 + 315.0 * i / 44), math.radians(-30 + 315.0 * (i + 1) / 44)
                self.draw_thick_line(cx + math.cos(a0) * ar, cy + math.sin(a0) * ar, cx + math.cos(a1) * ar, cy + math.sin(a1) * ar, st, ink)
            self.draw_thick_line(cx, cy + 2, cx + ar * 0.92, cy + 2, st, ink)
        elif n == "timer90":
            self.draw_rounded_rect(x0, y0, size, size, r, (14, 52, 42), (52, 211, 153), 3)
            mint, ar = (52, 211, 153), size * 0.26
            for i in range(40):
                a0, a1 = 2.0 * math.pi * i / 40, 2.0 * math.pi * (i + 1) / 40
                self.draw_thick_line(cx + math.cos(a0) * ar, cy + math.sin(a0) * ar, cx + math.cos(a1) * ar, cy + math.sin(a1) * ar, size * 0.065, mint)
            self.draw_thick_line(cx, cy, cx, cy - ar * 0.68, size * 0.065, (248, 250, 252))
            self.draw_thick_line(cx, cy, cx + ar * 0.55, cy + ar * 0.25, size * 0.065, mint)
        elif n == "faceless":
            self.draw_rounded_rect(x0, y0, size, size, r, (24, 24, 48), (167, 139, 250), 3)
            self.draw_circle(cx, cy - int(size * 0.08), int(size * 0.16), (226, 232, 240))
            self.draw_rounded_rect(cx - int(size * 0.26), cy + int(size * 0.12), int(size * 0.52), int(size * 0.20), int(size * 0.10), (167, 139, 250))
        elif n == "product":
            self.draw_rounded_rect(x0, y0, size, size, r, (245, 247, 250), (148, 163, 184), 3)
            self.fill_rect(cx - int(size * 0.24), cy - int(size * 0.22), int(size * 0.48), int(size * 0.08), (56, 189, 248))
            self.fill_rect(cx - int(size * 0.24), cy - int(size * 0.04), int(size * 0.48), int(size * 0.07), (30, 41, 59))
            self.fill_rect(cx - int(size * 0.24), cy + int(size * 0.12), int(size * 0.34), int(size * 0.07), (30, 41, 59))
        else:
            self.draw_rounded_rect(x0, y0, size, size, r, (14, 44, 68), (56, 189, 248), 3)
            for dx, dy in [(0, -0.28), (0.28, 0), (0, 0.28), (-0.28, 0)]:
                self.draw_thick_line(cx, cy, cx + size * dx, cy + size * dy, size * 0.09, (56, 189, 248))
            self.draw_circle(cx, cy, int(size * 0.11), (248, 250, 252))

    def draw_plus(self, cx: int, cy: int, size: int = 24) -> None:
        self.fill_rect(cx - size // 2, cy - 3, size, 6, (240, 244, 250))
        self.fill_rect(cx - 3, cy - size // 2, 6, size, (240, 244, 250))

    def write_png(self, path: Path) -> None:
        def _chk(ct: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + ct + data + struct.pack(">I", zlib.crc32(ct + data) & 0xFFFFFFFF)
        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 6 if self.rgba else 2, 0, 0, 0)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + _chk(b"IHDR", ihdr) + _chk(b"IDAT", zlib.compress(bytes(self.buf), 3)) + _chk(b"IEND", b""))


# ---------------------------------------------------------------------------
# Voice Synthesis & Synced Caption Builder
# ---------------------------------------------------------------------------

def fmt_dec(val: Decimal, places: str = "0.001") -> str:
    return format(val.quantize(Decimal(places), rounding=ROUND_HALF_UP), "f")


def dec_frames(duration_sec: Decimal) -> int:
    return max(15, int((duration_sec * Decimal(FPS)).quantize(Decimal("1"), rounding=ROUND_CEILING)))


def _probe_duration(path: Path) -> Decimal:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return Decimal(proc.stdout.strip())


async def _tts_async(text: str, mp3_path: Path) -> list[dict[str, Any]]:
    comm = edge_tts.Communicate(text, VOICE_NAME, rate=VOICE_RATE)
    words: list[dict[str, Any]] = []
    audio = bytearray()
    async for ch in comm.stream():
        ctype = ch.get("type")
        if ctype == "audio":
            audio.extend(ch["data"])
        elif ctype == "WordBoundary":
            words.append({
                "text": str(ch.get("text", "")),
                "start": Decimal(ch.get("offset", 0)) / Decimal("10000000"),
                "end": (Decimal(ch.get("offset", 0)) + Decimal(ch.get("duration", 0))) / Decimal("10000000"),
            })
    mp3_path.write_bytes(bytes(audio))
    return words


def synthesize_scene_voice(beat: BeatSpec, idx: int, work_dir: Path, enable_voice: bool) -> SceneVoice:
    if not enable_voice or edge_tts is None or not beat.voiceover.strip():
        return SceneVoice(None, beat.min_duration_sec, ())
    mp3 = work_dir / f"vo_{idx:02d}.mp3"
    try:
        words = asyncio.run(_tts_async(beat.voiceover.strip(), mp3))
        raw_dur = _probe_duration(mp3)
        scene_dur = max(beat.min_duration_sec, raw_dur + Decimal("0.35"))
        frames = dec_frames(scene_dur)
        scene_dur = (Decimal(frames) / Decimal(FPS)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

        chunks: list[CaptionChunk] = []
        if words:
            cur_words: list[dict[str, Any]] = []
            for w in words:
                cur_words.append(w)
                joined = " ".join(cw["text"] for cw in cur_words).strip()
                if len(cur_words) >= 3 or len(joined) >= 20:
                    chunks.append(CaptionChunk(joined, cur_words[0]["start"], max(cur_words[-1]["end"] + Decimal("0.06"), cur_words[0]["start"] + Decimal("0.32"))))
                    cur_words = []
            if cur_words:
                joined = " ".join(cw["text"] for cw in cur_words).strip()
                chunks.append(CaptionChunk(joined, cur_words[0]["start"], max(cur_words[-1]["end"] + Decimal("0.08"), cur_words[0]["start"] + Decimal("0.32"))))
        else:
            toks = beat.voiceover.strip().split()
            n_grp = max(1, math.ceil(len(toks) / 3))
            step = raw_dur / Decimal(n_grp)
            for g in range(n_grp):
                txt = " ".join(toks[g * 3 : (g + 1) * 3])
                chunks.append(CaptionChunk(txt, step * Decimal(g), step * Decimal(g + 1)))
        return SceneVoice(mp3, scene_dur, tuple(chunks))
    except Exception as exc:
        print(f"[WARN] Edge-TTS failed for beat {idx} ({exc}); falling back to silent pacing.")
        return SceneVoice(None, beat.min_duration_sec, ())


# ---------------------------------------------------------------------------
# Fonts, Wrapping & Interactive UI Screen Card Builders
# ---------------------------------------------------------------------------

def _discover_fonts() -> dict[str, str | None]:
    cands = {
        "bold": [Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")],
        "regular": [Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")],
        "italic_serif": [Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf")],
        "mono": [Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf")],
    }
    return {r: next((str(p) for p in ps if p.exists()), None) for r, ps in cands.items()}


def _esc_ff(v: str) -> str:
    return v.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _font_opt(fonts: dict[str, str | None], role: str) -> str:
    fp = fonts.get(role)
    return f"fontfile={_esc_ff(fp)}" if fp else ("font=Monospace" if role == "mono" else ("font=Serif" if role == "italic_serif" else "font=Sans"))


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{proc.stderr.strip()}")


def wrap_box(text: str, box_w: int, fs: int, mono: bool = False) -> list[str]:
    max_c = max(10, int((Decimal(box_w) / (Decimal(fs) * Decimal("0.60" if mono else "0.54"))).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
    out: list[str] = []
    for ln in text.splitlines():
        if ln.strip():
            out.extend(textwrap.wrap(ln.strip(), width=max_c, break_long_words=True))
    return out


def _bake_sprite(raw_png: Path, baked_png: Path, layers: list[TextLayer], work_dir: Path, tag: str, fonts: dict[str, str | None]) -> Path:
    if not layers:
        shutil.copyfile(raw_png, baked_png)
        return baked_png
    flts = ["format=rgba"]
    for i, ly in enumerate(layers):
        tf = work_dir / f"bk_{tag}_{i}.txt"
        tf.write_text(ly.text, encoding="utf-8")
        xe = "(w-text_w)/2" if ly.align == "center" else str(ly.x)
        flts.append(f"drawtext={_font_opt(fonts, ly.font_role)}:textfile={_esc_ff(str(tf))}:reload=0:fontsize={ly.fontsize}:fontcolor={ly.color_hex}:x={xe}:y={ly.y}")
    sc = work_dir / f"bk_{tag}.ff"
    sc.write_text(",".join(flts), encoding="utf-8")
    _run_ffmpeg(["-i", str(raw_png), "-filter_script:v", str(sc), "-frames:v", "1", "-pix_fmt", "rgba", str(baked_png)])
    return baked_png


def _draw_window_chrome(c: PurePngCanvas, w: int, h: int, title: str, layers: list[TextLayer]) -> None:
    c.draw_rounded_rect(0, 0, w, h, 26, PAL["surface"], PAL["border"], 2)
    c.fill_rect(2, 2, w - 4, 52, PAL["surface_alt"])
    c.draw_circle(34, 28, 8, (248, 113, 113))
    c.draw_circle(60, 28, 8, (251, 191, 36))
    c.draw_circle(86, 28, 8, (52, 211, 153))
    layers.append(TextLayer(title[:40], 118, 16, 22, HEX["muted"], "mono"))


def _make_scene_header(bg: PurePngCanvas, idx: int, total: int, kicker: str, headline: str) -> tuple[int, list[TextLayer]]:
    layers: list[TextLayer] = []
    bar_y = SAFE_TOP + 10
    for i in range(total):
        bg.draw_rounded_rect(SAFE_LEFT + i * 56, bar_y, 44, 8, 4, PAL["accent"] if i == idx else PAL["border"])
    py = bar_y + 28
    pw = min(SAFE_WIDTH, max(280, len(kicker) * 16 + 52))
    bg.draw_rounded_rect(SAFE_LEFT, py, pw, 42, 21, PAL["accent_soft"], PAL["accent"], 1)
    layers.append(TextLayer(kicker, SAFE_LEFT + 24, py + 10, 21, HEX["accent"], "bold"))
    y = py + 64
    for ln in wrap_box(headline, SAFE_WIDTH, 42)[:2]:
        layers.append(TextLayer(ln, SAFE_LEFT, y, 42, HEX["txt"], "bold"))
        y += 50
    return y, layers


def stage_render_cards(plan: DirectorPlan, work_dir: Path, fonts: dict[str, str | None], enable_voice: bool) -> list[RenderedCard]:
    cards: list[RenderedCard] = []
    total = len(plan.beats)

    for idx, beat in enumerate(plan.beats):
        voice = synthesize_scene_voice(beat, idx, work_dir, enable_voice)
        dur = voice.duration_sec
        frames = dec_frames(dur)
        dur = (Decimal(frames) / Decimal(FPS)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

        bg = PurePngCanvas(WIDTH, HEIGHT, rgba=False)
        bg_path = work_dir / f"bg_{idx:02d}.png"
        sprites: list[Sprite] = []
        cursors: list[CursorMove] = []
        typing: list[TypingLine] = []
        header_texts: list[TextLayer] = []
        chrome_lines: list[TextLayer] = []
        chrome_box_y, chrome_box_h = 620, 300

        if beat.card_type == "hook":
            bg.draw_moody_skyline()
            bg.write_png(bg_path)
            eyebrow = str(beat.payload.get("eyebrow", "How to get started with"))
            ctitle = str(beat.payload.get("chrome_title", beat.headline))
            isub = str(beat.payload.get("italic_sub", "from zero"))
            icons = list(beat.payload.get("icons", ["claude", "gumroad"]))[:2]

            # ALL Frame 1 hook elements enter at t=0.00s so Frame 0 / IG cover shows the full hook
            ey_r, ey_b = work_dir / f"h{idx}_eyr.png", work_dir / f"h{idx}_ey.png"
            PurePngCanvas(WIDTH, 72, rgba=True).write_png(ey_r)
            _bake_sprite(ey_r, ey_b, [TextLayer(eyebrow, 0, 8, 44, HEX["txt"], "regular", "center")], work_dir, f"h{idx}ey", fonts)
            sprites.append(Sprite(ey_b, 0, 545, Decimal("0"), 0))

            lines = [ln.strip() for ln in ctitle.splitlines() if ln.strip()][:2]
            if len(lines) == 1 and len(lines[0]) > 12:
                lines = wrap_box(lines[0], 760, 114)[:2]
            ly = 18
            for ln in lines:
                chrome_lines.append(TextLayer(ln, 0, ly, 116, "#FFFFFF", "bold", "center"))
                ly += 134
            chrome_box_h = ly + 22

            sub_y = chrome_box_y + chrome_box_h + 4
            sb_r, sb_b = work_dir / f"h{idx}_sbr.png", work_dir / f"h{idx}_sb.png"
            PurePngCanvas(WIDTH, 82, rgba=True).write_png(sb_r)
            _bake_sprite(sb_r, sb_b, [TextLayer(isub, 0, 8, 52, HEX["txt"], "italic_serif", "center")], work_dir, f"h{idx}sb", fonts)
            sprites.append(Sprite(sb_b, 0, sub_y, Decimal("0"), 0))

            iy = sub_y + 92  # ends around y=1150, strictly above CAPTION_Y=1265
            if len(icons) >= 2:
                i1, i2, pl = work_dir / f"h{idx}_i0.png", work_dir / f"h{idx}_i1.png", work_dir / f"h{idx}_pl.png"
                c1 = PurePngCanvas(132, 132, True); c1.draw_brand_icon(icons[0], 66, 66, 112); c1.write_png(i1)
                cp = PurePngCanvas(44, 44, True); cp.draw_plus(22, 22, 22); cp.write_png(pl)
                c2 = PurePngCanvas(132, 132, True); c2.draw_brand_icon(icons[1], 66, 66, 112); c2.write_png(i2)
                sprites.extend([
                    Sprite(i1, WIDTH // 2 - 182, iy, Decimal("0"), 0),
                    Sprite(pl, WIDTH // 2 - 22, iy + 44, Decimal("0"), 0),
                    Sprite(i2, WIDTH // 2 + 50, iy, Decimal("0"), 0),
                ])
                t_c1 = min(dur - Decimal("0.55"), Decimal("1.15"))
                cursors.append(CursorMove(Decimal("0.45"), t_c1, 880, 1460, WIDTH // 2 - 110, iy + 68, t_c1 + Decimal("0.04"), PAL["accent"]))

        elif beat.card_type == "ui_prompt":
            bg.draw_blueprint_grid()
            y, header_texts = _make_scene_header(bg, idx, total, beat.kicker, beat.headline)
            bg.write_png(bg_path)
            win_y, win_h = y + 16, 416
            w_raw, w_bak = work_dir / f"uip_{idx}_r.png", work_dir / f"uip_{idx}.png"
            cw = PurePngCanvas(SAFE_WIDTH, win_h, True)
            wl: list[TextLayer] = []
            _draw_window_chrome(cw, SAFE_WIDTH, win_h, str(beat.payload.get("window_title", "claude.ai")), wl)
            cw.draw_rounded_rect(26, 72, SAFE_WIDTH - 52, 220, 16, PAL["code"], PAL["border"], 1)
            cw.write_png(w_raw)
            _bake_sprite(w_raw, w_bak, wl, work_dir, f"uip{idx}", fonts)
            sprites.append(Sprite(w_bak, SAFE_LEFT, win_y, Decimal("0.10"), 30))

            # Centered button sprite inside window
            btn_w, btn_h = 236, 62
            bt_r, bt_b = work_dir / f"uipb_{idx}_r.png", work_dir / f"uipb_{idx}.png"
            cb_btn = PurePngCanvas(btn_w, btn_h, True)
            cb_btn.draw_rounded_rect(0, 0, btn_w, btn_h, 16, PAL["accent_soft"], PAL["accent"], 2)
            cb_btn.write_png(bt_r)
            _bake_sprite(bt_r, bt_b, [TextLayer(str(beat.payload.get("btn_label", "Run Prompt")), 0, 18, 25, HEX["accent"], "bold", "center")], work_dir, f"uipb{idx}", fonts)
            sprites.append(Sprite(bt_b, SAFE_LEFT + SAFE_WIDTH - btn_w - 26, win_y + win_h - 86, Decimal("0.14"), 24))

            plines = list(beat.payload.get("prompt_lines", ["Build 1-page buyer checklist"]))[:3]
            tc = Decimal("0.38")
            for li, pln in enumerate(plines):
                typing.append(TypingLine(str(pln)[:34], SAFE_LEFT + 44, win_y + 98 + li * 42, 25, tc, tc + Decimal("0.40")))
                tc += Decimal("0.44")

            t_click = min(dur - Decimal("1.05"), tc + Decimal("0.20"))
            bx, by = SAFE_LEFT + SAFE_WIDTH - btn_w // 2 - 26, win_y + win_h - 55
            cursors.append(CursorMove(max(Decimal("0.55"), t_click - Decimal("0.48")), t_click - Decimal("0.04"), 870, 1380, bx, by, t_click, PAL["accent"]))

            out_y, out_h = win_y + win_h + 20, 254
            o_raw, o_bak = work_dir / f"uipo_{idx}_r.png", work_dir / f"uipo_{idx}.png"
            co = PurePngCanvas(SAFE_WIDTH, out_h, True)
            co.draw_rounded_rect(0, 0, SAFE_WIDTH, out_h, 22, PAL["emerald_bg"], PAL["emerald"], 2)
            co.write_png(o_raw)
            ol = [TextLayer(str(beat.payload.get("response_title", "Output Ready"))[:42], 28, 22, 25, HEX["emerald"], "bold")]
            ry = 72
            for rln in list(beat.payload.get("response_lines", []))[:3]:
                ol.append(TextLayer(str(rln)[:42], 28, ry, 26, HEX["txt"], "regular"))
                ry += 54
            _bake_sprite(o_raw, o_bak, ol, work_dir, f"uipo{idx}", fonts)
            sprites.append(Sprite(o_bak, SAFE_LEFT, out_y, t_click + Decimal("0.14"), 34))

        elif beat.card_type == "ui_build":
            bg.draw_blueprint_grid()
            y, header_texts = _make_scene_header(bg, idx, total, beat.kicker, beat.headline)
            bg.write_png(bg_path)
            win_y, win_h = y + 16, 668
            w_raw, w_bak = work_dir / f"uib_{idx}_r.png", work_dir / f"uib_{idx}.png"
            cw = PurePngCanvas(SAFE_WIDTH, win_h, True)
            wl: list[TextLayer] = []
            _draw_window_chrome(cw, SAFE_WIDTH, win_h, str(beat.payload.get("window_title", "Builder.pdf")), wl)
            cw.draw_rounded_rect(26, win_h - 92, SAFE_WIDTH - 52, 66, 16, PAL["accent_soft"], PAL["accent"], 2)
            cw.write_png(w_raw)
            wl.append(TextLayer(str(beat.payload.get("btn_idle", "Export PDF")), 0, win_h - 72, 27, HEX["accent"], "bold", "center"))
            _bake_sprite(w_raw, w_bak, wl, work_dir, f"uib{idx}", fonts)
            sprites.append(Sprite(w_bak, SAFE_LEFT, win_y, Decimal("0.10"), 30))

            blocks = list(beat.payload.get("blocks", []))[:3]
            bcols = [PAL["accent"], PAL["violet"], PAL["emerald"]]
            bhex = [HEX["accent"], HEX["violet"], HEX["emerald"]]
            for bi, blk in enumerate(blocks):
                tag_txt = str(blk[0])[:10]
                title_txt = str(blk[1])
                by = win_y + 76 + bi * 158
                br, bb = work_dir / f"uibb_{idx}_{bi}r.png", work_dir / f"uibb_{idx}_{bi}.png"
                cb = PurePngCanvas(SAFE_WIDTH - 52, 136, True)
                cb.draw_rounded_rect(0, 0, SAFE_WIDTH - 52, 136, 18, PAL["code"], bcols[bi % 3], 2)
                tag_w = max(124, len(tag_txt) * 16 + 38)
                cb.draw_rounded_rect(20, 42, tag_w, 52, 12, PAL["surface_alt"], bcols[bi % 3], 1)
                cb.write_png(br)
                tx_x = 20 + tag_w + 22
                bl = [TextLayer(tag_txt, 38, 56, 22, bhex[bi % 3], "bold")]
                wrapped_b = wrap_box(title_txt, (SAFE_WIDTH - 52) - tx_x - 20, 28)[:2]
                ty_b = 50 if len(wrapped_b) == 1 else 32
                for wln in wrapped_b:
                    bl.append(TextLayer(wln, tx_x, ty_b, 28, HEX["txt"], "bold"))
                    ty_b += 38
                _bake_sprite(br, bb, bl, work_dir, f"uibb{idx}_{bi}", fonts)
                sprites.append(Sprite(bb, SAFE_LEFT + 26, by, Decimal("0.28") + Decimal(bi) * Decimal("0.45"), 34))

            t_click = min(dur - Decimal("0.75"), Decimal("2.10"))
            bx, by = SAFE_LEFT + SAFE_WIDTH // 2, win_y + win_h - 59
            cursors.append(CursorMove(t_click - Decimal("0.50"), t_click - Decimal("0.04"), 870, 1400, bx, by, t_click, PAL["emerald"]))

            dr, db = work_dir / f"uibd_{idx}_r.png", work_dir / f"uibd_{idx}.png"
            cd = PurePngCanvas(SAFE_WIDTH - 52, 66, True)
            cd.draw_rounded_rect(0, 0, SAFE_WIDTH - 52, 66, 16, PAL["emerald_bg"], PAL["emerald"], 2)
            cd.write_png(dr)
            _bake_sprite(dr, db, [TextLayer(str(beat.payload.get("btn_done", "EXPORTED")), 0, 19, 27, HEX["emerald"], "bold", "center")], work_dir, f"uibd{idx}", fonts)
            sprites.append(Sprite(db, SAFE_LEFT + 26, win_y + win_h - 92, t_click + Decimal("0.08"), 0, Decimal("0.12"), Decimal("0.12")))

        elif beat.card_type == "ui_publish":
            bg.draw_blueprint_grid()
            y, header_texts = _make_scene_header(bg, idx, total, beat.kicker, beat.headline)
            bg.write_png(bg_path)
            win_y, win_h = y + 18, 636
            w_raw, w_bak = work_dir / f"uipu_{idx}_r.png", work_dir / f"uipu_{idx}.png"
            cw = PurePngCanvas(SAFE_WIDTH, win_h, True)
            wl: list[TextLayer] = []
            _draw_window_chrome(cw, SAFE_WIDTH, win_h, str(beat.payload.get("window_title", "gumroad.com")), wl)
            cw.draw_rounded_rect(30, 86, SAFE_WIDTH - 60, 236, 20, PAL["code"], PAL["border"], 1)
            cw.draw_rounded_rect(SAFE_WIDTH - 196, 112, 136, 62, 14, PAL["emerald_bg"], PAL["emerald"], 2)
            cw.draw_rounded_rect(30, 354, SAFE_WIDTH - 60, 82, 14, PAL["surface_alt"], PAL["border"], 1)
            cw.draw_rounded_rect(30, win_h - 114, SAFE_WIDTH - 60, 76, 18, (64, 24, 58), PAL["pink"], 2)
            cw.write_png(w_raw)

            wl.append(TextLayer("PRODUCT LISTING", 56, 112, 20, HEX["muted"], "bold"))
            py_n = 152
            for pln in wrap_box(str(beat.payload.get("product_name", "Digital Starter Kit")), SAFE_WIDTH - 280, 32)[:2]:
                wl.append(TextLayer(pln, 56, py_n, 32, HEX["txt"], "bold"))
                py_n += 40
            wl.extend([
                TextLayer(str(beat.payload.get("price", "$19"))[:8], SAFE_WIDTH - 166, 128, 30, HEX["emerald"], "bold"),
                TextLayer("STATUS: READY TO LAUNCH", 56, 260, 22, HEX["accent"], "mono"),
                TextLayer(f"FILE: {str(beat.payload.get('file_name', 'Kit.pdf'))[:34]}", 56, 384, 25, HEX["sub"], "mono"),
                TextLayer(str(beat.payload.get("btn_idle", "Publish Product")), 0, win_h - 90, 29, HEX["pink"], "bold", "center"),
            ])
            _bake_sprite(w_raw, w_bak, wl, work_dir, f"uipu{idx}", fonts)
            sprites.append(Sprite(w_bak, SAFE_LEFT, win_y, Decimal("0.12"), 34))

            t_click = min(dur - Decimal("0.85"), Decimal("1.65"))
            bx, by = SAFE_LEFT + SAFE_WIDTH // 2, win_y + win_h - 76
            cursors.append(CursorMove(t_click - Decimal("0.52"), t_click - Decimal("0.04"), 870, 1420, bx, by, t_click, PAL["pink"]))

            dr, db = work_dir / f"uipud_{idx}_r.png", work_dir / f"uipud_{idx}.png"
            cd = PurePngCanvas(SAFE_WIDTH - 60, 76, True)
            cd.draw_rounded_rect(0, 0, SAFE_WIDTH - 60, 76, 18, PAL["emerald_bg"], PAL["emerald"], 2)
            cd.write_png(dr)
            _bake_sprite(dr, db, [TextLayer(str(beat.payload.get("btn_done", "LIVE ON GUMROAD")), 0, 22, 29, HEX["emerald"], "bold", "center")], work_dir, f"uipud{idx}", fonts)
            sprites.append(Sprite(db, SAFE_LEFT + 30, win_y + win_h - 114, t_click + Decimal("0.08"), 0, Decimal("0.12"), Decimal("0.12")))

        elif beat.card_type == "cta":
            bg.draw_moody_skyline()
            bg.fill_rect_alpha(0, 0, WIDTH, HEIGHT, (5, 7, 11), 0.52)
            y, header_texts = _make_scene_header(bg, idx, total, beat.kicker, "")
            bg.write_png(bg_path)

            cy, ch = y + 40, 470
            cr, cb = work_dir / f"cta_{idx}_r.png", work_dir / f"cta_{idx}.png"
            cc = PurePngCanvas(SAFE_WIDTH, ch, True)
            cc.draw_rounded_rect(0, 0, SAFE_WIDTH, ch, 30, PAL["surface"], PAL["accent"], 2)
            cc.draw_rounded_rect(36, 196, SAFE_WIDTH - 72, 108, 20, PAL["accent_soft"], PAL["accent"], 2)
            cc.write_png(cr)
            cl = []
            hy = 44
            for ln in wrap_box(beat.headline, SAFE_WIDTH - 72, 46)[:2]:
                cl.append(TextLayer(ln, 36, hy, 46, HEX["txt"], "bold"))
                hy += 56
            cl.append(TextLayer(str(beat.payload.get("badge_text", "Follow for more")), 0, 228, 40, HEX["accent"], "bold", "center"))
            sy = 342
            for ln in wrap_box(beat.payload.get("subtext", ""), SAFE_WIDTH - 72, 27)[:2]:
                cl.append(TextLayer(ln, 36, sy, 27, HEX["sub"], "regular"))
                sy += 36
            _bake_sprite(cr, cb, cl, work_dir, f"cta{idx}", fonts)
            sprites.append(Sprite(cb, SAFE_LEFT, cy, Decimal("0.12"), 36))

            tc = min(dur - Decimal("0.75"), Decimal("1.25"))
            cursors.append(CursorMove(Decimal("0.60"), tc - Decimal("0.04"), 880, 1420, SAFE_LEFT + SAFE_WIDTH // 2 + 40, cy + 250, tc, PAL["accent"]))

        cards.append(RenderedCard(
            beat=beat, bg_png=bg_path, frames=frames, duration_sec=dur, voice=voice,
            header_texts=tuple(header_texts), sprites=tuple(sprites), cursor_moves=tuple(cursors),
            typing_lines=tuple(typing), chrome_lines=tuple(chrome_lines),
            chrome_box_y=chrome_box_y, chrome_box_h=chrome_box_h,
        ))
    return cards


# ---------------------------------------------------------------------------
# FFmpeg Beat Compositing + Audio/SFX Mix + Final Stitch
# ---------------------------------------------------------------------------

def _motion_expr(motion: str, frames: int) -> tuple[str, str, str]:
    d1 = max(1, frames - 1)
    if motion == "zoom_out":
        return f"1.05-0.05*(on/{d1})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "pan_up":
        return "1.04", "iw/2-(iw/zoom/2)", f"clip(ih/2-(ih/zoom/2)+(1-(on/{d1}))*20-10,0,ih-ih/zoom)"
    return f"1+0.05*(on/{d1})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"


def _cursor_exprs(moves: tuple[CursorMove, ...]) -> tuple[str, str, Decimal]:
    xe, ye = str(moves[-1].x1), str(moves[-1].y1)
    for m in reversed(moves):
        sp = fmt_dec(max(Decimal("0.10"), m.t_arrive - m.t_start))
        ts, ta = fmt_dec(m.t_start), fmt_dec(m.t_arrive)
        ease = f"(0.5-0.5*cos(PI*clip((t-{ts})/{sp},0,1)))"
        sx = f"{m.x0}+({m.x1 - m.x0})*{ease}"
        sy = f"{m.y0}+({m.y1 - m.y0})*{ease}"
        if m.click_sec is not None:
            tc, te = fmt_dec(m.click_sec), fmt_dec(m.click_sec + Decimal("0.14"))
            sy = f"({sy})+if(between(t,{tc},{te}),5*sin(PI*(t-{tc})/0.14),0)"
        xe = f"if(lte(t,{ta}),{sx},{xe})"
        ye = f"if(lte(t,{ta}),{sy},{ye})"
    return xe, ye, moves[0].t_start


def _render_beat(card: RenderedCard, idx: int, work_dir: Path, fonts: dict[str, str | None], cursor_png: Path, shimmer_png: Path) -> Path:
    dur_str = fmt_dec(card.duration_sec)
    inputs: list[str] = ["-i", str(card.bg_png)]
    nin = 1
    parts: list[str] = []

    z_e, x_e, y_e = _motion_expr(card.beat.motion, card.frames)
    hdrs = []
    for hi, hl in enumerate(card.header_texts):
        tf = work_dir / f"hd_{idx}_{hi}.txt"
        tf.write_text(hl.text, encoding="utf-8")
        hdrs.append(f"drawtext={_font_opt(fonts, hl.font_role)}:textfile={_esc_ff(str(tf))}:reload=0:fontsize={hl.fontsize}:fontcolor={hl.color_hex}:x={hl.x}:y={hl.y}")
    pre = (",".join(hdrs) + ",") if hdrs else ""
    parts.append(f"[0:v]{pre}scale=2160:3840:flags=lanczos,zoompan=z='{z_e}':x='{x_e}':y='{y_e}':d={card.frames}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1,format=rgba[b0]")
    cur_v, st = "b0", 1

    # Metallic chrome title on Frame 1: visible immediately at t=0.00s + animated shimmer
    if card.chrome_lines:
        cw, ch = WIDTH, card.chrome_box_h
        gp, mp, sp = work_dir / f"cg{idx}.png", work_dir / f"cm{idx}.png", work_dir / f"cs{idx}.png"
        cg = PurePngCanvas(cw, ch); cg.draw_chrome_gradient(); cg.write_png(gp)
        md, sd = [], []
        for ci, cl in enumerate(card.chrome_lines):
            tf = work_dir / f"ch_{idx}_{ci}.txt"; tf.write_text(cl.text, encoding="utf-8")
            md.append(f"drawtext={_font_opt(fonts, cl.font_role)}:textfile={_esc_ff(str(tf))}:reload=0:fontsize={cl.fontsize}:fontcolor=white:x=(w-text_w)/2:y={cl.y}")
            sd.append(f"drawtext={_font_opt(fonts, cl.font_role)}:textfile={_esc_ff(str(tf))}:reload=0:fontsize={cl.fontsize}:fontcolor=black@0.75:x=(w-text_w)/2+4:y={cl.y + 6}")
        _run_ffmpeg(["-f", "lavfi", "-i", f"color=c=black:s={cw}x{ch}:r=1:d=1", "-vf", "format=gray," + ",".join(md), "-frames:v", "1", str(mp)])
        _run_ffmpeg(["-f", "lavfi", "-i", f"color=c=black@0.0:s={cw}x{ch}:r=1:d=1", "-vf", "format=rgba," + ",".join(sd), "-frames:v", "1", "-pix_fmt", "rgba", str(sp)])
        g_in, sh_in, m_in, s_in = nin, nin + 1, nin + 2, nin + 3
        nin += 4
        inputs.extend([
            "-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(gp),
            "-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(shimmer_png),
            "-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(mp),
            "-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(sp),
        ])
        parts.extend([
            f"[{g_in}:v][{sh_in}:v]overlay=x='-260+(t-0.18)*1650':y=0:enable='between(t,0.18,1.15)':shortest=1[gl{idx}]",
            f"[gl{idx}]format=rgba[gla{idx}]", f"[{m_in}:v]format=gray[mka{idx}]",
            f"[gla{idx}][mka{idx}]alphamerge[ca{idx}]",
            f"[{s_in}:v]format=rgba[sa{idx}]",
        ])
        cy0 = card.chrome_box_y
        parts.append(f"[{cur_v}][sa{idx}]overlay=x=0:y={cy0}:shortest=1[b{st}]"); cur_v = f"b{st}"; st += 1
        parts.append(f"[{cur_v}][ca{idx}]overlay=x=0:y={cy0}:shortest=1[b{st}]"); cur_v = f"b{st}"; st += 1

    for si, sp in enumerate(card.sprites):
        sin = nin; nin += 1
        inputs.extend(["-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(sp.png_path)])
        if sp.enter_sec <= Decimal("0"):
            # Instant Frame-0 visibility (zero fade-from-black on Frame 1)
            parts.append(f"[{sin}:v]format=rgba[sp_{idx}_{si}]")
            parts.append(f"[{cur_v}][sp_{idx}_{si}]overlay=x={sp.x}:y={sp.y}:shortest=1[b{st}]")
        else:
            ts, te, sd, fd = fmt_dec(sp.enter_sec), fmt_dec(sp.enter_sec + sp.slide_sec), fmt_dec(sp.slide_sec), fmt_dec(sp.fade_sec)
            parts.append(f"[{sin}:v]format=rgba,fade=t=in:st={ts}:d={fd}:alpha=1[sp_{idx}_{si}]")
            ye = f"if(lt(t,{ts}),{sp.y+sp.slide_px},if(lt(t,{te}),{sp.y}+{sp.slide_px}*(1-(t-{ts})/{sd})*(1-(t-{ts})/{sd}),{sp.y}))"
            parts.append(f"[{cur_v}][sp_{idx}_{si}]overlay=x={sp.x}:y='{ye}':enable='gte(t,{ts})':shortest=1[b{st}]")
        cur_v = f"b{st}"; st += 1

    if card.typing_lines:
        tws: list[str] = []
        for li, tl in enumerate(card.typing_lines):
            txt, nc = tl.text, max(1, len(tl.text))
            steps = min(8, max(3, (nc + 3) // 4))
            step_d = max(Decimal("0.16"), tl.end_sec - tl.start_sec) / Decimal(steps)
            cw = Decimal(tl.fontsize) * Decimal("0.60")
            for k in range(1, steps + 1):
                pref = txt[: int(math.ceil(nc * k / float(steps)))]
                t0, t1 = tl.start_sec + step_d * Decimal(k - 1), tl.start_sec + step_d * Decimal(k)
                en = f"gte(t,{fmt_dec(t0)})" if k == steps else f"between(t,{fmt_dec(t0)},{fmt_dec(t1)})"
                tf = work_dir / f"tw_{idx}_{li}_{k}.txt"; tf.write_text(pref, encoding="utf-8")
                tws.append(f"drawtext={_font_opt(fonts, 'mono')}:textfile={_esc_ff(str(tf))}:reload=0:fontsize={tl.fontsize}:fontcolor={HEX['txt']}:x={tl.x}:y={tl.y}:enable='{en}'")
                cx = tl.x + int((Decimal(len(pref)) * cw).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) + 3
                if k == steps and li == len(card.typing_lines) - 1:
                    cen = f"gte(t,{fmt_dec(t0)})*lt(mod(t,0.48),0.28)"
                elif k == steps:
                    cen = f"between(t,{fmt_dec(t0)},{fmt_dec(card.typing_lines[li+1].start_sec)})*lt(mod(t,0.48),0.28)"
                else:
                    cen = f"between(t,{fmt_dec(t0)},{fmt_dec(t1)})"
                tws.append(f"drawbox=x={cx}:y={tl.y-2}:w=3:h={tl.fontsize+4}:color=#94C5FF@0.95:t=fill:enable='{cen}'")
        parts.append(f"[{cur_v}]" + ",".join(tws) + f"[b{st}]"); cur_v = f"b{st}"; st += 1

    click_times: list[Decimal] = []
    for ri, cm in enumerate(card.cursor_moves):
        if cm.click_sec is None:
            continue
        click_times.append(cm.click_sec)
        rin = nin; nin += 1
        inputs.extend(["-f", "lavfi", "-i", f"color=c=black@0.0:s=160x160:r={FPS}:d={dur_str}"])
        tc, te = fmt_dec(cm.click_sec), fmt_dec(cm.click_sec + Decimal("0.44"))
        rr, rg, rb = cm.ripple_rgb
        parts.append(f"[{rin}:v]format=rgba,geq=r={rr}:g={rg}:b={rb}:a='if(between(T,{tc},{te}),if(lt(abs(sqrt((X-80)*(X-80)+(Y-80)*(Y-80))-(12+56*(T-{tc})/0.44)),3.4),235*(1-(T-{tc})/0.44),0),0)'[rg_{idx}_{ri}]")
        parts.append(f"[{cur_v}][rg_{idx}_{ri}]overlay=x={cm.x1-80}:y={cm.y1-80}:enable='between(t,{tc},{te})':shortest=1[b{st}]"); cur_v = f"b{st}"; st += 1

    if card.cursor_moves:
        cin = nin; nin += 1
        inputs.extend(["-loop", "1", "-framerate", str(FPS), "-t", dur_str, "-i", str(cursor_png)])
        xe, ye, t0 = _cursor_exprs(card.cursor_moves)
        t0s = fmt_dec(t0)
        parts.append(f"[{cin}:v]format=rgba,fade=t=in:st={t0s}:d=0.14:alpha=1[cu_{idx}]")
        parts.append(f"[{cur_v}][cu_{idx}]overlay=x='({xe})-8':y='({ye})-6':enable='gte(t,{t0s})':shortest=1[b{st}]"); cur_v = f"b{st}"; st += 1

    if card.voice.captions:
        caps = []
        for ci, cap in enumerate(card.voice.captions):
            tf = work_dir / f"cap_{idx}_{ci}.txt"; tf.write_text(cap.text.upper(), encoding="utf-8")
            caps.append(
                f"drawtext={_font_opt(fonts, 'bold')}:textfile={_esc_ff(str(tf))}:reload=0:"
                f"fontsize=38:fontcolor=#F8FAFC:box=1:boxcolor=#0A0D14@0.86:boxborderw=16:"
                f"x=(w-text_w)/2:y={CAPTION_Y}:enable='between(t,{fmt_dec(cap.start_sec)},{fmt_dec(cap.end_sec)})'"
            )
        parts.append(f"[{cur_v}]" + ",".join(caps) + f"[b{st}]"); cur_v = f"b{st}"; st += 1

    parts.append(f"[{cur_v}]fps={FPS},setsar=1,format=yuv420p[vout]")

    a_sources: list[str] = []
    if card.voice.audio_path and card.voice.audio_path.exists():
        vin = nin; nin += 1
        inputs.extend(["-i", str(card.voice.audio_path)])
        parts.append(f"[{vin}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,apad=whole_dur={dur_str},atrim=0:{dur_str},asetpts=PTS-STARTPTS[avo]")
        a_sources.append("[avo]")
    else:
        sin = nin; nin += 1
        inputs.extend(["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=48000:d={dur_str}"])
        parts.append(f"[{sin}:a]atrim=0:{dur_str},asetpts=PTS-STARTPTS[asil]")
        a_sources.append("[asil]")

    for ci, ct in enumerate(click_times):
        tin = nin; nin += 1
        delay_ms = max(0, int((ct * Decimal("1000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
        inputs.extend(["-f", "lavfi", "-i", "sine=frequency=980:sample_rate=48000:duration=0.04"])
        parts.append(f"[{tin}:a]afade=t=out:st=0.01:d=0.03,volume=0.28,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay={delay_ms}|{delay_ms},apad=whole_dur={dur_str},atrim=0:{dur_str}[aclk{ci}]")
        a_sources.append(f"[aclk{ci}]")

    if len(a_sources) == 1:
        parts.append(f"{a_sources[0]}asetpts=PTS-STARTPTS[aout]")
    else:
        parts.append("".join(a_sources) + f"amix=inputs={len(a_sources)}:duration=first:normalize=0,atrim=0:{dur_str},asetpts=PTS-STARTPTS[aout]")

    clip = work_dir / f"beat_{idx:02d}.mp4"
    sc = work_dir / f"beat_{idx:02d}.ff"
    sc.write_text(";\n".join(parts), encoding="utf-8")
    _run_ffmpeg([*inputs, "-filter_complex_script", str(sc), "-map", "[vout]", "-map", "[aout]",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", dur_str, str(clip)])
    return clip


def stage_assemble_video(plan: DirectorPlan, cards: list[RenderedCard], work_dir: Path, final_mp4: Path, fonts: dict[str, str | None], audio_file: Path | None) -> Decimal:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH")
    cur_p, shm_p = work_dir / "cursor.png", work_dir / "shimmer.png"
    cc = PurePngCanvas(64, 76, True); cc.draw_mouse_cursor(); cc.write_png(cur_p)
    sc = PurePngCanvas(260, 360, True); sc.draw_shimmer_streak(); sc.write_png(shm_p)

    clips = [_render_beat(c, i, work_dir, fonts, cur_p, shm_p) for i, c in enumerate(cards)]
    total_dur = (sum((c.duration_sec for c in cards), Decimal("0")) - plan.xfade_sec * Decimal(max(0, len(cards) - 1))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    total_str = fmt_dec(total_dur)

    inputs = [arg for c in clips for arg in ("-i", str(c))]
    parts = [f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS},setsar=1[v{i}]" for i in range(len(clips))]
    parts += [f"[{i}:a]asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{i}]" for i in range(len(clips))]

    trs = ["smoothup", "smoothleft", "smoothup", "fade"]
    if len(clips) == 1:
        pv, pa = "v0", "a0"
    else:
        pv, pa, run = "v0", "a0", cards[0].duration_sec
        for i in range(1, len(clips)):
            off = fmt_dec((run - plan.xfade_sec).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))
            tr = "fade" if i == len(clips) - 1 else trs[(i - 1) % len(trs)]
            parts.append(f"[{pv}][v{i}]xfade=transition={tr}:duration={fmt_dec(plan.xfade_sec)}:offset={off}[vx{i}]")
            parts.append(f"[{pa}][a{i}]acrossfade=d={fmt_dec(plan.xfade_sec)}:c1=tri:c2=tri[ax{i}]")
            run = run + cards[i].duration_sec - plan.xfade_sec
            pv, pa = f"vx{i}", f"ax{i}"

    pin = len(clips)
    inputs.extend(["-f", "lavfi", "-i", f"color=c=black@0.0:s={SAFE_WIDTH}x6:r={FPS}:d={total_str}"])
    parts.extend([
        f"[{pv}]vignette=angle=PI/5,noise=alls=2:allf=t+u,drawbox=x={SAFE_LEFT}:y=232:w={SAFE_WIDTH}:h=6:color=#38445E@0.55:t=fill[vfx]",
        f"[{pin}:v]format=rgba,geq=r=148:g=197:b=255:a='if(lte(X,{SAFE_WIDTH}*T/{total_str}),235,0)'[pbar]",
        f"[vfx][pbar]overlay=x={SAFE_LEFT}:y=232:shortest=1,fps={FPS},setsar=1,format=yuv420p[vout]",
    ])

    fade_out = fmt_dec(max(Decimal("0"), total_dur - Decimal("0.30")))
    ain = pin + 1
    if audio_file and audio_file.exists():
        inputs.extend(["-stream_loop", "-1", "-i", str(audio_file)])
        parts.append(f"[{ain}:a]atrim=0:{total_str},asetpts=PTS-STARTPTS,volume=0.14,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[abed]")
    else:
        inputs.extend(["-f", "lavfi", "-i", f"anoisesrc=color=pink:amplitude=0.04:sample_rate=48000:duration={total_str}",
                       "-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={total_str}"])
        parts.append(f"[{ain}:a]lowpass=f=320,volume=0.10[ap];[{ain+1}:a]lowpass=f=220,volume=0.04[as];[ap][as]amix=inputs=2:duration=shortest,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[abed]")

    parts.append(f"[{pa}][abed]amix=inputs=2:duration=first:normalize=0,afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out}:d=0.30,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    gpath = work_dir / "stitch.ff"
    gpath.write_text(";\n".join(parts), encoding="utf-8")
    tmp_mp4 = work_dir / "final_reel.tmp.mp4"
    _run_ffmpeg([*inputs, "-filter_complex_script", str(gpath), "-map", "[vout]", "-map", "[aout]",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-level", "4.1",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                 "-t", total_str, str(tmp_mp4)])
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp_mp4), str(final_mp4))
    return total_dur


# ---------------------------------------------------------------------------
# Manifest, AEDT 2-Hour Guard & Meta IG Graph API Publisher
# ---------------------------------------------------------------------------

def now_aedt() -> datetime:
    return datetime.now(AEDT)


def build_2h_slot_key(dt: datetime) -> str:
    s = dt - timedelta(hours=1)
    return f"{s.strftime('%Y-%m-%d')}-H{((s.hour // 2) * 2 + 1) % 24:02d}-AEDT"


def build_caption_and_comment(topic: TopicSpec) -> tuple[str, str]:
    bullets = "\n".join(f"• {b.headline}" for b in topic.beats[1:-1])
    if topic.cta_mode == "follow_for_more":
        cta = "Save this breakdown & follow for more faceless AI + digital product builds."
        cmt = "Save this for later and follow for more daily 90-minute systems."
    else:
        cta = "Save this breakdown & grab the starter templates at the link in my bio."
        cmt = "Link in my bio for the templates and 90-minute launch systems."
    return f"{topic.hook}\n\n{bullets}\n\n{cta}\n\n{' '.join(topic.hashtags[:5])}".strip(), cmt


def stage_plan_topic(topic: TopicSpec, dt_aedt: datetime, llm_meta: dict[str, Any]) -> DirectorPlan:
    caption, _ = build_caption_and_comment(topic)
    chash = hashlib.sha256(json.dumps({"slug": topic.slug, "hook": topic.hook, "cta": topic.cta_mode,
                                       "beats": [b.headline + b.voiceover for b in topic.beats]}, sort_keys=True).encode()).hexdigest()
    return DirectorPlan(topic.slug, topic.hook, topic.cta_mode, topic.cta_keyword, caption, topic.beats,
                        XFADE_SEC, chash, dt_aedt.isoformat(timespec="seconds"), build_2h_slot_key(dt_aedt), llm_meta)


def write_manifest(plan: DirectorPlan, cards: list[RenderedCard], total_dur: Decimal, manifest_path: Path, voice_used: bool, final_mp4: Path) -> dict[str, Any]:
    _, cmt = build_caption_and_comment(TopicSpec(plan.topic_slug, plan.hook, plan.cta_mode, plan.cta_keyword, (), plan.beats))
    beats_sum, cur = [], Decimal("0")
    for i, c in enumerate(cards):
        beats_sum.append({"beat_id": c.beat.beat_id, "card_type": c.beat.card_type, "headline": c.beat.headline,
                          "voiceover": c.beat.voiceover, "duration_sec": fmt_dec(c.duration_sec, "0.01"),
                          "start_sec": fmt_dec(cur, "0.01"), "end_sec": fmt_dec(cur + c.duration_sec, "0.01")})
        cur = cur + c.duration_sec - (plan.xfade_sec if i < len(cards) - 1 else Decimal("0"))
    payload = {
        "hook": plan.hook, "beats": beats_sum, "caption": plan.caption, "comment_msg": cmt,
        "cta_mode": plan.cta_mode, "cta_keyword": plan.cta_keyword, "content_hash": plan.content_hash,
        "aedt_timestamp": plan.aedt_timestamp, "slot_key": plan.slot_key, "topic_slug": plan.topic_slug,
        "duration_sec": fmt_dec(total_dur, "0.01"), "resolution": f"{WIDTH}x{HEIGHT}", "fps": FPS,
        "voice": VOICE_NAME if voice_used else "none", "llm_meta": plan.llm_meta, "output_video": final_mp4.name,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def _http_json(url: str, method: str = "GET", form: dict[str, str] | None = None, timeout: int = 30) -> dict[str, Any]:
    from urllib.parse import urlencode
    req = urllib.request.Request(url, data=(urlencode(form).encode("utf-8") if form else None), method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"error": {"http_status": e.code, "body": e.read().decode("utf-8", errors="replace")[:300]}}


def stage_publish_to_ig(output_dir: Path) -> None:
    tok, uid = os.getenv("IG_ACCESS_TOKEN", "").strip(), os.getenv("IG_USER_ID", "").strip()
    if not tok or not uid:
        raise ValueError("Missing IG_ACCESS_TOKEN or IG_USER_ID")
    vp, mp = output_dir / "final_reel.mp4", output_dir / "manifest.json"
    if not vp.exists() or vp.stat().st_size < 10_000 or not mp.exists():
        raise FileNotFoundError(f"Missing final_reel.mp4 or manifest.json in {output_dir}")
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    if any(m in json.dumps(manifest).lower() for m in WATERMARK_BLOCKLIST):
        raise ValueError("Blocked watermarked metadata marker")

    repo = os.getenv("GITHUB_REPOSITORY", "samsivaji1297-byte/FMMediaEnterprises-Hub")
    vurl = f"https://raw.githubusercontent.com/{repo}/main/DistributionPlatforms/Instagram/ReelsAestheticHowTo/final_reel.mp4"
    for att in range(1, 13):
        try:
            with urllib.request.urlopen(urllib.request.Request(vurl, method="HEAD"), timeout=10) as r:
                if r.status == 200 and int(r.headers.get("Content-Length", "0")) > 10_000:
                    break
        except Exception:
            pass
        print(f"Waiting for CDN ({att}/12)...")
        time.sleep(5)
    else:
        raise TimeoutError(f"CDN timeout: {vurl}")

    resp: dict[str, Any] = {}
    for _ in range(3):
        resp = _http_json(f"https://graph.facebook.com/v19.0/{uid}/media", "POST",
                          {"media_type": "REELS", "video_url": vurl, "caption": manifest["caption"],
                           "share_to_feed": "true", "thumb_offset": "0", "access_token": tok})
        if "id" in resp:
            break
        time.sleep(10)
    if "id" not in resp:
        raise RuntimeError(f"IG container failed: {resp}")
    cid = resp["id"]
    for _ in range(15):
        sr = _http_json(f"https://graph.facebook.com/v19.0/{cid}?fields=status_code,status&access_token={tok}", timeout=15)
        if sr.get("status_code") == "FINISHED":
            break
        if sr.get("status_code") == "ERROR":
            raise RuntimeError(f"Meta Reel error: {sr}")
        time.sleep(10)
    else:
        raise TimeoutError("Meta container timeout")
    time.sleep(10)
    pub = _http_json(f"https://graph.facebook.com/v19.0/{uid}/media_publish", "POST", {"creation_id": cid, "access_token": tok})
    if "id" not in pub:
        raise RuntimeError(f"IG publish failed: {pub}")
    mid = pub["id"]
    print(f"Published Reel! IG Post ID: {mid}")
    if manifest.get("comment_msg"):
        _http_json(f"https://graph.facebook.com/v19.0/{mid}/comments", "POST", {"message": manifest["comment_msg"], "access_token": tok}, 15)
    if sf := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(sf, "a", encoding="utf-8") as fh:
            fh.write(f"### Aesthetic How-To Reel Published\n| Field | Value |\n|---|---|\n| **IG Post ID** | `{mid}` |\n| **Hook** | {manifest.get('hook')} |\n| **Voice** | `{manifest.get('voice')}` |\n| **Duration** | {manifest.get('duration_sec')}s |\n\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["generate", "publish"], default="generate")
    p.add_argument("--output-dir", type=Path, default=STAGING_DIR)
    p.add_argument("--preset-index", type=int, default=None)
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--preferred-tier", choices=["gemini", "groq", "openrouter"], default="gemini")
    p.add_argument("--cta-mode", choices=["follow_for_more", "link_in_bio"], default=None)
    p.add_argument("--audio", type=Path, default=None)
    p.add_argument("--no-voice", action="store_true")
    p.add_argument("--force", action="store_true")
    args = p.parse_args(argv)

    if args.mode == "publish":
        stage_publish_to_ig(args.output_dir)
        return 0

    dt = now_aedt()
    slot_key = build_2h_slot_key(dt)
    state_file, hist_file = args.output_dir / "cron_state.json", args.output_dir / "topic_history.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {"slots": {}}
    if not args.force and state.get("slots", {}).get(slot_key, {}).get("status") == "completed":
        print(json.dumps({"skipped": True, "slot_key": slot_key}))
        return 0

    topic, llm_meta = resolve_topic_and_cta(dt, hist_file, args.preset_index, not args.no_llm, args.preferred_tier, args.cta_mode)
    plan = stage_plan_topic(topic, dt, llm_meta)
    final_mp4, manifest_path = args.output_dir / "final_reel.mp4", args.output_dir / "manifest.json"
    fonts = _discover_fonts()

    with tempfile.TemporaryDirectory(prefix="kallaway_reel_", dir="/tmp") as tmp:
        wdir = Path(tmp)
        cards = stage_render_cards(plan, wdir, fonts, enable_voice=not args.no_voice)
        total_dur = stage_assemble_video(plan, cards, wdir, final_mp4, fonts, args.audio)
        voice_used = any(c.voice.audio_path is not None for c in cards)

    manifest = write_manifest(plan, cards, total_dur, manifest_path, voice_used, final_mp4)
    slots = state.setdefault("slots", {})
    slots[slot_key] = {"status": "completed", "aedt_timestamp": plan.aedt_timestamp, "slug": plan.topic_slug, "content_hash": plan.content_hash}
    for old in sorted(slots.keys())[:-48]:
        slots.pop(old, None)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    _save_history(hist_file, {"aedt_timestamp": plan.aedt_timestamp, "slot_key": slot_key, "slug": plan.topic_slug, "hook": plan.hook})
    print(json.dumps({"skipped": False, "final_reel": str(final_mp4), "manifest": manifest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

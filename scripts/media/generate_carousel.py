import argparse
import html
import json
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

try:
    from zoneinfo import ZoneInfo
    SYDNEY_TZ = ZoneInfo("Australia/Sydney")
except Exception:
    SYDNEY_TZ = timezone(timedelta(hours=11))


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
METRICS_PATH = CAROUSEL_DIR / "carousel_metrics.json"
QUEUE_PATH = CAROUSEL_DIR / "carousel_queue.json"

BRAND_HANDLE = "@THE_FINALMINDSET"

SEARCH_PHRASES = [
    "make money with AI without showing your face",
    "know if your reel will work before you post it",
    "how to run a one-person business with AI",
]

COMPRESSION_CLOSERS = [
    "Full operating breakdown inside Compression System — IG bio #5 / Threads #1.",
    "Want the quiet system behind this? Compression System is at IG bio #5 / Threads #1.",
    "Built to ship without noise — start at Compression System (IG bio #5 / Threads #1).",
]

HOOK_FAMILIES = {
    "A": {
        "name": "Steal-my-system",
        "variants": [
            ("STEAL MY SYSTEM", "SYSTEM"),
            ("MY PAGE STUDIES WINNERS AT 6AM", "WINNERS"),
            ("THE 6AM SYSTEM", "6AM"),
        ],
        "format": "pipeline",
        "search_phrase": "how to run a one-person business with AI",
    },
    "B": {
        "name": "Predict-before-posting",
        "variants": [
            ("WILL IT WORK?", "WORK"),
            ("SCORE IT BEFORE YOU POST", "SCORE"),
            ("3 CHECKS BEFORE POSTING", "CHECKS"),
        ],
        "format": "checklist",
        "search_phrase": "know if your reel will work before you post it",
    },
    "C": {
        "name": "Runs-while-you-sleep",
        "variants": [
            ("RUNS WHILE I SLEEP", "SLEEP"),
            ("AI POSTED. I WALKED.", "WALKED"),
            ("FACELESS. ASLEEP. POSTING.", "FACELESS"),
        ],
        "format": "pipeline",
        "search_phrase": "make money with AI without showing your face",
    },
    "D": {
        "name": "Stop-trading-time",
        "variants": [
            ("STOP TRADING TIME", "TIME"),
            ("YOU OWN A JOB", "JOB"),
            ("CREATE ONCE. SELL REPEATEDLY.", "REPEATEDLY"),
        ],
        "format": "pipeline",
        "search_phrase": "make money with AI without showing your face",
    },
    "E": {
        "name": "Real-numbers",
        "variants": [
            ("REAL NUMBERS. NO ONE TELLS YOU.", "NUMBERS"),
            ("REAL STATS. HONEST ZEROS.", "ZEROS"),
        ],
        "format": "telemetry",
        "search_phrase": "how to run a one-person business with AI",
    },
    "F": {
        "name": "One-asset-clock",
        "variants": [
            ("ONE ASSET THIS MONTH", "ASSET"),
            ("90 MINUTES. ONE ASSET.", "90"),
            ("BUILD IT THIS WEEKEND", "BUILD"),
        ],
        "format": "checklist",
        "search_phrase": "make money with AI without showing your face",
    },
    "G": {
        "name": "Saved-folder-swap",
        "variants": [
            ("YOUR SAVED FOLDER ISN'T A BUSINESS", "BUSINESS"),
            ("10 IDEAS. ZERO ASSETS.", "ZERO"),
        ],
        "format": "checklist",
        "search_phrase": "how to run a one-person business with AI",
    },
}

# 42 Faceless Digital Products Lane topics (7 families x 6 angles)
FACELESS_TOPIC_MATRIX = [
    {"id": "faceless-a1-6am-scan", "lane": "faceless", "family": "A", "variant_idx": 0, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "harvest", "angle": "Walk through the exact 6am outlier scan, hook bank, draft render, and post log that runs a faceless page daily."},
    {"id": "faceless-a2-winner-study", "lane": "faceless", "family": "A", "variant_idx": 1, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "harvest", "angle": "How studying breakout formats at 6am beats guessing topics from scratch before building a digital product."},
    {"id": "faceless-a3-same-door-loop", "lane": "faceless", "family": "A", "variant_idx": 2, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "origin_bw", "angle": "One proven hook door tested across rotated slide bodies so distribution finds the winner instead of restarting daily."},
    {"id": "faceless-a4-named-jobs", "lane": "faceless", "family": "A", "variant_idx": 0, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "harvest", "angle": "Why breaking a one-person AI content workflow into timed named jobs eliminates burnout and missed days."},
    {"id": "faceless-a5-hook-bank-queue", "lane": "faceless", "family": "A", "variant_idx": 1, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "harvest", "angle": "Inside a structured hook bank: turning demand signals into queued 6-slide decks without showing your face."},
    {"id": "faceless-a6-verdict-remake", "lane": "faceless", "family": "A", "variant_idx": 2, "pillar": "FACELESS SYSTEMS", "archetype": "Steal-my-system", "visual_variant": "origin_bw", "angle": "How a 7-day verdict and remake loop turns low-view experiments into compounding digital product traffic."},

    {"id": "faceless-b1-prepost-score", "lane": "faceless", "family": "B", "variant_idx": 0, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "harvest", "angle": "Score your faceless carousel before hitting publish: cover tension gap, search header clarity, and save trigger."},
    {"id": "faceless-b2-3-checks", "lane": "faceless", "family": "B", "variant_idx": 2, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "harvest", "angle": "Three fast pre-post checks that catch weak covers, cluttered text, and dead CTAs before distribution sees them."},
    {"id": "faceless-b3-withheld-gap", "lane": "faceless", "family": "B", "variant_idx": 1, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "harvest", "angle": "Never answer the cover question on slide 1: how scoring the curiosity gap doubles swipe-through."},
    {"id": "faceless-b4-save-trigger", "lane": "faceless", "family": "B", "variant_idx": 0, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "origin_bw", "angle": "Why checklists and summary boards on slide 5 outperform vague motivation when buyers search for fixes."},
    {"id": "faceless-b5-overflow-qa", "lane": "faceless", "family": "B", "variant_idx": 1, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "harvest", "angle": "Visual clutter kills faceless carousels silently: checking negative space, single tension word, and zero overlap."},
    {"id": "faceless-b6-stop-posting-blind", "lane": "faceless", "family": "B", "variant_idx": 2, "pillar": "PRE-POST QA", "archetype": "Predict-before-posting", "visual_variant": "harvest", "angle": "Posting blind wastes good ideas; use a repeatable checkpoint card before shipping any AI-assisted deck."},

    {"id": "faceless-c1-quiet-cadence", "lane": "faceless", "family": "C", "variant_idx": 0, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "harvest", "angle": "How scheduled faceless decks stay visible around the clock while you stay off camera and guard your focus."},
    {"id": "faceless-c2-ai-posted-walked", "lane": "faceless", "family": "C", "variant_idx": 1, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "harvest", "angle": "Build the pipeline once and let the schedule publish clean digital-asset education while you step away."},
    {"id": "faceless-c3-no-camera-stack", "lane": "faceless", "family": "C", "variant_idx": 2, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "origin_bw", "angle": "Zero studio lighting, zero filming, zero talking-head retakes: the plain-text faceless asset workflow."},
    {"id": "faceless-c4-one-person-ops", "lane": "faceless", "family": "C", "variant_idx": 0, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "harvest", "angle": "Running a solo digital product pipeline with automated quality gates instead of 24/7 phone babysitting."},
    {"id": "faceless-c5-clean-comment-loop", "lane": "faceless", "family": "C", "variant_idx": 2, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "harvest", "angle": "Replacing spammy comment-token funnels with an honest two-option fork and clean bio bridge."},
    {"id": "faceless-c6-evergreen-shelf", "lane": "faceless", "family": "C", "variant_idx": 1, "pillar": "AI AUTOMATION", "archetype": "Runs-while-you-sleep", "visual_variant": "harvest", "angle": "Why evergreen checklist decks keep collecting saves days after publishing without manual boosting."},

    {"id": "faceless-d1-create-once", "lane": "faceless", "family": "D", "variant_idx": 2, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "harvest", "angle": "Packaging one recurring problem into a digital checklist or template so effort compounds instead of resetting."},
    {"id": "faceless-d2-own-a-job", "lane": "faceless", "family": "D", "variant_idx": 1, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "origin_bw", "angle": "Freelancing and overtime cap your ceiling; building faceless digital assets decouples delivery from hours."},
    {"id": "faceless-d3-hours-to-assets", "lane": "faceless", "family": "D", "variant_idx": 0, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "harvest", "angle": "Turning the questions people already ask you into a structured faceless product others can download anytime."},
    {"id": "faceless-d4-zero-inventory", "lane": "faceless", "family": "D", "variant_idx": 2, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "harvest", "angle": "Digital files carry zero shipping overhead and infinite shelf life when built around a concrete bottleneck."},
    {"id": "faceless-d5-quiet-distribution", "lane": "faceless", "family": "D", "variant_idx": 0, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "harvest", "angle": "Search-first captions and saveable carousels act as quiet storefronts without loud sales tactics."},
    {"id": "faceless-d6-weekend-shift", "lane": "faceless", "family": "D", "variant_idx": 1, "pillar": "ASSET LEVERAGE", "archetype": "Stop-trading-time", "visual_variant": "origin_bw", "angle": "The math difference between selling another week of hours versus shipping one repeatable digital solution."},

    {"id": "faceless-e1-honest-telemetry", "lane": "faceless", "family": "E", "variant_idx": 0, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "harvest", "angle": "Show dated queue counts, hook bank totals, and honest zero-metric rows to prove how real testing starts."},
    {"id": "faceless-e2-honest-zeros", "lane": "faceless", "family": "E", "variant_idx": 1, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "harvest", "angle": "Why low initial views and honest zeros are normal early data—and why judging at 7 days beats quitting on day 1."},
    {"id": "faceless-e3-saves-per-1k", "lane": "faceless", "family": "E", "variant_idx": 0, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "origin_bw", "angle": "Tracking saves and profile visits per 1,000 impressions instead of chasing empty vanity reach."},
    {"id": "faceless-e4-three-deck-rule", "lane": "faceless", "family": "E", "variant_idx": 1, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "harvest", "angle": "Never kill a hook family on one slow post: the 3-deck judgment floor backed by real dated queue logs."},
    {"id": "faceless-e5-zero-fake-claims", "lane": "faceless", "family": "E", "variant_idx": 0, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "harvest", "angle": "Why transparent process receipts build deeper buyer trust than inflated screenshot hype."},
    {"id": "faceless-e6-daily-packet-math", "lane": "faceless", "family": "E", "variant_idx": 1, "pillar": "PUBLIC TELEMETRY", "archetype": "Real-numbers", "visual_variant": "harvest", "angle": "Inside the daily review ledger: counting shipped slides, saved decks, and retired hooks in public."},

    {"id": "faceless-f1-90min-asset", "lane": "faceless", "family": "F", "variant_idx": 1, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "harvest", "angle": "A focused 90-minute sprint to outline, format, and package one simple faceless digital guide."},
    {"id": "faceless-f2-one-this-month", "lane": "faceless", "family": "F", "variant_idx": 0, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "harvest", "angle": "Twelve months of finishing one real digital asset a month beats twelve months of unfinished big ideas."},
    {"id": "faceless-f3-weekend-build", "lane": "faceless", "family": "F", "variant_idx": 2, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "origin_bw", "angle": "Friday problem pick, Saturday checklist build, Sunday carousel launch: one weekend asset loop."},
    {"id": "faceless-f4-narrow-fix", "lane": "faceless", "family": "F", "variant_idx": 1, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "harvest", "angle": "Why small, narrow templates ship in 90 minutes while bloated courses sit in drafts for months."},
    {"id": "faceless-f5-ai-draft-human-edit", "lane": "faceless", "family": "F", "variant_idx": 2, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "harvest", "angle": "Using AI to draft structure in 20 minutes and spending 70 minutes making the logic sharp and human."},
    {"id": "faceless-f6-ship-before-polish", "lane": "faceless", "family": "F", "variant_idx": 0, "pillar": "SHIPPING CADENCE", "archetype": "One-asset-clock", "visual_variant": "harvest", "angle": "Putting a deadline on one minimum viable asset so real audience saves guide version 2."},

    {"id": "faceless-g1-saved-not-biz", "lane": "faceless", "family": "G", "variant_idx": 0, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "harvest", "angle": "Your saved folder feels productive until you audit how many actual assets you shipped from it this quarter."},
    {"id": "faceless-g2-10-ideas-zero", "lane": "faceless", "family": "G", "variant_idx": 1, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "harvest", "angle": "Ten bookmarked AI prompts earn nothing sitting idle; pick one and turn it into a working checklist today."},
    {"id": "faceless-g3-bookmark-audit", "lane": "faceless", "family": "G", "variant_idx": 0, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "origin_bw", "angle": "A 15-minute rule for emptying your saved folder: build from it, archive it, or delete it."},
    {"id": "faceless-g4-viewer-to-builder", "lane": "faceless", "family": "G", "variant_idx": 1, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "harvest", "angle": "The shift from collecting faceless business tips to publishing your own tested workflow."},
    {"id": "faceless-g5-one-folder-one-file", "lane": "faceless", "family": "G", "variant_idx": 0, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "harvest", "angle": "Convert your top 5 saved lessons on one topic into a clean 1-page PDF people can actually use."},
    {"id": "faceless-g6-stop-collecting", "lane": "faceless", "family": "G", "variant_idx": 1, "pillar": "CONSUMPTION TO ASSET", "archetype": "Saved-folder-swap", "visual_variant": "harvest", "angle": "More tutorials only add friction once you already know the next 90-minute step."},
]

# Original 18 Mindset Topics (minority share in mixed 60-topic matrix)
MINDSET_TOPIC_MATRIX = [
    {"id": "salary-ceiling-trap", "lane": "mindset", "family": "M", "variant_idx": 0, "pillar": "WEALTH & OWNERSHIP", "archetype": "Loss Aversion", "visual_variant": "origin_bw", "angle": "Why trading all your best morning hours for a capped paycheck leaves zero assets you own—and how 90 morning minutes flips the math."},
    {"id": "unpaid-expertise-bleed", "lane": "mindset", "family": "M", "variant_idx": 1, "pillar": "WEALTH & OWNERSHIP", "archetype": "Loss Aversion", "visual_variant": "origin_bw", "angle": "You already solve problems people pay to fix; giving shortcuts away free while waiting to feel qualified costs years of leverage."},
    {"id": "morning-focus-theft", "lane": "mindset", "family": "M", "variant_idx": 2, "pillar": "GETTING AHEAD", "archetype": "Loss Aversion", "visual_variant": "origin_bw", "angle": "Giving your sharpest morning hours to inboxes and feeds guarantees exhausted afternoons and zero personal assets built."},
    {"id": "eighty-percent-graveyard", "lane": "mindset", "family": "M", "variant_idx": 3, "pillar": "EXECUTION & SHIPPING", "archetype": "Loss Aversion", "visual_variant": "origin_bw", "angle": "An 80%-finished product or goal earns nothing and steals months of focus. Perfectionism at the finish line is fear in a suit."},
    {"id": "credentials-vs-proof", "lane": "mindset", "family": "M", "variant_idx": 4, "pillar": "STATUS & AUTHORITY", "archetype": "Industry Lie", "visual_variant": "origin_bw", "angle": "Extra certificates and courses prove compliance; shipped public proof commands instant trust and authority."},
    {"id": "zero-follower-income", "lane": "mindset", "family": "M", "variant_idx": 5, "pillar": "WEALTH & OWNERSHIP", "archetype": "Industry Lie", "visual_variant": "origin_bw", "angle": "You don't need 10,000 followers to build independent leverage—people searching for a real fix only care if your solution works."},
    {"id": "motivation-myth", "lane": "mindset", "family": "M", "variant_idx": 6, "pillar": "SELF-RESPECT", "archetype": "Industry Lie", "visual_variant": "origin_bw", "angle": "Motivation gives 3-day bursts followed by 2 weeks of guilt. Unbreakable self-trust comes from one non-negotiable daily rule."},
    {"id": "six-week-launch-lie", "lane": "mindset", "family": "M", "variant_idx": 7, "pillar": "EXECUTION & SHIPPING", "archetype": "Industry Lie", "visual_variant": "origin_bw", "angle": "Complex 6-week launch calendars exist to sell bloat. Solo operators validate real demand in one 90-minute sprint."},
    {"id": "quiet-proof-vs-loud-talk", "lane": "mindset", "family": "M", "variant_idx": 8, "pillar": "STATUS & AUTHORITY", "archetype": "Asymmetric Contrast", "visual_variant": "origin_bw", "angle": "Announcing big goals gives cheap applause now and quiet embarrassment later. Quiet daily shipping builds real authority."},
    {"id": "owned-asset-vs-overtime", "lane": "mindset", "family": "M", "variant_idx": 9, "pillar": "WEALTH & OWNERSHIP", "archetype": "Asymmetric Contrast", "visual_variant": "origin_bw", "angle": "Grinding 60 hours a week hits a physical wall; one useful digital asset packaged once works every hour you don't."},
    {"id": "zero-overhead-vs-bloat", "lane": "mindset", "family": "M", "variant_idx": 10, "pillar": "WEALTH & OWNERSHIP", "archetype": "Asymmetric Contrast", "visual_variant": "origin_bw", "angle": "Paying monthly software rent before making your first sale puts you behind. Lean execution makes asset #1 pure upside."},
    {"id": "ninety-day-135-hours", "lane": "mindset", "family": "M", "variant_idx": 11, "pillar": "GETTING AHEAD", "archetype": "Asymmetric Contrast", "visual_variant": "origin_bw", "angle": "90 focused minutes every morning for 90 days = 135 hours of deep asset building—more than most distracted adults do in 3 years."},
    {"id": "busywork-comfort-trap", "lane": "mindset", "family": "M", "variant_idx": 12, "pillar": "GETTING AHEAD", "archetype": "Audit Callout", "visual_variant": "origin_bw", "angle": "Feeling exhausted for 10 hours a day while moving zero personal needles means low-risk busywork replaced real leverage."},
    {"id": "consumption-dopamine-loop", "lane": "mindset", "family": "M", "variant_idx": 13, "pillar": "SELF-RESPECT", "archetype": "Audit Callout", "visual_variant": "origin_bw", "angle": "Bingeing podcasts, threads, and videos mimics progress with zero risk. Freeze consumption and ship for 90 minutes."},
    {"id": "fifteen-min-fragmentation", "lane": "mindset", "family": "M", "variant_idx": 14, "pillar": "DEEP FOCUS", "archetype": "Audit Callout", "visual_variant": "origin_bw", "angle": "Checking feeds every 15 minutes destroys working memory for 20 minutes after. High-value output lives past minute 30 of sealed focus."},
    {"id": "workspace-switching-avoidance", "lane": "mindset", "family": "M", "variant_idx": 15, "pillar": "EXECUTION & SHIPPING", "archetype": "Audit Callout", "visual_variant": "origin_bw", "angle": "Rebuilding Notion, apps, or planners twice a month feels disciplined while hiding fear of publishing real work."},
    {"id": "binary-kept-promises", "lane": "mindset", "family": "M", "variant_idx": 16, "pillar": "SELF-RESPECT", "archetype": "Binary Ultimatum", "visual_variant": "origin_bw", "angle": "Every morning you bargain out of your standard teaches your brain your word is optional. Make one 90-min block strictly binary: pass or 0."},
    {"id": "ninety-min-ship-or-kill", "lane": "mindset", "family": "M", "variant_idx": 17, "pillar": "EXECUTION & SHIPPING", "archetype": "Binary Ultimatum", "visual_variant": "origin_bw", "angle": "Half-finished ideas charge mental rent every day. Put your best draft on a 90-minute clock: go live today or archive it permanently."},
]

TOPIC_MATRIX_60 = FACELESS_TOPIC_MATRIX + MINDSET_TOPIC_MATRIX

HASHTAG_POOL = [
    ["#FacelessBusiness", "#DigitalProducts", "#OnePersonBusiness", "#AIWorkflow", "#BuildInPublic"],
    ["#DigitalAssets", "#SoloOperator", "#FacelessMarketing", "#ContentSystems", "#DeepWork"],
    ["#AISystems", "#Execution", "#AssetOwnership", "#90MinuteRule", "#CreatorSystems"],
]

# Design palettes: Harvest (primary) & Origin Black/White (flagship variant)
VISUAL_THEMES = {
    "harvest": {
        "bg": "#F2EFE9",
        "ink": "#111111",
        "muted": "#52524E",
        "accent": "#C83E2B",
        "panel_bg": "#E7E2D8",
        "panel_border": "#111111",
        "card_bg": "#FAF8F4",
        "badge_bg": "#111111",
        "badge_ink": "#F2EFE9",
    },
    "origin_bw": {
        "bg": "#0A0A0A",
        "ink": "#FFFFFF",
        "muted": "#A3A3A3",
        "accent": "#FFFFFF",
        "panel_bg": "#141414",
        "panel_border": "#3A3A3A",
        "card_bg": "#111111",
        "badge_bg": "#FFFFFF",
        "badge_ink": "#0A0A0A",
    },
}

CAROUSEL_CSS_TEMPLATE = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg: __BG__;
  --ink: __INK__;
  --muted: __MUTED__;
  --accent: __ACCENT__;
  --panel-bg: __PANEL_BG__;
  --panel-border: __PANEL_BORDER__;
  --card-bg: __CARD_BG__;
  --badge-bg: __BADGE_BG__;
  --badge-ink: __BADGE_INK__;
  --fit-scale: 1;
}
html, body {
  width: 1080px;
  height: 1350px;
  background: var(--bg);
  color: var(--ink);
  overflow: hidden;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
.slide-frame {
  width: 1080px;
  height: 1350px;
  padding: 68px 74px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 28px;
}
.top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 2px solid var(--panel-border);
  padding-bottom: 20px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  flex-shrink: 0;
}
.top-brand { color: var(--ink); }
.top-counter { color: var(--muted); }
.body-stage {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-start;
  gap: calc(28px * var(--fit-scale));
  min-height: 0;
}
.pinned-search {
  font-family: 'JetBrains Mono', monospace;
  font-size: calc(21px * var(--fit-scale));
  font-weight: 700;
  line-height: 1.35;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--badge-ink);
  background: var(--badge-bg);
  padding: 12px 18px;
  border: 2px solid var(--panel-border);
}
.kicker-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: calc(20px * var(--fit-scale));
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--accent);
}
.hook-main {
  font-weight: 900;
  font-size: calc(84px * var(--fit-scale));
  line-height: 1.03;
  letter-spacing: -0.03em;
  text-transform: uppercase;
  color: var(--ink);
  word-break: break-word;
}
.hook-main.body-headline {
  font-size: calc(64px * var(--fit-scale));
  line-height: 1.08;
}
.tension-word {
  display: inline-block;
  font-size: 1.24em;
  line-height: 0.95;
  color: var(--accent);
  border-bottom: 6px solid var(--accent);
  padding-bottom: 2px;
}
.sub-copy {
  font-size: calc(32px * var(--fit-scale));
  font-weight: 700;
  line-height: 1.38;
  color: var(--ink);
  max-width: 900px;
  word-break: break-word;
}
.sub-copy.muted {
  color: var(--muted);
  font-weight: 600;
  font-size: calc(28px * var(--fit-scale));
}
.receipt-panel {
  width: 100%;
  background: var(--panel-bg);
  border: 2px solid var(--panel-border);
  padding: calc(28px * var(--fit-scale)) calc(32px * var(--fit-scale));
  font-family: 'JetBrains Mono', monospace;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.receipt-header {
  font-size: calc(18px * var(--fit-scale));
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--muted);
  border-bottom: 2px dashed var(--panel-border);
  padding-bottom: 10px;
}
.receipt-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 20px;
  font-size: calc(24px * var(--fit-scale));
  font-weight: 700;
  line-height: 1.35;
}
.receipt-key { color: var(--muted); }
.receipt-val { color: var(--ink); text-align: right; }
.checkpoint-card {
  width: 100%;
  background: var(--card-bg);
  border: 3px solid var(--panel-border);
  padding: calc(26px * var(--fit-scale)) calc(30px * var(--fit-scale));
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.checkpoint-item {
  font-family: 'JetBrains Mono', monospace;
  font-size: calc(24px * var(--fit-scale));
  font-weight: 700;
  line-height: 1.35;
  color: var(--ink);
  border-left: 6px solid var(--accent);
  padding-left: 16px;
}
.bridge-box {
  width: 100%;
  background: var(--badge-bg);
  color: var(--badge-ink);
  padding: calc(28px * var(--fit-scale)) calc(32px * var(--fit-scale));
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.bridge-title {
  font-family: 'JetBrains Mono', monospace;
  font-size: calc(24px * var(--fit-scale));
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.bridge-sub {
  font-size: calc(26px * var(--fit-scale));
  font-weight: 700;
  line-height: 1.32;
}
.bottom-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-top: 2px solid var(--panel-border);
  padding-top: 20px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  flex-shrink: 0;
}
.swipe-cue { color: var(--accent); }
.save-cue { color: var(--muted); }
""".strip()

BANNED_PATTERNS = [
    (re.compile(r"\bdiagnostic\b", re.IGNORECASE), "Contains banned word 'Diagnostic'"),
    (re.compile(r"\bcomment\s+[\"']?[a-z0-9_-]{2,}[\"']?(?:\s+(?:below|to get|for))?", re.IGNORECASE), "Contains banned comment-token CTA"),
    (re.compile(r"\b(?:dm|message)\s+me\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Contains banned DM-token funnel"),
    (re.compile(r"\b(?:drop|type)\s+[\"'][a-z0-9_-]+[\"']", re.IGNORECASE), "Contains banned keyword-drop token"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "Contains raw URL"),
    (re.compile(r"\b(?:tier\s*[ab]|packet\.md|muse|generate_carousel|publish_carousel|groq|gemini)\b", re.IGNORECASE), "Contains internal-only name"),
    (re.compile(r"\b(?:synergy|game-changer|systemic leverage|operational blind spots|autonomous pipeline)\b", re.IGNORECASE), "Contains banned AI buzzword"),
    (re.compile(r"(?:make|earn|made|revenue|income|profit)\s*(?:of\s*)?\$\s*\d+|\b(?:six|seven|6|7)[-\s]figures?\b|\b\d+k\s*/\s*mo(?:nth)?\b|\bguaranteed\s+income\b", re.IGNORECASE), "Contains banned income claim"),
    (re.compile(r"(?:only|just|for|price|cost|buy|join)\s+\$\s*\d+|\$\s*\d+(?:\.\d{2})?\s*(?:/mo|per\s+month|usd|aud)\b|[£€]\s*\d+", re.IGNORECASE), "Contains banned price reference"),
]


def now_aedt() -> datetime:
    return datetime.now(SYDNEY_TZ)


def normalize_hook(text: str) -> str:
    cleaned = re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-z0-9\s]", "", cleaned.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def load_json_safe(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_history() -> list[dict]:
    """Backward-compatible loader: normalizes legacy list[str] and structured dict records."""
    raw = load_json_safe(HISTORY_PATH, [])
    if not isinstance(raw, list):
        return []
    entries = []
    for item in raw:
        if isinstance(item, str):
            entries.append({"topic_id": item, "family": "M", "variant": "", "hook": "", "timestamp": ""})
        elif isinstance(item, dict):
            entries.append({
                "topic_id": str(item.get("topic_id", "")),
                "family": str(item.get("family", "")),
                "variant": str(item.get("variant", "")),
                "hook": str(item.get("hook", "")),
                "timestamp": str(item.get("timestamp", "")),
            })
    return entries


def save_history(entry: dict, history: list[dict]) -> None:
    updated = (history + [entry])[-60:]
    HISTORY_PATH.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def collect_real_fm_telemetry(history: list[dict]) -> dict:
    """Reads real dated FM numbers from local repo files (honest zeros when absent)."""
    current = now_aedt()
    cutoff_7d = current - timedelta(days=7)

    decks_7d = 0
    for item in history:
        ts_str = item.get("timestamp")
        if not ts_str:
            continue
        try:
            ts = datetime.fromisoformat(ts_str)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= cutoff_7d:
                decks_7d += 1
        except Exception:
            pass

    metrics = load_json_safe(METRICS_PATH, {})
    queue = load_json_safe(QUEUE_PATH, [])
    queue_count = len(queue) if isinstance(queue, list) else int(queue.get("queued", 0) if isinstance(queue, dict) else 0)
    family_stats = metrics.get("families", {}) if isinstance(metrics, dict) else {}

    return {
        "date_aedt": current.strftime("%Y-%m-%d"),
        "clock_aedt": current.strftime("%H:%M AEDT"),
        "hook_bank_topics": len(TOPIC_MATRIX_60),
        "faceless_topics": len(FACELESS_TOPIC_MATRIX),
        "logged_decks_total": len(history),
        "logged_decks_7d": decks_7d,
        "queue_rows": queue_count,
        "saves_per_1k": metrics.get("saves_per_1k", 0) if isinstance(metrics, dict) else 0,
        "profile_per_1k": metrics.get("profile_per_1k", 0) if isinstance(metrics, dict) else 0,
        "verdict_score": metrics.get("last_verdict_score", 0) if isinstance(metrics, dict) else 0,
        "family_stats": family_stats,
    }


def get_family_weights(telemetry: dict) -> dict[str, float]:
    """Weights winning families up and retires bottom family after >=3 judged decks."""
    weights = {f: 1.0 for f in HOOK_FAMILIES}
    stats = telemetry.get("family_stats") or {}
    if not isinstance(stats, dict) or not stats:
        return weights

    judged = []
    for fam, info in stats.items():
        if fam not in weights or not isinstance(info, dict):
            continue
        decks = int(info.get("decks_judged", 0))
        score = float(info.get("saves_plus_profile_per_1k", 0.0))
        if info.get("retired"):
            weights[fam] = 0.0
        elif decks >= 3:
            judged.append((fam, score))

    if len(judged) >= 3:
        judged.sort(key=lambda x: x[1], reverse=True)
        top_fam = judged[0][0]
        bottom_fam = judged[-1][0]
        if weights[top_fam] > 0:
            weights[top_fam] = 2.0
        weights[bottom_fam] = 0.0

    return weights


def pick_next_topic(lane: str = "mixed", force_family: str | None = None) -> tuple[dict, list[dict], dict]:
    history = load_history()
    telemetry = collect_real_fm_telemetry(history)
    weights = get_family_weights(telemetry)

    cutoff_7d = now_aedt() - timedelta(days=7)
    recent_topic_ids = {h["topic_id"] for h in history[-15:] if h.get("topic_id")}
    recent_7d_variants: set[tuple[str, str]] = set()

    for h in history:
        ts_str = h.get("timestamp")
        if not ts_str:
            continue
        try:
            ts = datetime.fromisoformat(ts_str)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= cutoff_7d and h.get("family") and h.get("variant"):
                recent_7d_variants.add((h["family"], h["variant"]))
        except Exception:
            pass

    if lane == "faceless":
        pool = list(FACELESS_TOPIC_MATRIX)
    elif lane == "mindset":
        pool = list(MINDSET_TOPIC_MATRIX)
    else:
        pool = list(TOPIC_MATRIX_60)

    if force_family:
        fam_pool = [t for t in pool if t["family"] == force_family.upper()]
        if fam_pool:
            pool = fam_pool

    # Priority 1: Not retired, topic_id not in last 15, and door variant not used in last 7 days
    candidates = []
    for t in pool:
        fam = t["family"]
        if fam in weights and weights[fam] <= 0.0 and not force_family:
            continue
        if t["id"] in recent_topic_ids:
            continue
        if fam in HOOK_FAMILIES:
            variants = HOOK_FAMILIES[fam]["variants"]
            variant_text = variants[t["variant_idx"] % len(variants)][0]
            if (fam, variant_text) in recent_7d_variants and not force_family:
                continue
        candidates.append(t)

    # Priority 2 (12/day autonomous fallback): same door allowed with fresh topic_id/body rotation
    if not candidates:
        candidates = [
            t for t in pool
            if (t["family"] not in weights or weights[t["family"]] > 0.0 or force_family)
            and t["id"] not in recent_topic_ids
        ]

    # Priority 3: any active topic in pool
    if not candidates:
        candidates = [t for t in pool if weights.get(t["family"], 1.0) > 0.0] or pool

    if lane == "mixed":
        faceless_cands = [t for t in candidates if t["lane"] == "faceless"]
        mindset_cands = [t for t in candidates if t["lane"] == "mindset"]
        if faceless_cands and mindset_cands:
            candidates = faceless_cands if random.random() < 0.70 else mindset_cands

    cand_weights = [weights.get(t["family"], 1.0) for t in candidates]
    selected = random.choices(candidates, weights=cand_weights, k=1)[0]
    return selected, history, telemetry


def resolve_door_spec(topic: dict) -> dict:
    fam = topic["family"]
    if fam in HOOK_FAMILIES:
        fam_info = HOOK_FAMILIES[fam]
        variants = fam_info["variants"]
        hook_text, tension_word = variants[topic["variant_idx"] % len(variants)]
        return {
            "family": fam,
            "family_name": fam_info["name"],
            "hook_text": hook_text,
            "tension_word": tension_word,
            "format": fam_info["format"],
            "search_phrase": fam_info["search_phrase"],
        }
    return {
        "family": "M",
        "family_name": topic["archetype"],
        "hook_text": "",
        "tension_word": "",
        "format": "pipeline",
        "search_phrase": SEARCH_PHRASES[2],
    }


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


def apply_tension_word(sanitized_html: str, tension_word: str) -> str:
    word = (tension_word or "").strip()
    if not word:
        plain = re.sub(r"<[^>]+>", " ", sanitized_html)
        candidates = [w for w in re.findall(r"[A-Za-z0-9]+", plain) if len(w) >= 4]
        word = candidates[-1] if candidates else ""
    if not word:
        return sanitized_html

    pattern = re.compile(rf"\b({re.escape(html.escape(word))})\b", re.IGNORECASE)
    if pattern.search(sanitized_html):
        return pattern.sub(r'<span class="tension-word">\1</span>', sanitized_html, count=1)
    return sanitized_html


def count_words(text: str) -> int:
    plain = re.sub(r"<br\s*/?>", " ", text or "", flags=re.IGNORECASE)
    plain = re.sub(r"<[^>]+>", " ", plain)
    return len(re.findall(r"[A-Za-z0-9']+", plain))


def auto_repair_deck(deck: dict) -> dict:
    """Repairs minor deterministic drift (Slide 6 bridge, closer, fork question) in autonomous mode."""
    slides = deck.get("slides") or []
    if len(slides) == 6:
        slides[5]["ctaLabel"] = "COMPRESSION SYSTEM • IG BIO #5 / THREADS #1"

    caption = str(deck.get("caption") or "").strip()
    if caption and "compression system" not in caption.lower():
        caption = f"{caption}\n\n{random.choice(COMPRESSION_CLOSERS)}"
        deck["caption"] = caption

    first_comment = str(deck.get("first_comment") or "").strip()
    if not first_comment:
        first_comment = (
            "Full system map sits inside Compression System (IG bio #5 / Threads #1). "
            "Which bottleneck hits you harder: (A) finding hooks or (B) shipping daily?"
        )
    elif "?" not in first_comment:
        first_comment = f"{first_comment} Which option fits best right now: (A) clarity or (B) consistency?"
    deck["first_comment"] = first_comment
    return deck


def validate_deck(deck: dict, history: list[dict]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    slides = deck.get("slides") or []

    if len(slides) != 6:
        errors.append(f"Expected exactly 6 slides, got {len(slides)}")
        return False, errors

    slide_nums = [int(s.get("slideNumber", 0)) for s in slides]
    if slide_nums != [1, 2, 3, 4, 5, 6]:
        errors.append(f"Slide numbers must be 1..6, got {slide_nums}")

    cover = slides[0]
    cover_words = count_words(str(cover.get("mainText", "")))
    if cover_words == 0 or cover_words > 10:
        errors.append(f"Cover headline word count {cover_words} outside 1..10 hard limit")
    elif cover_words > 7 and deck.get("lane") == "faceless":
        errors.append(f"Faceless cover headline has {cover_words} words (limit <=7)")

    # For freeform mindset hooks, block duplicates in last 15 runs; for faceless doors, block exact (topic_id, hook) in last 5
    cover_norm = normalize_hook(str(cover.get("mainText", "")))
    if deck.get("lane") == "mindset":
        recent_mindset_hooks = {
            normalize_hook(h.get("hook", ""))
            for h in history[-15:]
            if h.get("family") == "M" and h.get("hook")
        }
        if cover_norm and cover_norm in recent_mindset_hooks:
            errors.append(f"Duplicate mindset cover hook in last 15 runs: '{cover.get('mainText')}'")

    text_chunks = [
        ("caption", str(deck.get("caption", ""))),
        ("first_comment", str(deck.get("first_comment", ""))),
    ]
    for idx, slide in enumerate(slides, start=1):
        for field in ("kicker", "pinnedSearch", "mainText", "subText", "receiptHeader", "ctaLabel"):
            val = slide.get(field)
            if val:
                text_chunks.append((f"slide {idx} {field}", str(val)))
        for row in slide.get("receiptRows") or []:
            text_chunks.append((f"slide {idx} receipt", f"{row.get('label', '')} {row.get('value', '')}"))
        for chk in slide.get("checkpoints") or []:
            text_chunks.append((f"slide {idx} checkpoint", str(chk)))

    for location, txt in text_chunks:
        for pattern, msg in BANNED_PATTERNS:
            if pattern.search(txt):
                errors.append(f"{msg} in {location}: '{txt[:80]}'")

    if "compression system" not in str(deck.get("caption", "")).lower():
        errors.append("Caption missing Compression System bridge")
    if "?" not in str(deck.get("first_comment", "")):
        errors.append("First comment missing open-question fork")

    return len(errors) == 0, errors


def build_prompt(topic: dict, door: dict, telemetry: dict, retry_feedback: list[str] | None = None) -> str:
    closer_line = random.choice(COMPRESSION_CLOSERS)
    pinned_search = door["search_phrase"]
    is_faceless = topic["lane"] == "faceless"

    hook_instruction = (
        f'Use this exact Cover Hook on Slide 1: "{door["hook_text"]}" with tensionWord "{door["tension_word"]}"'
        if door["hook_text"]
        else "Write a <=7-word ALL-CAPS cover hook with one single tensionWord."
    )
    lane_context = (
        "crafting a 6-slide faceless Instagram carousel about AI-assisted digital product systems"
        if is_faceless
        else "crafting a 6-slide Instagram carousel about personal leverage, deep focus, and asset ownership"
    )
    feedback_block = ""
    if retry_feedback:
        feedback_block = "\nFIX THESE PREVIOUS VALIDATION ERRORS:\n- " + "\n- ".join(retry_feedback) + "\n"

    return f"""
You are a sharp, plain-spoken operator {lane_context}.

ASSIGNED TOPIC & DOOR:
- Pillar: {topic['pillar']}
- Hook Family: {door['family']} ({door['family_name']})
- Format Bias: {door['format']}
- Core Angle: {topic['angle']}
- Pinned Search Header (Slide 1): "{pinned_search}"
- {hook_instruction}

VERIFIED REAL TELEMETRY (DATED {telemetry['date_aedt']} — USE ONLY THESE REAL NUMBERS, HONEST ZEROS INCLUDED):
- Date: {telemetry['date_aedt']} ({telemetry['clock_aedt']})
- Hook-bank topic slots: {telemetry['hook_bank_topics']} ({telemetry['faceless_topics']} faceless)
- Logged decks total: {telemetry['logged_decks_total']}
- Logged decks last 7d: {telemetry['logged_decks_7d']}
- Queue rows ready: {telemetry['queue_rows']}
- Saves per 1k: {telemetry['saves_per_1k']}
- Profile visits per 1k: {telemetry['profile_per_1k']}
- Verdict score: {telemetry['verdict_score']}

STRICT COMPLIANCE RULES (ZERO EXCEPTIONS):
1. NEVER use the word "Diagnostic" anywhere.
2. NEVER include prices ($29, $97, etc.), income claims ($10k/mo, made $500, 6-figures), or fake metrics.
3. NEVER use comment-token CTAs (NO "comment SYSTEM", NO "DM me", NO "drop a keyword").
4. NEVER put raw URLs (no https://, no www.).
5. NEVER mention internal names (no "Tier A", "Tier B", "PACKET.md", "Muse", "generate_carousel", "publish_carousel", "Groq", "Gemini").
6. Cover headline MUST be <=7 words and withhold the payoff (create a gap, never answer it on Slide 1).

SLIDE ARCHITECTURE (EXACTLY 6 SLIDES):
- Slide 1 (Cover/door): slideNumber 1, pinnedSearch ("HOW TO: {pinned_search}"), mainText (<=7 words ALL CAPS), tensionWord (1 single word from mainText), subText (short 4-7 word gap cue).
- Slide 2 (The pain/fork): slideNumber 2, kicker "01 // THE FORK", mainText (want vs don't-have in one punchy line), subText (name the wrong default habit clearly).
- Slide 3 (System beat 1): slideNumber 3, kicker "02 // SYSTEM BEAT 01", mainText (named job + clock time e.g. "06:00 // OUTLIER SCAN" or concrete execution rule), subText (1 crisp sentence), receiptHeader ("SYSTEM LOG • {telemetry['date_aedt']}"), receiptRows (3 key/value pairs with real clock times or real counts).
- Slide 4 (System beat 2 / Checkpoint): slideNumber 4, kicker "03 // {'CHECKLIST' if door['format'] == 'checklist' else 'SYSTEM BEAT 02'}", mainText (next job or pre-post check), subText (concise explanation), checkpoints (array of 3 short actionable checks or steps).
- Slide 5 (Proof / Verdict / Summary board): slideNumber 5, kicker "04 // {'SUMMARY BOARD' if door['format'] == 'checklist' else 'DATED TELEMETRY'}", mainText (verdict or summary headline), subText (honest interpretation—if counts are 0, state that testing starts at 0 and gets judged at day 7), receiptHeader ("FM LEDGER • {telemetry['date_aedt']}"), receiptRows (3 real dated rows from Verified Real Telemetry above).
- Slide 6 (Bridge): slideNumber 6, kicker "NEXT MOVE", mainText "ONE PROBLEM.<br>ONE CHECKLIST.<br>ONE DECISION.", subText "Save this deck before your next build. Pick your side below.", ctaLabel "COMPRESSION SYSTEM • IG BIO #5 / THREADS #1".

CAPTION & FIRST COMMENT RULES:
- Natural sentence case (never ALL-CAPS).
- Line 1 (search query): "{pinned_search.capitalize()} — here is the exact 6-step breakdown." (or natural variation keeping the search phrase upfront).
- Paragraph 2: Payoff + real dated proof/next move.
- Paragraph 3: Open-question fork giving TWO clear named options to pick (no comment token!).
- Paragraph 4: Follow reason ("New system breakdown tested daily and judged in public.") + "{closer_line}"
- firstComment: Restate the Compression System bio pointer (IG bio #5 / Threads #1, price-neutral) + restate the two-option fork question.
{feedback_block}
Return ONLY one valid JSON object with keys: "slides" (array of 6 objects), "caption" (string), "firstComment" (string).
""".strip()


def generate_carousel_deck(selected_topic: dict, history: list[dict], telemetry: dict) -> dict:
    """Generates, auto-repairs, and validates a 6-slide deck + search-first caption."""
    door = resolve_door_spec(selected_topic)

    def gemini_builder(model_name: str):
        def execute():
            client = get_client()
            response = client.models.generate_content(model=model_name, contents=current_prompt)
            return response.text
        return execute

    def groq_builder(model_name: str):
        def execute():
            client = get_groq_client()
            messages = [
                {
                    "role": "system",
                    "content": "You are a JSON API. Return ONLY one valid JSON object with no markdown fences.",
                },
                {"role": "user", "content": current_prompt},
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

            fallback_model = "llama-3.3-70b-versatile" if model_name != "llama-3.3-70b-versatile" else "openai/gpt-oss-120b"
            response = client.chat.completions.create(
                model=fallback_model,
                messages=messages,
                response_format={"type": "json_object"},
            )
            return response.choices[0].message.content or ""
        return execute

    last_errors: list[str] = []
    for attempt in range(1, 4):
        current_prompt = build_prompt(selected_topic, door, telemetry, retry_feedback=last_errors or None)
        raw_response = call_with_fallback(
            gemini_api_func_builder=gemini_builder,
            groq_api_func_builder=groq_builder,
            model_chain=DEFAULT_HYBRID_CASCADE,
        )
        data = extract_json_object(raw_response)

        raw_slides = data.get("slides", [])
        sorted_slides = sorted(raw_slides, key=lambda x: int(x.get("slideNumber", 1)))[:6]

        if sorted_slides and door["hook_text"]:
            sorted_slides[0]["mainText"] = door["hook_text"]
            sorted_slides[0]["tensionWord"] = door["tension_word"]
            sorted_slides[0].setdefault("pinnedSearch", f"HOW TO: {door['search_phrase'].upper()}")

        tags = random.choice(HASHTAG_POOL)
        caption_body = (data.get("caption") or "").strip()
        full_caption = f"{caption_body}\n\n{' '.join(tags)}" if caption_body else ""
        first_comment = (data.get("firstComment") or "").strip()

        deck_candidate = {
            "topic_id": selected_topic["id"],
            "lane": selected_topic["lane"],
            "family": door["family"],
            "family_name": door["family_name"],
            "hook_variant": door["hook_text"] or (sorted_slides[0].get("mainText", "") if sorted_slides else ""),
            "visual_variant": selected_topic.get("visual_variant", "harvest"),
            "pillar": selected_topic["pillar"],
            "archetype": selected_topic["archetype"],
            "generated_at": now_aedt().isoformat(),
            "telemetry_snapshot": telemetry,
            "slides": sorted_slides,
            "caption": full_caption,
            "first_comment": first_comment,
        }
        deck_candidate = auto_repair_deck(deck_candidate)

        is_valid, last_errors = validate_deck(deck_candidate, history)
        if is_valid:
            deck_candidate["validation"] = {"passed": True, "attempts": attempt, "errors": []}
            return deck_candidate

        print(f"[VALIDATION] Attempt {attempt}/3 failed: {last_errors}")

    raise ValueError(f"Deck failed validation after 3 attempts: {last_errors}")


def build_slide_html(slide: dict, index: int, total: int, deck: dict, theme_name: str) -> str:
    theme = VISUAL_THEMES.get(theme_name, VISUAL_THEMES["harvest"])
    css = (
        CAROUSEL_CSS_TEMPLATE
        .replace("__BG__", theme["bg"])
        .replace("__INK__", theme["ink"])
        .replace("__MUTED__", theme["muted"])
        .replace("__ACCENT__", theme["accent"])
        .replace("__PANEL_BG__", theme["panel_bg"])
        .replace("__PANEL_BORDER__", theme["panel_border"])
        .replace("__CARD_BG__", theme["card_bg"])
        .replace("__BADGE_BG__", theme["badge_bg"])
        .replace("__BADGE_INK__", theme["badge_ink"])
    )

    is_cover = index == 1
    is_cta = index == total

    kicker = html.escape(str(slide.get("kicker") or deck["pillar"]).upper())
    main_html = sanitize_main_text(str(slide.get("mainText") or ""))
    if is_cover:
        main_html = apply_tension_word(main_html, str(slide.get("tensionWord") or ""))
    sub_html = html.escape(str(slide.get("subText") or ""))

    blocks = []
    if is_cover:
        pinned = html.escape(str(slide.get("pinnedSearch") or "HOW TO: BUILD FACELESS DIGITAL ASSETS"))
        blocks.append(f'<div class="pinned-search">{pinned}</div>')
        blocks.append(f'<div class="hook-main">{main_html}</div>')
        if sub_html:
            blocks.append(f'<div class="sub-copy muted">{sub_html}</div>')
    else:
        blocks.append(f'<div class="kicker-label">{kicker}</div>')
        blocks.append(f'<div class="hook-main body-headline">{main_html}</div>')
        if sub_html:
            blocks.append(f'<div class="sub-copy">{sub_html}</div>')

    receipt_rows = slide.get("receiptRows") or []
    if receipt_rows:
        r_header = html.escape(str(slide.get("receiptHeader") or "SYSTEM RECEIPT"))
        rows_html = "".join(
            f'<div class="receipt-row"><span class="receipt-key">{html.escape(str(r.get("label", "")))}</span>'
            f'<span class="receipt-val">{html.escape(str(r.get("value", "")))}</span></div>'
            for r in receipt_rows[:5]
        )
        blocks.append(f'<div class="receipt-panel"><div class="receipt-header">{r_header}</div>{rows_html}</div>')

    checkpoints = slide.get("checkpoints") or []
    if checkpoints:
        items_html = "".join(
            f'<div class="checkpoint-item">{html.escape(str(item))}</div>'
            for item in checkpoints[:4]
        )
        blocks.append(f'<div class="checkpoint-card">{items_html}</div>')

    if is_cta:
        cta_label = html.escape(str(slide.get("ctaLabel") or "COMPRESSION SYSTEM • IG BIO #5 / THREADS #1"))
        blocks.append(
            f'<div class="bridge-box">'
            f'<div class="bridge-title">{cta_label}</div>'
            f'<div class="bridge-sub">Save this checklist. Pick your option in the comments.</div>'
            f'</div>'
        )

    bottom_right = "SAVE + PICK IN COMMENTS" if is_cta else "SWIPE →"
    bottom_cls = "save-cue" if is_cta else "swipe-cue"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{BRAND_HANDLE} - Slide {index}</title>
  <style>{css}</style>
</head>
<body>
  <div class="slide-frame" id="slide-frame">
    <div class="top-bar">
      <span class="top-brand">{BRAND_HANDLE}</span>
      <span class="top-counter">{index}/{total}</span>
    </div>
    <div class="body-stage" id="body-stage">
      {"".join(blocks)}
    </div>
    <div class="bottom-bar">
      <span class="save-cue">{html.escape(deck['family_name'].upper())}</span>
      <span class="{bottom_cls}">{bottom_right}</span>
    </div>
  </div>
</body>
</html>"""


def autofit_and_check_overflow(page) -> dict:
    """Checks for overflow or sibling overlap and shrinks --fit-scale iteratively."""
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
    scales = [1.0, 0.92, 0.85, 0.78, 0.72, 0.66]
    last_result = {"ok": False, "overflow": True, "overlap": False}
    used_scale = 1.0

    for scale in scales:
        used_scale = scale
        page.evaluate(f"document.documentElement.style.setProperty('--fit-scale', '{scale}');")
        page.wait_for_timeout(40)
        last_result = page.evaluate(js_check)
        if last_result["ok"]:
            break

    return {
        "passed": bool(last_result["ok"]),
        "overflow": bool(last_result["overflow"]),
        "overlap": bool(last_result["overlap"]),
        "fit_scale": used_scale,
    }


def render_carousel(deck: dict) -> dict:
    """Renders 6 slides + QA telemetry into CAROUSEL_DIR."""
    CAROUSEL_DIR.mkdir(parents=True, exist_ok=True)
    for old_png in CAROUSEL_DIR.glob("output-slide-*.png"):
        old_png.unlink()

    slides = deck["slides"]
    total = len(slides)
    theme_name = deck.get("visual_variant", "harvest")
    if theme_name not in VISUAL_THEMES:
        theme_name = "harvest"

    qa_logs: list[dict] = []

    print(f"Rendering {total} slides (family={deck['family']}, theme={theme_name}, topic={deck['topic_id']})...")
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox"])
        page = browser.new_page(viewport={"width": 1080, "height": 1350})

        for index, slide in enumerate(slides, start=1):
            slide_html = build_slide_html(slide, index, total, deck, theme_name)
            TEMPLATE_PATH.write_text(slide_html, encoding="utf-8")

            page.goto(f"file://{TEMPLATE_PATH.resolve()}", wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(150)

            qa = autofit_and_check_overflow(page)
            qa["slide"] = index
            qa_logs.append(qa)
            if not qa["passed"]:
                print(f"[QA WARNING] Slide {index} overflow/overlap remained at scale {qa['fit_scale']}")

            output_path = CAROUSEL_DIR / f"output-slide-{index}.png"
            page.screenshot(path=str(output_path), type="png")
            print(f"Saved {output_path.name} (fit_scale={qa['fit_scale']}, passed={qa['passed']})")

        browser.close()

    deck["render_qa"] = qa_logs
    METADATA_PATH.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Rendered {total} slides and wrote {METADATA_PATH.name}.")
    return deck


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Carousel Generation Engine")
    parser.add_argument("--lane", choices=["faceless", "mindset", "mixed"], default="mixed")
    parser.add_argument("--family", choices=list(HOOK_FAMILIES.keys()), default=None)
    args = parser.parse_args()

    print(f"Initializing Autonomous Carousel Engine (lane={args.lane})...")
    topic, history, telemetry = pick_next_topic(lane=args.lane, force_family=args.family)
    print(f"Selected '{topic['id']}' (family={topic['family']}, variant={topic['visual_variant']})")
    deck_payload = generate_carousel_deck(topic, history, telemetry)
    render_carousel(deck_payload)
    save_history(
        {
            "topic_id": topic["id"],
            "family": deck_payload["family"],
            "variant": deck_payload["hook_variant"],
            "hook": deck_payload["hook_variant"],
            "timestamp": deck_payload["generated_at"],
        },
        history,
    )

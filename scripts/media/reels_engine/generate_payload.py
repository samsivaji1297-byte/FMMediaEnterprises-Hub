#!/usr/bin/env python3
"""
LLM Dynamic Payload Generator for Obsidian Dossier Reels Engine (the_finalmindset).
- Reads live FM repo context (tools/registry.json, ResearchFactory/latest_research.md, dispatches_data.json).
- Prompts free-tier LLMs (Groq / Gemini / OpenRouter via repo secrets) with a strict
  Kallaway Broad-Door Hook + FM Operator Philosophy brief.
- Validates strict schema & structural rules, and gracefully falls back to payload.json's
  payload_pool if LLM APIs are unavailable or rate-limited (never fails CI).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sys
from typing import Any
import urllib.error
import urllib.request

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="[generate_payload] %(levelname)s | %(message)s",
)
log = logging.getLogger("generate_payload")

ALLOWED_PRIMITIVES = {
    "folio_collapse",
    "conduit_couple",
    "sieve_wipe",
    "blueprint_pullback",
}

FM_PILLARS = [
    {
        "topic": "90-Minute Execution Compression",
        "angle": "How high-output operators compress 8 hours of fragmented work into one sealed 90-minute execution block.",
    },
    {
        "topic": "Context-Switch Tax Elimination",
        "angle": "Why constant chat/inbox checking destroys cognitive depth and how batched communication gates recover 3 hours daily.",
    },
    {
        "topic": "Compression Velocity Ratio",
        "angle": "Measuring shipped verifiable assets per hour instead of performative busyness and prep theater.",
    },
    {
        "topic": "Intent-First Micro-Utility",
        "angle": "Replacing generic content essays with fast, single-purpose diagnostic calculators that capture high-intent demand.",
    },
    {
        "topic": "Sovereign Operator Loop",
        "angle": "Running lean automated feedback loops (research -> build -> distribute -> reconcile) without team bloat.",
    },
    {
        "topic": "Zero-CAC Syndicate Distribution",
        "angle": "Turning one core diagnostic asset into compounding multi-channel distribution without paid ad spend.",
    },
]

SYSTEM_PROMPT = """You are the head scriptwriter and visual director for "the_finalmindset" — a sharp, calm, minimalist systems-operator brand.
You write 30–50 second vertical Reels (5 to 7 beats) rendered on an Obsidian Desk + Paper Dossier motion engine.

CRITICAL KALLAWAY BROAD-DOOR HOOK RULES (FRAME 0):
- Do NOT write academic, coy, or textbook hooks (BAD: "Twenty Daily Interrupts / Context-Switch Tax Elimination").
- Write broad-door, visceral hooks that call out a universal pain or contrarian truth and promise a clear outcome:
  - `hook_setup` (2–5 words, uppercase): Visceral pain, mistake, or "HOW TO..." opener (e.g. "STOP GETTING INTERRUPTED", "STOP WORKING 10-HOUR DAYS", "WHY YOUR FOCUS BREAKS", "HOW OPERATORS SHIP 2X FASTER").
  - `hook_payoff` (2–4 words, uppercase): Pure broad desire / transformation (e.g. "FOR UNLIMITED FOCUS", "COMPRESS INTO 90 MINUTES", "DOUBLE DAILY OUTPUT", "BUILD TOOLS THAT SELL").
  - `hook_pill` (2–3 words, uppercase): Crisp system badge (e.g. "DEEP FOCUS PROTOCOL", "90-MIN SPEC", "ASSET SYSTEM").
- Beat 1 `vo_line` MUST open directly on that broad-door hook punch in plain spoken English (no throat-clearing, no dry stats first).

FM OPERATOR PHILOSOPHY:
- Mechanism-first, concrete, zero hustle-bro hype, zero vague clichés ("unlock your potential", "be 1% better").
- Dry, authoritative, concise operator cadence. Short punchy sentences that sound natural when spoken aloud at 0% speed.
- Every beat must advance a real mechanism: raw chaos -> constraint/filter -> coupled execution -> 1-page saveable protocol.

STRICT JSON SCHEMA & CONSTRAINTS:
Return ONLY valid JSON (no markdown fences, no commentary) with this exact structure:
{
  "meta": {
    "reel_id": "kebab-case-slug",
    "title": "Concise Title (max 60 chars)",
    "hook_pill": "2-3 WORD BADGE",
    "hook_setup": "2-5 WORD BROAD PAIN OR HOW-TO",
    "hook_payoff": "2-4 WORD BROAD DESIRE OUTCOME",
    "fps": 30,
    "width": 1080,
    "height": 1920,
    "total_duration_s": 38.0
  },
  "audio_config": {
    "voice": "en-US-AndrewMultilingualNeural",
    "ambient_bed": "obsidian_drone",
    "foley_enabled": true
  },
  "beats": [
    {
      "id": "beat_01",
      "start_s": 0.0,
      "end_s": 4.8,
      "primitive": "folio_collapse",
      "anchor_text": "2 TO 4 WORDS",
      "vo_line": "10 to 16 words spoken cleanly.",
      "nodes": ["LABEL 1", "LABEL 2", "LABEL 3", "LABEL 4"]
    }
  ]
}

BEAT RULES:
- Total beats MUST be 5, 6, or 7 beats.
- Beat 1 MUST use `"primitive": "folio_collapse"` and have 4–5 short node labels (the scattered chaos).
- Middle beats MUST mix `"sieve_wipe"` and `"conduit_couple"` (never 3 identical primitives back-to-back).
  - For EVERY `"sieve_wipe"` beat, `nodes` MUST have exactly 3 items formatted as:
    `["NOISE: <short label>", "NOISE: <short label>", "SIGNAL: <short label>"]`.
  - For EVERY `"conduit_couple"` beat, `nodes` MUST have 3 short causal stages (2–3 words each).
- Final beat MUST use `"primitive": "blueprint_pullback"` and `nodes` MUST be 3 crisp numbered steps: `["01 ...", "02 ...", "03 ..."]`.
- Every `anchor_text` MUST be strictly 2 to 5 words (uppercase).
- Every `nodes` item MUST be <= 26 characters.
- Total spoken `vo_line` word count across all beats should be 65–105 words (naturally lands at 32–48 seconds).
- Use contiguous `start_s`/`end_s` starting at `0.0` (the video builder will re-sync exact durations from spoken audio)."""


def find_repo_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / "scripts").is_dir() and (parent / "index.html").is_file():
            return parent
    return start.parent


def load_fm_context(repo_root: Path, seed_int: int) -> dict[str, str]:
    """Pull real FM tools, signals, and dispatches from the repo without modifying anything."""
    candidates: list[dict[str, str]] = list(FM_PILLARS)

    # 1. Read tools/registry.json if present
    registry_path = repo_root / "tools" / "registry.json"
    if registry_path.is_file():
        try:
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            items = reg if isinstance(reg, list) else reg.get("tools", reg.get("utilities", []))
            if isinstance(items, list):
                for item in items[:40]:
                    if isinstance(item, dict) and item.get("title"):
                        title = str(item["title"]).strip()
                        desc = str(item.get("description") or item.get("category") or "Micro-utility diagnostic").strip()
                        candidates.append({
                            "topic": title,
                            "angle": f"FM Micro-Utility ({item.get('slug', '')}): {desc[:180]}",
                        })
        except Exception as exc:
            log.warning("Could not parse tools/registry.json: %s", exc)

    # 2. Read dispatches_data.json if present
    dispatches_path = repo_root / "dispatches_data.json"
    if dispatches_path.is_file():
        try:
            disp = json.loads(dispatches_path.read_text(encoding="utf-8"))
            entries = disp if isinstance(disp, list) else disp.get("entries", disp.get("dispatches", []))
            if isinstance(entries, list):
                for entry in entries[:15]:
                    if isinstance(entry, dict) and entry.get("title"):
                        summary = str(entry.get("summary") or entry.get("thesis") or entry.get("body") or "")[:200]
                        candidates.append({
                            "topic": str(entry["title"]).strip(),
                            "angle": f"FM Dispatch: {summary.strip()}",
                        })
        except Exception as exc:
            log.warning("Could not parse dispatches_data.json: %s", exc)

    # 3. Read ResearchFactory/latest_research.md excerpt if present
    research_excerpt = ""
    research_path = repo_root / "ResearchFactory" / "latest_research.md"
    if research_path.is_file():
        try:
            lines = [ln.strip() for ln in research_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            research_excerpt = "\n".join(lines[:18])[:900]
        except Exception:
            pass

    chosen = candidates[seed_int % len(candidates)]
    return {
        "topic": chosen["topic"],
        "angle": chosen["angle"],
        "research_excerpt": research_excerpt,
    }


def extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(text[start : end + 1])


def _http_post_json(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float = 35.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_llm_providers(repo_root: Path, system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], str]:
    """
    Try repo's scripts/core/llm_router.py helpers if available, then direct zero-cost
    REST fallbacks (Groq -> Gemini -> OpenRouter :free). Raises RuntimeError if all fail.
    """
    errors: list[str] = []

    # 0. Optional bridge into scripts/core/llm_router.py (for telemetry alignment)
    sys.path.insert(0, str(repo_root))
    sys.path.insert(0, str(repo_root / "scripts"))
    try:
        from scripts.core import llm_router  # type: ignore

        for fn_name in ("_call_groq", "_call_gemini"):
            fn = getattr(llm_router, fn_name, None)
            if callable(fn):
                try:
                    raw = fn(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        json_mode=True,
                        temperature=0.65,
                        max_tokens=1800,
                    )
                    if isinstance(raw, tuple):
                        raw = raw[0]
                    if isinstance(raw, str) and raw.strip():
                        return extract_json_object(raw), f"llm_router.{fn_name}"
                except Exception as exc:
                    errors.append(f"llm_router.{fn_name}: {exc}")
    except Exception as exc:
        errors.append(f"llm_router import: {exc}")

    # 1. Direct Groq REST fallback
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            resp = _http_post_json(
                "https://api.groq.com/openai/v1/chat/completions",
                {
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                },
                {
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.65,
                    "max_tokens": 1800,
                    "response_format": {"type": "json_object"},
                },
            )
            content = resp["choices"][0]["message"]["content"]
            return extract_json_object(content), "groq_rest"
        except Exception as exc:
            errors.append(f"groq_rest: {exc}")

    # 2. Direct Gemini REST fallback
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.5-flash:generateContent?key={gemini_key}"
            )
            resp = _http_post_json(
                url,
                {"Content-Type": "application/json"},
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.65,
                        "maxOutputTokens": 1800,
                        "responseMimeType": "application/json",
                    },
                },
            )
            content = resp["candidates"][0]["content"]["parts"][0]["text"]
            return extract_json_object(content), "gemini_rest"
        except Exception as exc:
            errors.append(f"gemini_rest: {exc}")

    # 3. Direct OpenRouter :free REST fallback
    or_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if or_key:
        try:
            resp = _http_post_json(
                "https://openrouter.ai/api/v1/chat/completions",
                {
                    "Authorization": f"Bearer {or_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/",
                    "X-Title": "the_finalmindset reels_engine",
                },
                {
                    "model": "openrouter/free",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.65,
                    "max_tokens": 1800,
                },
            )
            content = resp["choices"][0]["message"]["content"]
            return extract_json_object(content), "openrouter_free"
        except Exception as exc:
            errors.append(f"openrouter_free: {exc}")

    raise RuntimeError(" | ".join(errors) or "No LLM API keys configured")


def normalize_and_validate_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Sanitize minor LLM formatting quirks and enforce strict Reels Engine invariants."""
    meta = dict(raw.get("meta") or {})
    title = str(meta.get("title") or "Execution Compression System").strip()[:64]
    slug_raw = str(meta.get("reel_id") or title).lower()
    reel_id = re.sub(r"[^a-z0-9]+", "-", slug_raw).strip("-") or "fm-operator-protocol"

    hook_setup = str(meta.get("hook_setup") or "STOP WASTING YOUR MORNINGS").strip().upper()
    hook_payoff = str(meta.get("hook_payoff") or "COMPRESS YOUR OUTPUT").strip().upper()
    hook_pill = str(meta.get("hook_pill") or "OPERATOR PROTOCOL").strip().upper()

    audio_cfg = dict(raw.get("audio_config") or {})
    audio_out = {
        "voice": str(audio_cfg.get("voice") or "en-US-AndrewMultilingualNeural").strip(),
        "ambient_bed": "obsidian_drone",
        "foley_enabled": True,
    }

    beats_in = raw.get("beats")
    if not isinstance(beats_in, list) or not (5 <= len(beats_in) <= 7):
        raise ValueError(f"Expected 5–7 beats, got {len(beats_in) if isinstance(beats_in, list) else 'non-list'}")

    beats_out: list[dict[str, Any]] = []
    cursor = 0.0

    for idx, b in enumerate(beats_in):
        if not isinstance(b, dict):
            raise ValueError(f"Beat {idx} is not an object")

        if idx == 0:
            prim = "folio_collapse"
        elif idx == len(beats_in) - 1:
            prim = "blueprint_pullback"
        else:
            prim = str(b.get("primitive") or ("sieve_wipe" if idx % 2 == 1 else "conduit_couple")).strip()
            if prim not in {"sieve_wipe", "conduit_couple"}:
                prim = "sieve_wipe" if idx % 2 == 1 else "conduit_couple"

        anchor_words = str(b.get("anchor_text") or "LOCK THE SYSTEM").strip().upper().split()
        if len(anchor_words) < 2:
            anchor_words = ["EXECUTE", "PROTOCOL"]
        elif len(anchor_words) > 5:
            anchor_words = anchor_words[:5]
        anchor_text = " ".join(anchor_words)

        vo_line = str(b.get("vo_line") or "").strip()
        if len(vo_line.split()) < 4:
            raise ValueError(f"Beat {idx + 1} vo_line too short: '{vo_line}'")

        raw_nodes = [str(n).strip().upper()[:28] for n in (b.get("nodes") or []) if str(n).strip()]
        if prim == "folio_collapse":
            while len(raw_nodes) < 4:
                raw_nodes.append(f"OPEN LOOP 0{len(raw_nodes) + 1}")
            nodes = raw_nodes[:5]
        elif prim == "sieve_wipe":
            cleaned = [re.sub(r"^(NOISE|SIGNAL)\s*:\s*", "", n).strip() for n in raw_nodes]
            while len(cleaned) < 3:
                cleaned.append("PRIMARY LEVER" if len(cleaned) == 2 else "LOW-LEVERAGE NOISE")
            nodes = [
                f"NOISE: {cleaned[0][:20]}",
                f"NOISE: {cleaned[1][:20]}",
                f"SIGNAL: {cleaned[-1][:19]}",
            ]
        elif prim == "blueprint_pullback":
            cleaned = [re.sub(r"^0[1-9]\s+", "", n).strip() for n in raw_nodes]
            while len(cleaned) < 3:
                cleaned.append("EXECUTE PROTOCOL")
            nodes = [f"0{i + 1} {cleaned[i][:23]}" for i in range(3)]
        else:  # conduit_couple
            while len(raw_nodes) < 3:
                raw_nodes.append("LOCKED OUTPUT")
            nodes = raw_nodes[:3]

        est_dur = round(max(4.5, len(vo_line.split()) / 2.2 + 0.9), 1)
        start_s = round(cursor, 1)
        cursor = round(cursor + est_dur, 1)

        beats_out.append({
            "id": f"beat_{idx + 1:02d}",
            "start_s": start_s,
            "end_s": cursor,
            "primitive": prim,
            "anchor_text": anchor_text,
            "vo_line": vo_line,
            "nodes": nodes,
        })

    return {
        "meta": {
            "reel_id": reel_id,
            "title": title,
            "hook_pill": hook_pill,
            "hook_setup": hook_setup,
            "hook_payoff": hook_payoff,
            "fps": 30,
            "width": 1080,
            "height": 1920,
            "total_duration_s": round(cursor, 1),
        },
        "audio_config": audio_out,
        "beats": beats_out,
    }


def fallback_from_static_pool(fallback_path: Path, seed_int: int) -> dict[str, Any]:
    raw = json.loads(fallback_path.read_text(encoding="utf-8"))
    primary = {
        "meta": raw["meta"],
        "audio_config": raw["audio_config"],
        "beats": raw["beats"],
    }
    pool = [primary]
    if isinstance(raw.get("payload_pool"), list):
        pool.extend([p for p in raw["payload_pool"] if isinstance(p, dict) and "beats" in p])
    return pool[seed_int % len(pool)]


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    repo_root = find_repo_root(base_dir)

    parser = argparse.ArgumentParser(description="Generate Kallaway+FM Reels payload via free LLMs.")
    parser.add_argument("--fallback", type=Path, default=base_dir / "payload.json")
    parser.add_argument("--out", type=Path, default=base_dir / "out" / "generated_payload.json")
    parser.add_argument("--seed", type=str, default=None)
    parser.add_argument("--topic", type=str, default="")
    args = parser.parse_args()

    seed_str = args.seed or os.environ.get("GITHUB_RUN_NUMBER") or "1"
    seed_int = int(seed_str) if seed_str.isdigit() else int(hashlib.sha256(seed_str.encode()).hexdigest()[:8], 16)

    ctx = load_fm_context(repo_root, seed_int)
    topic = args.topic.strip() or ctx["topic"]
    beat_target = 5 + (seed_int % 3)  # Varies 5, 6, or 7 beats across runs

    user_prompt = (
        f"TOPIC TO SCRIPT: {topic}\n"
        f"FM CONTEXT / ANGLE: {ctx['angle']}\n"
        f"TARGET BEAT COUNT: {beat_target} beats (35–48 seconds total).\n"
    )
    if ctx["research_excerpt"]:
        user_prompt += f"\nRECENT MARKET SIGNALS IN REPO:\n{ctx['research_excerpt']}\n"
    user_prompt += "\nReturn ONLY the strict JSON payload."

    args.out.parent.mkdir(parents=True, exist_ok=True)

    try:
        raw_obj, provider = call_llm_providers(repo_root, SYSTEM_PROMPT, user_prompt)
        validated = normalize_and_validate_payload(raw_obj)
        log.info(
            "Generated dynamic LLM payload | provider=%s reel_id=%s beats=%d hook='%s / %s'",
            provider,
            validated["meta"]["reel_id"],
            len(validated["beats"]),
            validated["meta"]["hook_setup"],
            validated["meta"]["hook_payoff"],
        )
        args.out.write_text(json.dumps(validated, indent=2) + "\n", encoding="utf-8")
        return 0
    except Exception as exc:
        log.warning("LLM generation failed (%s); falling back cleanly to static payload pool.", exc)
        fb = fallback_from_static_pool(args.fallback, seed_int)
        args.out.write_text(json.dumps(fb, indent=2) + "\n", encoding="utf-8")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

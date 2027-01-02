#!/usr/bin/env python3
"""
LLM Dynamic Payload Generator for Obsidian Dossier Reels Engine (the_finalmindset) - v7
Outputs a cohesive 5-beat Kallaway narrative arc (28–42s spoken runtime):
  Beat 1: folio_collapse     (Broad-door conclusive/extreme Kallaway Hook + Setup)
  Beat 2: shatter_drain      (Why the status quo breaks + distinct cost_label)
  Beat 3: sieve_wipe         (What noise to cut vs single lever to keep)
  Beat 4: compression_ratio  (Before vs after compression / leverage proof)
  Beat 5: blueprint_pullback (Saveable 3-step protocol)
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

FM_PILLARS = [
    {
        "topic": "90-Minute Execution Compression",
        "angle": "How operators compress 8 hours of fragmented work into one sealed 90-minute execution block.",
    },
    {
        "topic": "Context-Switch Tax Elimination",
        "angle": "Why constant chat/inbox checking shatters working memory and how batched gates recover 3 hours daily.",
    },
    {
        "topic": "Compression Velocity Ratio",
        "angle": "Why loose deadlines trigger perfectionism and how a 90-minute scope cap doubles output speed.",
    },
    {
        "topic": "Intent-First Micro-Utility",
        "angle": "Replacing generic blog/social posts with single-purpose calculators that convert high-intent buyers.",
    },
    {
        "topic": "Sovereign Operator Loop",
        "angle": "Running lean automated feedback loops without bloated meetings or extra headcount.",
    },
]

SYSTEM_PROMPT = """You are the lead scriptwriter for "the_finalmindset" — a sharp, calm, systems-operator brand.
Write a cohesive, high-retention 5-beat vertical Reel (28–40 seconds) using Kallaway's editorial broad-door hook formula.

CRITICAL KALLAWAY HOOK CONTRACT (FRAME 0):
- NEVER write stiff all-caps marketing banners or textbook titles (BAD: "EVERY PING STEALS 20 MINUTES / RECLAIM 3 HOURS DAILY", BAD: "STOP WRITING GENERIC POSTS").
- Write in natural editorial sentence/title case pairing a crisp 3–5 word curiosity setup (`hook_setup`) with a punchy, conclusive, extreme 3–5 word payoff (`hook_payoff` — rendered in italic serif with a red underline):
  - GOOD: `hook_setup`: "How to reclaim", `hook_payoff`: "3 hours of deep focus"
  - GOOD: `hook_setup`: "How to make", `hook_payoff`: "90 minutes beat 10 hours"
  - GOOD: `hook_setup`: "Why 1 simple tool", `hook_payoff`: "beats 100 generic posts"
  - GOOD: `hook_setup`: "How to ship your work", `hook_payoff`: "twice as fast today"
  - `hook_pill` (2–3 words, uppercase): System badge (e.g., "FOCUS PROTOCOL", "ASSET PROTOCOL").
- Beat 1 `vo_line` MUST open straight on that broad-door hook in crisp spoken English.

COHESIVE 5-BEAT NARRATIVE ARC (ONE SINGLE THREAD):
1. `beat_01` (`primitive: "folio_collapse"`): Broad-door hook + target mechanism. `nodes`: 4 short labels (<=18 chars, first 3 frictions + 4th target).
2. `beat_02` (`primitive: "shatter_drain"`): The Fracture — why the default fails. `nodes`: 4 progression steps. ALSO include `"cost_label"` (2–3 uppercase words, DIFFERENT from `nodes[3]`).
3. `beat_03` (`primitive: "sieve_wipe"`): The Cut — strip noise, isolate one lever. `nodes`: 3 items: `["NOISE: <short>", "NOISE: <short>", "SIGNAL: <short>"]`.
4. `beat_04` (`primitive: "compression_ratio"`): The Proof — before-vs-after leverage. `nodes`: 3 short labels: `["<BEFORE>", "<COMPRESSED MECHANISM>", "<OUTCOME>"]`.
5. `beat_05` (`primitive: "blueprint_pullback"`): The Saveable Protocol. `nodes`: 3 crisp action steps WITHOUT number prefixes (e.g., `["MUTE LIVE PINGS", "BATCH AT NOON", "SHIP BEFORE CHAT"]`).

RULES:
- Return ONLY valid JSON (no markdown fences).
- Every `anchor_text` MUST be 2–4 crisp uppercase words matching the spoken `vo_line`.
- Each `vo_line` should be 10–15 natural spoken words (dry, clear, zero hype filler).
- Keep all `nodes` labels concise (<= 20 chars) for bold mobile readability."""


def find_repo_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / "scripts").is_dir() and (parent / "index.html").is_file():
            return parent
    return start.parent


def load_fm_context(repo_root: Path, seed_int: int) -> dict[str, str]:
    candidates: list[dict[str, str]] = list(FM_PILLARS)

    registry_path = repo_root / "tools" / "registry.json"
    if registry_path.is_file():
        try:
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            items = reg if isinstance(reg, list) else reg.get("tools", reg.get("utilities", []))
            if isinstance(items, list):
                for item in items[:30]:
                    if isinstance(item, dict) and item.get("title"):
                        title = str(item["title"]).strip()
                        desc = str(item.get("description") or item.get("category") or "Diagnostic tool").strip()
                        candidates.append({
                            "topic": title,
                            "angle": f"FM Diagnostic Tool ({item.get('slug', '')}): {desc[:180]}",
                        })
        except Exception as exc:
            log.warning("Could not parse tools/registry.json: %s", exc)

    research_excerpt = ""
    research_path = repo_root / "ResearchFactory" / "latest_research.md"
    if research_path.is_file():
        try:
            lines = [ln.strip() for ln in research_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            research_excerpt = "\n".join(lines[:12])[:700]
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
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_llm_providers(repo_root: Path, system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], str]:
    errors: list[str] = []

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
                        max_tokens=1600,
                    )
                    if isinstance(raw, tuple):
                        raw = raw[0]
                    if isinstance(raw, str) and raw.strip():
                        return extract_json_object(raw), f"llm_router.{fn_name}"
                except Exception as exc:
                    errors.append(f"llm_router.{fn_name}: {exc}")
    except Exception as exc:
        errors.append(f"llm_router import: {exc}")

    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            resp = _http_post_json(
                "https://api.groq.com/openai/v1/chat/completions",
                {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                {
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                    "temperature": 0.65,
                    "max_tokens": 1600,
                    "response_format": {"type": "json_object"},
                },
            )
            return extract_json_object(resp["choices"][0]["message"]["content"]), "groq_rest"
        except Exception as exc:
            errors.append(f"groq_rest: {exc}")

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
            resp = _http_post_json(
                url,
                {"Content-Type": "application/json"},
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": 0.65, "maxOutputTokens": 1600, "responseMimeType": "application/json"},
                },
            )
            return extract_json_object(resp["candidates"][0]["content"]["parts"][0]["text"]), "gemini_rest"
        except Exception as exc:
            errors.append(f"gemini_rest: {exc}")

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
                    "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                    "temperature": 0.65,
                    "max_tokens": 1600,
                },
            )
            return extract_json_object(resp["choices"][0]["message"]["content"]), "openrouter_free"
        except Exception as exc:
            errors.append(f"openrouter_free: {exc}")

    raise RuntimeError(" | ".join(errors) or "No LLM API keys configured")


def normalize_and_validate_payload(raw: dict[str, Any], provider: str) -> dict[str, Any]:
    meta = dict(raw.get("meta") or {})
    title = str(meta.get("title") or "Deep Focus Protocol").strip()[:64]
    slug_raw = str(meta.get("reel_id") or title).lower()
    reel_id = re.sub(r"[^a-z0-9]+", "-", slug_raw).strip("-") or "fm-operator-protocol"

    hook_setup = str(meta.get("hook_setup") or "10-HOUR WORKDAYS ARE A LIE").strip().upper()
    hook_payoff = str(meta.get("hook_payoff") or "WIN IN 90 MINUTES").strip().upper()
    hook_pill = str(meta.get("hook_pill") or "OPERATOR SYSTEM").strip().upper()

    audio_cfg = dict(raw.get("audio_config") or {})
    audio_out = {
        "voice": str(audio_cfg.get("voice") or "en-US-AndrewMultilingualNeural").strip(),
        "ambient_bed": "obsidian_drone",
        "foley_enabled": True,
    }

    beats_in = raw.get("beats")
    if not isinstance(beats_in, list) or len(beats_in) < 5:
        raise ValueError(f"Expected 5 cohesive beats, got {len(beats_in) if isinstance(beats_in, list) else 'non-list'}")

    target_prims = ["folio_collapse", "shatter_drain", "sieve_wipe", "compression_ratio", "blueprint_pullback"]
    selected_beats = beats_in[:5]

    beats_out: list[dict[str, Any]] = []
    cursor = 0.0

    for idx, b in enumerate(selected_beats):
        if not isinstance(b, dict):
            raise ValueError(f"Beat {idx} is not an object")

        prim = target_prims[idx]
        anchor_words = str(b.get("anchor_text") or "LOCK THE SYSTEM").strip().upper().split()
        if len(anchor_words) < 2:
            anchor_words = ["EXECUTE", "PROTOCOL"]
        elif len(anchor_words) > 5:
            anchor_words = anchor_words[:5]
        anchor_text = " ".join(anchor_words)

        vo_line = str(b.get("vo_line") or "").strip()
        if len(vo_line.split()) < 5:
            raise ValueError(f"Beat {idx + 1} vo_line too short: '{vo_line}'")

        raw_nodes = [str(n).strip().upper()[:22] for n in (b.get("nodes") or []) if str(n).strip()]
        if prim == "folio_collapse":
            while len(raw_nodes) < 4:
                raw_nodes.append("OPEN LOOP")
            nodes = raw_nodes[:4]
        elif prim == "shatter_drain":
            while len(raw_nodes) < 4:
                raw_nodes.append("LOST FOCUS")
            nodes = raw_nodes[:4]
        elif prim == "sieve_wipe":
            cleaned = [re.sub(r"^(NOISE|SIGNAL)\s*:\s*", "", n).strip() for n in raw_nodes]
            while len(cleaned) < 3:
                cleaned.append("CORE LEVER" if len(cleaned) == 2 else "LOW LEVERAGE")
            nodes = [
                f"NOISE: {cleaned[0][:16]}",
                f"NOISE: {cleaned[1][:16]}",
                f"SIGNAL: {cleaned[-1][:15]}",
            ]
        elif prim == "compression_ratio":
            while len(raw_nodes) < 3:
                raw_nodes.append("3X OUTPUT")
            nodes = raw_nodes[:3]
        else:
            cleaned = [re.sub(r"^0[1-9]\s+", "", n).strip() for n in raw_nodes]
            while len(cleaned) < 3:
                cleaned.append("EXECUTE PROTOCOL")
            nodes = [f"0{i + 1} {cleaned[i][:19]}" for i in range(3)]

        est_dur = round(max(4.0, len(vo_line.split()) / 2.4 + 0.5), 1)
        start_s = round(cursor, 1)
        cursor = round(cursor + est_dur, 1)

        beat_obj: dict[str, Any] = {
            "id": f"beat_{idx + 1:02d}",
            "start_s": start_s,
            "end_s": cursor,
            "primitive": prim,
            "anchor_text": anchor_text,
            "vo_line": vo_line,
            "nodes": nodes,
        }

        if prim == "shatter_drain":
            cost_lbl = str(b.get("cost_label") or "").strip().upper()[:26]
            if not cost_lbl or cost_lbl == nodes[3]:
                cost_lbl = "COMPOUNDING OUTPUT LOSS"
            beat_obj["cost_label"] = cost_lbl

        beats_out.append(beat_obj)

    return {
        "meta": {
            "reel_id": reel_id,
            "title": title,
            "hook_pill": hook_pill,
            "hook_setup": hook_setup,
            "hook_payoff": hook_payoff,
            "payload_source": f"llm:{provider}",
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
        "meta": dict(raw["meta"]),
        "audio_config": raw["audio_config"],
        "beats": raw["beats"],
    }
    pool = [primary]
    if isinstance(raw.get("payload_pool"), list):
        pool.extend([
            {"meta": dict(p["meta"]), "audio_config": p["audio_config"], "beats": p["beats"]}
            for p in raw["payload_pool"]
            if isinstance(p, dict) and "beats" in p
        ])
    chosen = pool[seed_int % len(pool)]
    chosen["meta"]["payload_source"] = "static_fallback"
    return chosen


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

    user_prompt = (
        f"TOPIC TO SCRIPT: {topic}\n"
        f"FM CONTEXT / ANGLE: {ctx['angle']}\n"
        "TARGET STRUCTURE: Strictly 5 cohesive beats (folio_collapse -> shatter_drain -> sieve_wipe -> compression_ratio -> blueprint_pullback).\n"
    )
    if ctx["research_excerpt"]:
        user_prompt += f"\nRECENT MARKET SIGNALS IN REPO:\n{ctx['research_excerpt']}\n"
    user_prompt += "\nReturn ONLY the strict JSON payload."

    args.out.parent.mkdir(parents=True, exist_ok=True)

    try:
        raw_obj, provider = call_llm_providers(repo_root, SYSTEM_PROMPT, user_prompt)
        validated = normalize_and_validate_payload(raw_obj, provider)
        log.info(
            "Generated dynamic LLM payload | provider=%s reel_id=%s hook='%s / %s'",
            provider,
            validated["meta"]["reel_id"],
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

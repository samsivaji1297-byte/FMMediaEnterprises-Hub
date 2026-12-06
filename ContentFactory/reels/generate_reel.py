import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

import asyncio
import concurrent.futures
from datetime import datetime, timezone
import inspect
import json
import math
import os
import random
import re
import shutil
import subprocess
from playwright.sync_api import sync_playwright
from config import get_client, get_groq_client, call_with_fallback, DEFAULT_HYBRID_CASCADE

try:
    import edge_tts
except ImportError:
    edge_tts = None


DEFAULT_TTS_VOICE = os.getenv("REEL_TTS_VOICE", "en-AU-WilliamMultilingualNeural")
FALLBACK_TTS_VOICES = [
    DEFAULT_TTS_VOICE,
    "en-AU-NatashaNeural",
    "en-AU-WilliamNeural",
]
SEGMENT_GAP_SEC = 0.14
OUTRO_PAD_SEC = 0.20
FPS = 30
VISUAL_METAPHOR_SET = "split_timeline_flow_tracker_v4"

# Per-beat prosody keeps the Australian neural delivery dynamic instead of flat
BEAT_PROSODY = {
    "hook": {"rate": "+10%", "pitch": "+2Hz"},
    "lockin": {"rate": "+6%", "pitch": "-1Hz"},
    "point1": {"rate": "+8%", "pitch": "+0Hz"},
    "point2": {"rate": "+9%", "pitch": "+1Hz"},
    "point3": {"rate": "+8%", "pitch": "+0Hz"},
    "takeaway": {"rate": "+5%", "pitch": "-1Hz"},
    "footer": {"rate": "+9%", "pitch": "+1Hz"},
}


def ensure_dependencies():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        try:
            subprocess.run(["sudo", "apt-get", "update"], check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["sudo", "apt-get", "install", "-y", "ffmpeg"], check=True, stdout=subprocess.DEVNULL)
        except Exception:
            pass


def generate_modular_reel_content() -> dict:
    angles = [
        {
            "angle_id": "comp_overresearch_sprint",
            "hook_style": "bottleneck_callout",
            "product": "The Compression System",
            "theme": "compression",
            "focus": "Turning weeks of over-researching into one focused 90-minute product sprint.",
            "hook": "Stop spending three weeks researching one digital product.",
            "lockin": "Over-researching feels productive, yet it keeps your offer stuck in drafts.",
            "point1": "Pick one concrete problem and lock a 90-minute build sprint.",
            "point2": "Map the fix into three clear steps instead of endless tweaking.",
            "point3": "Package it simply and publish a live checkout link tonight.",
            "takeaway": "Speed beats perfection. A shipped 90-minute offer beats a flawless draft nobody buys.",
            "footer": "Grab The Compression System at the link in my bio.",
            "beforeLabel": "3 weeks stuck in drafts",
            "afterLabel": "90-min sprint to live offer",
        },
        {
            "angle_id": "comp_tweak_trap",
            "hook_style": "cost_of_inaction",
            "product": "The Compression System",
            "theme": "compression",
            "focus": "Eliminating endless tweaking so a simple offer actually ships.",
            "hook": "Endless tweaking is quietly killing your digital product.",
            "lockin": "Every week you polish colours and tech, someone else ships first.",
            "point1": "Cut the bloat and build only what solves the core bottleneck.",
            "point2": "Follow one simple offer structure from rough idea to asset.",
            "point3": "Put a real offer in front of buyers before overthinking hits.",
            "takeaway": "Save this: clarity comes from shipping version one, not staring at a blank doc.",
            "footer": "Get The Compression System via the link in my bio.",
            "beforeLabel": "Tweaking tech & colours",
            "afterLabel": "Clean offer shipped fast",
        },
        {
            "angle_id": "comp_course_myth",
            "hook_style": "contrarian_truth",
            "product": "The Compression System",
            "theme": "compression",
            "focus": "Replacing bloated courses with a sharp 90-minute solution.",
            "hook": "You don't need a massive course to make your first online sales.",
            "lockin": "Buyers pay for fast relief from one problem, not twenty hours of fluff.",
            "point1": "Compress your best skill into one focused 90-minute build.",
            "point2": "Turn the solution into a clear, step-by-step digital guide.",
            "point3": "Launch it today and refine it with real buyer feedback.",
            "takeaway": "Small, concrete offers sell faster than bloated courses you never finish.",
            "footer": "Link in bio for The Compression System.",
            "beforeLabel": "Bloated 20-hour course",
            "afterLabel": "Focused 90-min product",
        },
        {
            "angle_id": "proto_motivation_trap",
            "hook_style": "bottleneck_callout",
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Replacing unreliable motivation with one protected daily 90-minute block.",
            "hook": "Waiting for motivation is why your goals keep stalling out.",
            "lockin": "Motivation disappears by Tuesday, so you need one non-negotiable daily block.",
            "point1": "Protect a single 90-minute focus block before distractions hit.",
            "point2": "Close every tab and execute just one needle-moving priority.",
            "point3": "Log every completed day inside a 30-day identity tracker.",
            "takeaway": "Save this: discipline isn't a mood. It's 90 protected minutes stacked for 30 days.",
            "footer": "Start The 90-Minute Protocol at the link in my bio.",
            "beforeLabel": "Waiting to feel ready",
            "afterLabel": "90m block logged daily",
        },
        {
            "angle_id": "proto_streak_break",
            "hook_style": "diagnostic_pain",
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Tracking 30-day visual proof so routines don't collapse by day four.",
            "hook": "Most routines fail on day four because nothing tracks the proof.",
            "lockin": "When effort stays invisible, your brain defaults straight back to busywork.",
            "point1": "Set one clear daily target for your 90-minute execution block.",
            "point2": "Skip scattered half-hours and finish deep work in one sitting.",
            "point3": "Check off all 30 days to rebuild how you see yourself.",
            "takeaway": "Send this to someone restarting Monday: 30 days of proof rewires your identity.",
            "footer": "Get the 30-Day Identity Tracker in my bio.",
            "beforeLabel": "Busy all day, zero proof",
            "afterLabel": "30-day visible streak",
        },
        {
            "angle_id": "proto_busywork_math",
            "hook_style": "contrarian_truth",
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Why one daily 90-minute execution block outperforms 10 hours of busywork.",
            "hook": "Ninety focused minutes beats ten hours of scattered busywork.",
            "lockin": "Checking messages all day feels busy, yet moves nothing important forward.",
            "point1": "Block 90 uninterrupted minutes on your calendar every single morning.",
            "point2": "Stay locked on one priority until the 90-minute timer ends.",
            "point3": "Track each completed block across 30 days for compounding output.",
            "takeaway": "Bookmark this rule: win the first 90 minutes, and you win the day.",
            "footer": "Grab The 90-Minute Protocol via my bio link.",
            "beforeLabel": "10 hrs scattered busywork",
            "afterLabel": "90 mins deep execution",
        },
    ]

    selected = random.choice(angles)

    prompt = f"""
    You are an elite short-form video scriptwriter using natural spoken Australian/everyday conversational English.
    Write a tight, high-retention Instagram Reel script anchored around this exact product and angle:
    - Product: {selected['product']}
    - Angle: {selected['focus']}

    Strict writing rules:
    1. Write in NATURAL SENTENCE CASE with natural contractions (don't, you'll, it's, isn't) and punctuation so text-to-speech sounds conversational, NOT robotic or all-caps.
    2. Zero jargon, zero hype, zero emojis, zero hashtags, zero markdown.
    3. Keep lines punchy and short:
       - hookText: Tension-first concrete opener calling out a specific bottleneck (7-11 words).
       - lockInText: 1 punchy lock-in sentence raising stakes right after the hook (9-13 words).
       - point1, point2, point3: 3 crisp action steps (7-11 words each).
       - takeawayText: High-signal, quotable "save or send this" contrast insight (10-14 words).
       - footerLabel: Frictionless bio/link CTA for {selected['product']} (6-10 words).
       - beforeLabel: 3-5 word "Before" bottleneck label.
       - afterLabel: 3-5 word "After" outcome label.

    Return ONLY valid JSON matching this exact schema:
    {{
      "hookText": "{selected['hook']}",
      "lockInText": "{selected['lockin']}",
      "point1": "{selected['point1']}",
      "point2": "{selected['point2']}",
      "point3": "{selected['point3']}",
      "takeawayText": "{selected['takeaway']}",
      "footerLabel": "{selected['footer']}",
      "beforeLabel": "{selected['beforeLabel']}",
      "afterLabel": "{selected['afterLabel']}"
    }}
    """

    def gemini_builder(model_name: str):
        def execute():
            client = get_client()
            response = client.models.generate_content(model=model_name, contents=prompt)
            return response.text
        return execute

    def groq_builder(model_name: str):
        def execute():
            client = get_groq_client()
            response = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"}
            )
            return response.choices[0].message.content
        return execute

    raw_response = call_with_fallback(
        gemini_api_func_builder=gemini_builder,
        groq_api_func_builder=groq_builder,
        model_chain=DEFAULT_HYBRID_CASCADE
    )

    cleaned_text = raw_response.strip()
    if cleaned_text.startswith("```json"):
        cleaned_text = cleaned_text[7:]
    elif cleaned_text.startswith("```"):
        cleaned_text = cleaned_text[3:]
    if cleaned_text.endswith("```"):
        cleaned_text = cleaned_text[:-3]

    parsed = json.loads(cleaned_text.strip())
    return {
        "angle_id": selected["angle_id"],
        "hook_style": selected["hook_style"],
        "product": selected["product"],
        "theme": selected["theme"],
        "hookText": str(parsed.get("hookText") or selected["hook"]).strip(),
        "lockInText": str(parsed.get("lockInText") or selected["lockin"]).strip(),
        "point1": str(parsed.get("point1") or selected["point1"]).strip(),
        "point2": str(parsed.get("point2") or selected["point2"]).strip(),
        "point3": str(parsed.get("point3") or selected["point3"]).strip(),
        "takeawayText": str(parsed.get("takeawayText") or selected["takeaway"]).strip(),
        "footerLabel": str(parsed.get("footerLabel") or selected["footer"]).strip(),
        "beforeLabel": str(parsed.get("beforeLabel") or selected["beforeLabel"]).strip(),
        "afterLabel": str(parsed.get("afterLabel") or selected["afterLabel"]).strip(),
    }


def _normalize_content_payload(content: dict) -> dict:
    """Support both enriched 7-beat scripts and minimal 5-key legacy content dicts."""
    combined = " ".join(str(v) for v in content.values()).lower()
    is_protocol = ("tracker" in combined or "protocol" in combined or "30-day" in combined or "30 day" in combined)
    default_product = (
        "The 90-Minute Protocol: 30-Day Identity Tracker"
        if is_protocol
        else "The Compression System"
    )
    default_theme = "protocol" if is_protocol else "compression"

    return {
        "angle_id": str(content.get("angle_id") or f"custom_{default_theme}").strip(),
        "hook_style": str(content.get("hook_style") or "custom").strip(),
        "product": str(content.get("product") or default_product).strip(),
        "theme": str(content.get("theme") or default_theme).strip(),
        "hookText": str(content.get("hookText") or "Stop wasting weeks on what takes 90 minutes.").strip(),
        "lockInText": str(content.get("lockInText") or (
            "Motivation fades fast, so one protected 90-minute block makes consistency automatic."
            if is_protocol
            else "Overthinking keeps your offer in drafts while simple builds ship fast."
        )).strip(),
        "point1": str(content.get("point1") or "Lock in one focused 90-minute execution block.").strip(),
        "point2": str(content.get("point2") or "Follow one repeatable structure without tinkering.").strip(),
        "point3": str(content.get("point3") or "Ship concrete proof you can measure today.").strip(),
        "takeawayText": str(content.get("takeawayText") or (
            "Save this: 90 focused minutes stacked for 30 days beats scattered busywork."
            if is_protocol
            else "Save this: a shipped 90-minute offer beats a polished draft nobody sees."
        )).strip(),
        "footerLabel": str(content.get("footerLabel") or f"Get {default_product} at the link in my bio.").strip(),
        "beforeLabel": str(content.get("beforeLabel") or (
            "Scattered busywork" if is_protocol else "Weeks of overthinking"
        )).strip(),
        "afterLabel": str(content.get("afterLabel") or (
            "30-day daily proof" if is_protocol else "90-min live offer"
        )).strip(),
    }


def _prepare_tts_text(text: str) -> str:
    """Keep natural conversational casing/punctuation so neural TTS inflects naturally."""
    cleaned = re.sub(r"[#*_`~|]+", " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "Next step."
    # If caller passed ALL-CAPS legacy text, lowercase non-acronyms to restore natural cadence
    letters = [c for c in cleaned if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.85:
        cleaned = cleaned.lower().capitalize()
    if cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def _probe_audio_duration(audio_path: Path) -> float:
    if not shutil.which("ffprobe") or not audio_path.exists():
        return 0.0
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        dur = float(result.stdout.strip())
        return dur if math.isfinite(dur) and dur > 0 else 0.0
    except ValueError:
        return 0.0


def _trim_wav_silence(input_wav: Path, work_dir: Path, tag: str) -> tuple[Path, float]:
    """Strip leading and trailing dead silence while preserving internal speech pacing."""
    raw_dur = _probe_audio_duration(input_wav)
    if raw_dur <= 0.4:
        return input_wav, 0.0

    lead_wav = work_dir / f"{tag}_lead.wav"
    final_wav = work_dir / f"{tag}_trimmed.wav"

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(input_wav),
                "-af", "silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB",
                "-ar", "44100", "-ac", "1",
                str(lead_wav),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        lead_dur = _probe_audio_duration(lead_wav)
        if lead_dur <= 0.25:
            return input_wav, 0.0
        lead_trimmed = max(0.0, raw_dur - lead_dur)

        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(lead_wav),
                "-af", "areverse,silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB,areverse",
                "-ar", "44100", "-ac", "1",
                str(final_wav),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        final_dur = _probe_audio_duration(final_wav)
        if final_dur <= 0.25:
            return lead_wav, lead_trimmed

        return final_wav, lead_trimmed
    except Exception:
        return input_wav, 0.0


def _normalize_word_token(token: str) -> str:
    return re.sub(r"[^\w']+", "", token.lower())


def _subtokens(token: str) -> list[str]:
    parts = re.findall(r"[a-z0-9']+", token.lower())
    if parts:
        return parts
    norm = _normalize_word_token(token)
    return [norm] if norm else []


def _tokens_match(sub_tok: str, ev_word: str) -> bool:
    ev_norm = _normalize_word_token(ev_word)
    if not sub_tok or not ev_norm:
        return False
    return (
        ev_norm == sub_tok
        or sub_tok.startswith(ev_norm)
        or ev_norm.startswith(sub_tok)
    )


def _align_word_timings(
    display_text: str,
    duration_sec: float,
    raw_word_events: list[dict],
    lead_trimmed_sec: float = 0.0,
) -> list[dict]:
    tokens = [t for t in str(display_text).split() if t.strip()]
    if not tokens:
        return []

    duration_sec = max(duration_sec, 0.30)

    # Shift WordBoundary offsets by trimmed lead time and merge split contraction suffixes
    shifted_events: list[dict] = []
    for ev in raw_word_events:
        w_txt = str(ev.get("word", "")).strip()
        if not w_txt:
            continue
        s = max(0.0, float(ev["start"]) - lead_trimmed_sec)
        e = max(s + 0.04, float(ev["end"]) - lead_trimmed_sec)
        if s >= duration_sec:
            continue
        s = min(s, duration_sec - 0.04)
        e = min(e, duration_sec)
        if shifted_events and w_txt.startswith("'") and len(w_txt) <= 3:
            shifted_events[-1]["word"] += w_txt
            shifted_events[-1]["end"] = max(shifted_events[-1]["end"], e)
        else:
            shifted_events.append({"word": w_txt, "start": s, "end": e})

    matched_slots: list[dict | None] = [None] * len(tokens)
    if shifted_events:
        ev_idx = 0
        for tok_idx, tok in enumerate(tokens):
            parts = _subtokens(tok)
            if not parts:
                continue

            max_search = min(len(shifted_events), ev_idx + 5)
            found_idx = None
            for search_idx in range(ev_idx, max_search):
                if _tokens_match(parts[0], shifted_events[search_idx]["word"]):
                    found_idx = search_idx
                    break

            if found_idx is None:
                continue

            slot_start = shifted_events[found_idx]["start"]
            slot_end = shifted_events[found_idx]["end"]
            ev_cursor = found_idx + 1

            for sub in parts[1:]:
                sub_limit = min(len(shifted_events), ev_cursor + 2)
                for s_idx in range(ev_cursor, sub_limit):
                    if _tokens_match(sub, shifted_events[s_idx]["word"]):
                        slot_end = max(slot_end, shifted_events[s_idx]["end"])
                        ev_cursor = s_idx + 1
                        break

            matched_slots[tok_idx] = {
                "word": tok,
                "start": max(0.0, min(duration_sec - 0.04, slot_start)),
                "end": max(slot_start + 0.05, min(duration_sec, slot_end)),
            }
            ev_idx = ev_cursor

    matched_count = sum(1 for item in matched_slots if item is not None)
    if matched_count >= max(1, math.ceil(len(tokens) * 0.5)):
        result: list[dict] = []
        for idx, tok in enumerate(tokens):
            slot = matched_slots[idx]
            if slot is not None:
                result.append(slot)
                continue

            prev_end = 0.0
            for p in range(idx - 1, -1, -1):
                if matched_slots[p] is not None:
                    prev_end = matched_slots[p]["end"]
                    break

            next_start = duration_sec
            next_idx = len(tokens)
            for n in range(idx + 1, len(tokens)):
                if matched_slots[n] is not None:
                    next_start = matched_slots[n]["start"]
                    next_idx = n
                    break

            gap_count = max(1, next_idx - idx)
            step = max(0.05, (next_start - prev_end) / gap_count)
            s = min(duration_sec - 0.04, prev_end)
            e = min(duration_sec, s + step)
            item = {"word": tok, "start": s, "end": max(s + 0.04, e)}
            matched_slots[idx] = item
            result.append(item)
    else:
        weights = [max(2, len(_normalize_word_token(tok)) + 1) for tok in tokens]
        total_weight = sum(weights)
        usable_dur = max(0.25, duration_sec - 0.02)
        cursor = 0.0
        result = []
        for tok, w in zip(tokens, weights):
            span = usable_dur * (w / total_weight)
            result.append({
                "word": tok,
                "start": cursor,
                "end": min(duration_sec, cursor + max(0.05, span)),
            })
            cursor += span

    for i in range(len(result)):
        result[i]["start"] = max(0.0, min(duration_sec - 0.04, result[i]["start"]))
        if i < len(result) - 1:
            next_start = max(result[i]["start"] + 0.04, result[i + 1]["start"])
            gap = next_start - result[i]["end"]
            if 0.0 < gap <= 0.24:
                result[i]["end"] = next_start
            elif result[i]["end"] > next_start:
                result[i]["end"] = next_start
        else:
            result[i]["end"] = duration_sec

    return result


def _build_caption_chunks(words: list[dict], seg_slot_end: float) -> list[dict]:
    """Group spoken words into crisp 1-3 word caption chunks."""
    if not words:
        return []

    chunks: list[list[dict]] = []
    current: list[dict] = []

    for idx, w in enumerate(words):
        current.append(w)
        char_len = sum(len(x["word"]) for x in current) + max(0, len(current) - 1)
        ends_clause = w["word"].endswith((",", ".", "!", "?", ":"))
        long_gap_next = (
            idx < len(words) - 1 and (words[idx + 1]["start"] - w["end"]) > 0.16
        )
        if len(current) >= 3 or char_len >= 16 or ends_clause or long_gap_next:
            chunks.append(current)
            current = []

    if current:
        chunks.append(current)

    formatted = []
    for c_idx, grp in enumerate(chunks):
        c_start = grp[0]["start"]
        c_end = chunks[c_idx + 1][0]["start"] if c_idx < len(chunks) - 1 else max(grp[-1]["end"], seg_slot_end - 0.02)
        formatted.append({
            "start": round(c_start, 4),
            "end": round(c_end, 4),
            "words": [
                {
                    "word": item["word"],
                    "start": round(item["start"], 4),
                    "end": round(item["end"], 4),
                }
                for item in grp
            ],
        })
    return formatted


async def _synthesize_edge_segment_async(
    text: str, mp3_path: Path, voice: str, rate: str, pitch: str
) -> list[dict]:
    kwargs = {"rate": rate}
    sig = inspect.signature(edge_tts.Communicate.__init__)
    if "pitch" in sig.parameters:
        kwargs["pitch"] = pitch
    if "boundary" in sig.parameters:
        kwargs["boundary"] = "WordBoundary"

    communicate = edge_tts.Communicate(text, voice, **kwargs)
    audio_bytes = bytearray()
    word_events: list[dict] = []

    async for chunk in communicate.stream():
        chunk_type = chunk.get("type")
        if chunk_type == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk_type == "WordBoundary":
            offset_sec = float(chunk.get("offset", 0)) / 10_000_000.0
            dur_sec = float(chunk.get("duration", 0)) / 10_000_000.0
            word_text = str(chunk.get("text", "")).strip()
            if word_text:
                word_events.append({
                    "word": word_text,
                    "start": offset_sec,
                    "end": offset_sec + max(dur_sec, 0.07),
                })

    if not audio_bytes:
        raise RuntimeError("edge-tts returned empty audio stream.")

    mp3_path.write_bytes(bytes(audio_bytes))
    return word_events


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _generate_silent_fallback_audio(output_path: Path, duration_seconds: float):
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", f"{duration_seconds:.3f}",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(output_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def generate_voiceover_and_timeline(normalized_content: dict, output_dir: Path) -> tuple[Path, list[dict], float, str]:
    segment_specs = [
        {"id": "hook", "badge": "// THE BOTTLENECK", "text": normalized_content["hookText"]},
        {"id": "lockin", "badge": "// BEFORE VS AFTER", "text": normalized_content["lockInText"]},
        {"id": "point1", "badge": "01 // SPRINT BLOCK", "text": normalized_content["point1"]},
        {"id": "point2", "badge": "02 // SYSTEM FLOW", "text": normalized_content["point2"]},
        {"id": "point3", "badge": "03 // PROOF STACK", "text": normalized_content["point3"]},
        {"id": "takeaway", "badge": "// SAVE OR SEND", "text": normalized_content["takeawayText"]},
        {"id": "footer", "badge": "// LINK IN BIO", "text": normalized_content["footerLabel"]},
    ]

    temp_audio_dir = output_dir / "audio_segments"
    if temp_audio_dir.exists():
        shutil.rmtree(temp_audio_dir)
    temp_audio_dir.mkdir(exist_ok=True)

    master_audio_path = output_dir / "voiceover.mp3"

    if edge_tts is not None and shutil.which("ffmpeg") and shutil.which("ffprobe"):
        # Deduplicate voice preference list preserving order
        voice_candidates = list(dict.fromkeys(FALLBACK_TTS_VOICES))

        for chosen_voice in voice_candidates:
            try:
                wav_paths: list[Path] = []
                segment_meta: list[tuple[float, list[dict], float]] = []

                for idx, spec in enumerate(segment_specs):
                    spoken_text = _prepare_tts_text(spec["text"])
                    prosody = BEAT_PROSODY.get(spec["id"], {"rate": "+8%", "pitch": "+0Hz"})
                    seg_mp3 = temp_audio_dir / f"seg_{idx}_{spec['id']}.mp3"
                    seg_wav = temp_audio_dir / f"seg_{idx}_{spec['id']}.wav"

                    last_err = None
                    word_events: list[dict] = []
                    for _ in range(2):
                        try:
                            word_events = _run_async(
                                _synthesize_edge_segment_async(
                                    spoken_text,
                                    seg_mp3,
                                    chosen_voice,
                                    prosody["rate"],
                                    prosody["pitch"],
                                )
                            )
                            last_err = None
                            break
                        except Exception as exc:
                            last_err = exc

                    if last_err is not None:
                        raise last_err

                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", str(seg_mp3),
                            "-ar", "44100", "-ac", "1",
                            str(seg_wav),
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=True,
                    )

                    trimmed_wav, lead_trimmed = _trim_wav_silence(
                        seg_wav, temp_audio_dir, f"seg_{idx}_{spec['id']}"
                    )
                    seg_dur = _probe_audio_duration(trimmed_wav)
                    if seg_dur <= 0:
                        raise RuntimeError(f"ffprobe returned invalid duration for {trimmed_wav}")

                    wav_paths.append(trimmed_wav)
                    segment_meta.append((seg_dur, word_events, lead_trimmed))

                # Concatenate segments with tight pauses + apply studio vocal mastering chain
                ffmpeg_cmd = ["ffmpeg", "-y"]
                for wp in wav_paths:
                    ffmpeg_cmd.extend(["-i", str(wp)])

                filter_parts = []
                concat_inputs = []
                for i in range(len(wav_paths)):
                    pad_dur = OUTRO_PAD_SEC if i == len(wav_paths) - 1 else SEGMENT_GAP_SEC
                    filter_parts.append(
                        f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=mono,apad=pad_dur={pad_dur:.3f}[a{i}]"
                    )
                    concat_inputs.append(f"[a{i}]")

                vocal_chain = (
                    "highpass=f=85,"
                    "equalizer=f=160:t=q:w=1.2:g=2.5,"
                    "equalizer=f=3200:t=q:w=1.5:g=2.0,"
                    "acompressor=threshold=-18dB:ratio=2.8:attack=12:release=120:makeup=2,"
                    "loudnorm=I=-14:TP=-1.5:LRA=7"
                )
                filter_complex = (
                    ";".join(filter_parts)
                    + f";{''.join(concat_inputs)}concat=n={len(wav_paths)}:v=0:a=1[rawv];"
                    + f"[rawv]{vocal_chain}[outa]"
                )
                mastered_cmd = ffmpeg_cmd + [
                    "-filter_complex", filter_complex,
                    "-map", "[outa]",
                    "-c:a", "libmp3lame", "-b:a", "192k",
                    str(master_audio_path),
                ]
                try:
                    subprocess.run(mastered_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                except subprocess.CalledProcessError:
                    # Safe fallback to plain concat if any filter flag differs on runner FFmpeg
                    plain_fc = ";".join(filter_parts) + f";{''.join(concat_inputs)}concat=n={len(wav_paths)}:v=0:a=1[outa]"
                    subprocess.run(
                        ffmpeg_cmd + [
                            "-filter_complex", plain_fc,
                            "-map", "[outa]",
                            "-c:a", "libmp3lame", "-b:a", "192k",
                            str(master_audio_path),
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=True,
                    )

                measured_total = _probe_audio_duration(master_audio_path)

                timeline = []
                cursor = 0.0
                for idx, (spec, (seg_dur, raw_events, lead_trimmed)) in enumerate(zip(segment_specs, segment_meta)):
                    pad = OUTRO_PAD_SEC if idx == len(segment_specs) - 1 else SEGMENT_GAP_SEC
                    seg_start = cursor
                    seg_end = seg_start + seg_dur
                    words = _align_word_timings(spec["text"], seg_dur, raw_events, lead_trimmed)
                    for w in words:
                        w["start"] = round(seg_start + w["start"], 4)
                        w["end"] = round(seg_start + w["end"], 4)
                    slot_end = round(seg_end + pad, 4)
                    timeline.append({
                        "id": spec["id"],
                        "badge": spec["badge"],
                        "text": spec["text"],
                        "start": round(seg_start, 4),
                        "end": round(seg_end, 4),
                        "slotEnd": slot_end,
                        "words": words,
                        "chunks": _build_caption_chunks(words, slot_end),
                    })
                    cursor = seg_end + pad

                total_duration = max(measured_total, cursor)
                shutil.rmtree(temp_audio_dir, ignore_errors=True)
                print(f"Generated mastered edge-tts voiceover ({chosen_voice}): {total_duration:.2f}s across {len(timeline)} beats.")
                return master_audio_path, timeline, total_duration, chosen_voice

            except Exception as exc:
                print(f"[WARN] Voice '{chosen_voice}' synthesis failed ({exc}). Trying next fallback...")

    # Safe fallback to FFmpeg anullsrc when offline / edge-tts unavailable
    timeline = []
    cursor = 0.0
    for idx, spec in enumerate(segment_specs):
        word_count = max(1, len(spec["text"].split()))
        seg_dur = max(1.4, word_count * 0.28 + 0.28)
        pad = OUTRO_PAD_SEC if idx == len(segment_specs) - 1 else SEGMENT_GAP_SEC
        seg_start = cursor
        seg_end = seg_start + seg_dur
        words = _align_word_timings(spec["text"], seg_dur, [], 0.0)
        for w in words:
            w["start"] = round(seg_start + w["start"], 4)
            w["end"] = round(seg_start + w["end"], 4)
        slot_end = round(seg_end + pad, 4)
        timeline.append({
            "id": spec["id"],
            "badge": spec["badge"],
            "text": spec["text"],
            "start": round(seg_start, 4),
            "end": round(seg_end, 4),
            "slotEnd": slot_end,
            "words": words,
            "chunks": _build_caption_chunks(words, slot_end),
        })
        cursor = seg_end + pad

    total_duration = cursor
    _generate_silent_fallback_audio(master_audio_path, total_duration)
    probed = _probe_audio_duration(master_audio_path)
    if probed > 0:
        total_duration = max(total_duration, probed)
    shutil.rmtree(temp_audio_dir, ignore_errors=True)
    return master_audio_path, timeline, total_duration, "anullsrc_fallback"


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Programmatic Motion Reel Studio</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;700;800;900&family=JetBrains+Mono:wght@600;700&display=swap');

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    html, body {
      width: 1080px;
      height: 1920px;
      background: #121212;
      color: #F8FAFC;
      font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
      overflow: hidden;
      position: relative;
      -webkit-font-smoothing: antialiased;
      text-rendering: optimizeLegibility;
    }

    .canvas-root {
      position: relative;
      width: 1080px;
      height: 1920px;
      background: #121212;
      overflow: hidden;
    }

    .bg-orb {
      position: absolute;
      border-radius: 999px;
      pointer-events: none;
      filter: blur(95px);
      will-change: transform;
    }
    .orb-blue {
      width: 780px;
      height: 780px;
      top: -150px;
      left: -170px;
      background: radial-gradient(circle, rgba(0, 102, 255, 0.34) 0%, rgba(0, 102, 255, 0) 70%);
    }
    .orb-gold {
      width: 720px;
      height: 720px;
      bottom: 60px;
      right: -180px;
      background: radial-gradient(circle, rgba(245, 158, 11, 0.24) 0%, rgba(245, 158, 11, 0) 70%);
    }

    .grid-overlay {
      position: absolute;
      inset: -120px;
      background-image:
        linear-gradient(to right, rgba(255, 255, 255, 0.04) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(255, 255, 255, 0.04) 1px, transparent 1px);
      background-size: 64px 64px;
      mask-image: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.96) 22%, rgba(0, 0, 0, 0.14) 86%);
      -webkit-mask-image: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.96) 22%, rgba(0, 0, 0, 0.14) 86%);
      pointer-events: none;
      z-index: 1;
    }

    /* Top HUD */
    .top-hud {
      position: absolute;
      top: 96px;
      left: 68px;
      right: 68px;
      z-index: 20;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    .hud-meta-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .hud-pill {
      display: inline-flex;
      align-items: center;
      gap: 12px;
      padding: 10px 22px;
      background: rgba(30, 30, 30, 0.92);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 999px;
    }

    .hud-dot {
      width: 11px;
      height: 11px;
      border-radius: 999px;
      background: #0066FF;
      box-shadow: 0 0 14px #0066FF;
    }

    .hud-badge-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 20px;
      font-weight: 700;
      letter-spacing: 0.14em;
      color: #E2E8F0;
      text-transform: uppercase;
    }

    .hud-timer {
      font-family: 'JetBrains Mono', monospace;
      font-size: 22px;
      font-weight: 700;
      color: #94A3B8;
      display: flex;
      align-items: center;
      gap: 16px;
    }

    .hud-step-count {
      color: #F59E0B;
    }

    .progress-rail {
      display: flex;
      align-items: center;
      gap: 8px;
      width: 100%;
      height: 7px;
    }

    .progress-seg {
      position: relative;
      height: 100%;
      background: #1E1E1E;
      border-radius: 999px;
      overflow: hidden;
      border: 1px solid rgba(255, 255, 255, 0.08);
    }

    .progress-fill {
      position: absolute;
      inset: 0 auto 0 0;
      width: 0%;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
      border-radius: 999px;
    }

    /* Stage */
    .stage {
      position: absolute;
      top: 230px;
      left: 68px;
      right: 68px;
      bottom: 415px;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .beat-scene {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: stretch;
      opacity: 0;
      pointer-events: none;
      will-change: transform, opacity;
    }

    /* BEAT 0: Hook Instant Contrast Snap */
    .hook-container {
      display: flex;
      flex-direction: column;
      gap: 36px;
      align-items: center;
      text-align: center;
    }

    .hook-contrast-strip {
      display: flex;
      width: 100%;
      gap: 16px;
    }

    .contrast-box {
      flex: 1;
      padding: 22px 24px;
      border-radius: 22px;
      background: #1E1E1E;
      border: 1.5px solid rgba(255, 255, 255, 0.12);
      display: flex;
      flex-direction: column;
      gap: 8px;
      text-align: left;
    }

    .contrast-box.bad {
      border-color: rgba(239, 68, 68, 0.50);
      background: linear-gradient(155deg, rgba(239, 68, 68, 0.14) 0%, #1E1E1E 75%);
    }

    .contrast-box.good {
      border-color: rgba(0, 102, 255, 0.65);
      background: linear-gradient(155deg, rgba(0, 102, 255, 0.22) 0%, #1E1E1E 75%);
      box-shadow: 0 18px 46px rgba(0, 102, 255, 0.20);
    }

    .contrast-tag {
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0.14em;
      text-transform: uppercase;
    }
    .contrast-box.bad .contrast-tag { color: #F87171; }
    .contrast-box.good .contrast-tag { color: #F59E0B; }

    .contrast-val {
      font-size: 27px;
      font-weight: 800;
      color: #FFFFFF;
      text-transform: uppercase;
      line-height: 1.18;
    }

    .hook-hero-title {
      font-size: 72px;
      font-weight: 900;
      line-height: 1.08;
      letter-spacing: -0.035em;
      text-transform: uppercase;
      color: #FFFFFF;
    }

    .hook-snap-bar {
      height: 8px;
      border-radius: 999px;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
      box-shadow: 0 0 28px rgba(0, 102, 255, 0.55);
      width: 420px;
    }

    /* BEAT 1: Before vs After Split Metaphor */
    .split-metaphor-wrap {
      display: flex;
      flex-direction: column;
      gap: 28px;
    }

    .split-cards-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 22px;
    }

    .split-state-card {
      padding: 32px 28px;
      border-radius: 28px;
      background: #1E1E1E;
      border: 2px solid rgba(255, 255, 255, 0.12);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .split-state-card.before {
      border-color: rgba(239, 68, 68, 0.42);
      opacity: 0.85;
    }

    .split-state-card.after {
      border-color: #F59E0B;
      background: linear-gradient(160deg, rgba(0, 102, 255, 0.22) 0%, #1E1E1E 65%);
      box-shadow: 0 24px 60px rgba(0, 102, 255, 0.22);
    }

    .split-state-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 19px;
      font-weight: 700;
      letter-spacing: 0.16em;
      text-transform: uppercase;
    }
    .split-state-card.before .split-state-label { color: #F87171; }
    .split-state-card.after .split-state-label { color: #F59E0B; }

    .split-state-title {
      font-size: 32px;
      font-weight: 900;
      line-height: 1.15;
      color: #FFFFFF;
      text-transform: uppercase;
    }

    .lockin-callout {
      padding: 44px 44px;
      border-radius: 32px;
      background: #1E1E1E;
      border: 1.5px solid rgba(255, 255, 255, 0.12);
      box-shadow: 0 28px 70px rgba(0, 0, 0, 0.60);
    }

    .lockin-callout-text {
      font-size: 48px;
      font-weight: 900;
      line-height: 1.14;
      letter-spacing: -0.025em;
      text-transform: uppercase;
      color: #F8FAFC;
    }

    /* BEAT 2-4: Distinct Motion Cards */
    .surface-card {
      position: relative;
      background: linear-gradient(165deg, #1E1E1E 0%, #16171B 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.12);
      border-radius: 34px;
      padding: 54px 48px;
      box-shadow: 0 32px 84px rgba(0, 0, 0, 0.64), inset 0 1px 0 rgba(255, 255, 255, 0.08);
      display: flex;
      flex-direction: column;
      gap: 32px;
      overflow: hidden;
    }

    .card-kicker {
      font-family: 'JetBrains Mono', monospace;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0.18em;
      color: #0066FF;
      text-transform: uppercase;
    }
    .card-kicker.gold { color: #F59E0B; }

    .card-headline {
      font-size: 56px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      color: #FFFFFF;
    }

    .card-visual-panel {
      background: rgba(18, 18, 18, 0.78);
      border: 1px solid rgba(255, 255, 255, 0.09);
      border-radius: 24px;
      padding: 28px 30px;
    }

    /* Timeline Sprint Metaphor (Beat 2) */
    .tl-track-wrap {
      position: relative;
      height: 16px;
      background: rgba(255, 255, 255, 0.09);
      border-radius: 999px;
      margin: 26px 14px 36px;
    }
    .tl-fill {
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
      box-shadow: 0 0 22px rgba(0, 102, 255, 0.55);
    }
    .tl-nodes-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-top: -48px;
      position: relative;
      z-index: 2;
    }
    .tl-node {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;
    }
    .tl-dot {
      width: 28px;
      height: 28px;
      border-radius: 999px;
      background: #1E1E1E;
      border: 4px solid rgba(255, 255, 255, 0.22);
    }
    .tl-time {
      font-family: 'JetBrains Mono', monospace;
      font-size: 20px;
      font-weight: 700;
      color: #94A3B8;
    }
    .tl-sub-labels {
      display: flex;
      justify-content: space-between;
      margin-top: 12px;
    }
    .tl-sub {
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      color: #64748B;
      text-transform: uppercase;
    }

    /* 30-Day Tracker Grid / Checklist (Beat 4) */
    .day-grid {
      display: grid;
      grid-template-columns: repeat(10, 1fr);
      gap: 10px;
    }
    .day-cell {
      aspect-ratio: 1;
      border-radius: 10px;
      background: rgba(255, 255, 255, 0.07);
      border: 1px solid rgba(255, 255, 255, 0.08);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: 'JetBrains Mono', monospace;
      font-size: 16px;
      font-weight: 700;
      color: rgba(255, 255, 255, 0.35);
    }

    .check-rows {
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .check-row {
      display: flex;
      align-items: center;
      gap: 16px;
      padding: 16px 20px;
      border-radius: 16px;
      background: rgba(30, 30, 30, 0.72);
      border: 1.5px solid rgba(255, 255, 255, 0.09);
    }
    .check-box {
      width: 28px;
      height: 28px;
      border-radius: 8px;
      border: 2px solid rgba(255, 255, 255, 0.25);
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 900;
      font-size: 18px;
      color: #121212;
    }
    .check-txt {
      font-size: 24px;
      font-weight: 800;
      color: #E2E8F0;
      text-transform: uppercase;
    }

    /* BEAT 5: Save / Share Takeaway Card */
    .takeaway-card {
      background: linear-gradient(155deg, rgba(245, 158, 11, 0.16) 0%, #1E1E1E 50%, rgba(0, 102, 255, 0.16) 100%);
      border: 2px solid rgba(245, 158, 11, 0.58);
      border-radius: 36px;
      padding: 64px 52px;
      box-shadow: 0 36px 96px rgba(0, 0, 0, 0.70), 0 0 70px rgba(245, 158, 11, 0.14);
      display: flex;
      flex-direction: column;
      gap: 34px;
      align-items: flex-start;
    }

    .takeaway-pill {
      display: inline-flex;
      align-items: center;
      gap: 12px;
      padding: 12px 22px;
      border-radius: 999px;
      background: rgba(245, 158, 11, 0.20);
      border: 1px solid rgba(245, 158, 11, 0.55);
      font-family: 'JetBrains Mono', monospace;
      font-size: 20px;
      font-weight: 700;
      color: #F59E0B;
      letter-spacing: 0.14em;
      text-transform: uppercase;
    }

    .takeaway-quote {
      font-size: 56px;
      font-weight: 900;
      line-height: 1.14;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      color: #FFFFFF;
    }

    .takeaway-bar {
      height: 8px;
      border-radius: 999px;
      background: linear-gradient(90deg, #F59E0B 0%, #0066FF 100%);
      width: 100%;
    }

    /* BEAT 6: Tangible Asset Fan-Out CTA */
    .fan-stage {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 28px;
    }

    .fan-headline {
      font-size: 54px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      text-align: center;
      color: #FFFFFF;
      max-width: 880px;
    }

    .fan-cards-wrap {
      position: relative;
      width: 880px;
      height: 460px;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .fan-card {
      position: absolute;
      width: 255px;
      height: 345px;
      background: linear-gradient(170deg, #24262D 0%, #17181C 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.18);
      border-radius: 22px;
      padding: 22px 20px;
      box-shadow: 0 28px 65px rgba(0, 0, 0, 0.72);
      display: flex;
      flex-direction: column;
      gap: 14px;
      will-change: transform, opacity;
    }

    .fan-card-bar {
      height: 8px;
      width: 68%;
      border-radius: 999px;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
    }

    .fan-card-title {
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      color: #F8FAFC;
      text-transform: uppercase;
    }

    .fan-card-grid {
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 7px;
      margin-top: 6px;
    }
    .fan-cell {
      aspect-ratio: 1;
      border-radius: 6px;
      background: rgba(255, 255, 255, 0.08);
    }
    .fan-cell.on-blue { background: #0066FF; }
    .fan-cell.on-gold { background: #F59E0B; }

    .fan-lines {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 6px;
    }
    .fan-line {
      height: 10px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.12);
    }
    .fan-line.hi { background: rgba(245, 158, 11, 0.48); }

    /* Rapid 1-3 Word Synchronized Captions */
    .caption-box {
      position: absolute;
      bottom: 292px;
      left: 68px;
      right: 68px;
      height: 106px;
      z-index: 18;
      display: flex;
      align-items: center;
      justify-content: center;
      pointer-events: none;
    }

    .caption-line {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: center;
      gap: 10px;
      padding: 12px 26px;
      border-radius: 20px;
      background: rgba(18, 18, 18, 0.78);
      border: 1px solid rgba(255, 255, 255, 0.10);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.58);
      will-change: transform, opacity;
    }

    .cap-word {
      font-size: 44px;
      font-weight: 900;
      letter-spacing: -0.025em;
      text-transform: uppercase;
      color: rgba(248, 250, 252, 0.62);
      padding: 2px 8px;
      border-radius: 10px;
    }
    .cap-word.spoken { color: #FFFFFF; }
    .cap-word.active {
      color: #FFFFFF;
      background: rgba(0, 102, 255, 0.42);
      box-shadow: inset 0 -4px 0 #F59E0B;
    }

    /* Equalizer */
    .voice-eq {
      position: absolute;
      bottom: 236px;
      left: 68px;
      right: 68px;
      height: 40px;
      z-index: 16;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 9px;
    }
    .eq-bar {
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: linear-gradient(180deg, #F59E0B 0%, #0066FF 100%);
      opacity: 0.75;
    }

    /* Semantic Footer CTA Bar */
    footer#reel-footer {
      position: absolute;
      bottom: 106px;
      left: 68px;
      right: 68px;
      height: 108px;
      z-index: 22;
      background: #1E1E1E;
      border: 1.5px solid rgba(255, 255, 255, 0.16);
      border-radius: 26px;
      padding: 0 32px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55);
      overflow: hidden;
      will-change: transform, border-color, box-shadow;
    }

    .footer-shimmer {
      position: absolute;
      top: 0;
      bottom: 0;
      width: 260px;
      background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.20) 50%, transparent 100%);
      transform: translateX(-340px) skewX(-20deg);
      pointer-events: none;
    }

    .footer-left {
      display: flex;
      align-items: center;
      gap: 18px;
      min-width: 0;
      flex: 1;
    }

    .footer-tag {
      flex-shrink: 0;
      padding: 10px 16px;
      border-radius: 12px;
      background: rgba(245, 158, 11, 0.16);
      border: 1px solid rgba(245, 158, 11, 0.45);
      color: #F59E0B;
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
    }

    .footer-label-text {
      font-size: 24px;
      font-weight: 800;
      letter-spacing: 0.02em;
      color: #F8FAFC;
      text-transform: uppercase;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .footer-arrow-pill {
      flex-shrink: 0;
      margin-left: 16px;
      width: 56px;
      height: 56px;
      border-radius: 16px;
      background: #0066FF;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 8px 24px rgba(0, 102, 255, 0.45);
      will-change: transform, background-color;
    }
  </style>
</head>
<body>
  <div class="canvas-root">
    <div class="bg-orb orb-blue" id="orb-blue"></div>
    <div class="bg-orb orb-gold" id="orb-gold"></div>
    <div class="grid-overlay" id="grid-overlay"></div>

    <header class="top-hud">
      <div class="hud-meta-row">
        <div class="hud-pill">
          <div class="hud-dot" id="hud-dot"></div>
          <div class="hud-badge-text" id="hud-badge">// THE BOTTLENECK</div>
        </div>
        <div class="hud-timer">
          <span class="hud-step-count" id="hud-step">01 / 07</span>
          <span id="hud-clock">00:00.0</span>
        </div>
      </div>
      <div class="progress-rail" id="progress-rail"></div>
    </header>

    <main class="stage">
      <!-- BEAT 0: Hook Instant Contrast Snap -->
      <section class="beat-scene" id="scene-hook">
        <div class="hook-container">
          <div class="hook-contrast-strip">
            <div class="contrast-box bad">
              <div class="contrast-tag">✕ BOTTLENECK</div>
              <div class="contrast-val" id="hook-before-text"></div>
            </div>
            <div class="contrast-box good">
              <div class="contrast-tag">✓ 90-MIN FIX</div>
              <div class="contrast-val" id="hook-after-text"></div>
            </div>
          </div>
          <div class="hook-hero-title" id="hook-headline"></div>
          <div class="hook-snap-bar" id="hook-snap-bar"></div>
        </div>
      </section>

      <!-- BEAT 1: Before vs After Split Metaphor -->
      <section class="beat-scene" id="scene-lockin">
        <div class="split-metaphor-wrap">
          <div class="split-cards-grid">
            <div class="split-state-card before" id="split-card-before">
              <div class="split-state-label">✕ OLD DEFAULT</div>
              <div class="split-state-title" id="lockin-before-txt"></div>
            </div>
            <div class="split-state-card after" id="split-card-after">
              <div class="split-state-label">✓ NEW SYSTEM</div>
              <div class="split-state-title" id="lockin-after-txt"></div>
            </div>
          </div>
          <div class="lockin-callout">
            <div class="lockin-callout-text" id="lockin-text"></div>
          </div>
        </div>
      </section>

      <!-- BEAT 2: 90-Minute Timeline Sprint Block -->
      <section class="beat-scene" id="scene-point1">
        <div class="surface-card">
          <div class="card-kicker">01 // 90-MINUTE TIMELINE BLOCK</div>
          <div class="card-headline" id="p1-text"></div>
          <div class="card-visual-panel">
            <div class="tl-track-wrap">
              <div class="tl-fill" id="tl-fill"></div>
            </div>
            <div class="tl-nodes-row">
              <div class="tl-node"><div class="tl-dot" id="tl-node-0"></div><div class="tl-time">00M</div></div>
              <div class="tl-node"><div class="tl-dot" id="tl-node-1"></div><div class="tl-time">30M</div></div>
              <div class="tl-node"><div class="tl-dot" id="tl-node-2"></div><div class="tl-time">60M</div></div>
              <div class="tl-node"><div class="tl-dot" id="tl-node-3"></div><div class="tl-time">90M</div></div>
            </div>
            <div class="tl-sub-labels">
              <span class="tl-sub" id="tl-lbl-0">LOCK SCOPE</span>
              <span class="tl-sub" id="tl-lbl-1">DEEP BUILD</span>
              <span class="tl-sub" id="tl-lbl-2">SHIP PROOF</span>
            </div>
          </div>
        </div>
      </section>

      <!-- BEAT 3: Step-by-Step System Flow (SVG) -->
      <section class="beat-scene" id="scene-point2">
        <div class="surface-card">
          <div class="card-kicker">02 // SYSTEM EXECUTION FLOW</div>
          <div class="card-headline" id="p2-text"></div>
          <div class="card-visual-panel">
            <svg width="100%" height="146" viewBox="0 0 780 146">
              <line x1="120" y1="64" x2="660" y2="64" stroke="rgba(255,255,255,0.12)" stroke-width="5" stroke-linecap="round" />
              <line id="flow-line-anim" x1="120" y1="64" x2="660" y2="64" stroke="#0066FF" stroke-width="5" stroke-dasharray="14 14" stroke-linecap="round" />
              <circle id="flow-n0" cx="120" cy="64" r="26" fill="#1E1E1E" stroke="#0066FF" stroke-width="4" />
              <circle id="flow-n1" cx="390" cy="64" r="26" fill="#1E1E1E" stroke="#38BDF8" stroke-width="4" />
              <circle id="flow-n2" cx="660" cy="64" r="26" fill="#1E1E1E" stroke="#F59E0B" stroke-width="4" />
              <circle id="flow-packet" cx="120" cy="64" r="10" fill="#F59E0B" />
              <text id="flow-t0" x="120" y="122" text-anchor="middle" fill="#94A3B8" font-family="JetBrains Mono, monospace" font-size="18" font-weight="700">INPUT</text>
              <text id="flow-t1" x="390" y="122" text-anchor="middle" fill="#38BDF8" font-family="JetBrains Mono, monospace" font-size="18" font-weight="700">STRUCTURE</text>
              <text id="flow-t2" x="660" y="122" text-anchor="middle" fill="#F59E0B" font-family="JetBrains Mono, monospace" font-size="18" font-weight="700">ASSET</text>
            </svg>
          </div>
        </div>
      </section>

      <!-- BEAT 4: Product-Adaptive Proof Stack (30-Day Tracker OR Launch Checklist) -->
      <section class="beat-scene" id="scene-point3">
        <div class="surface-card">
          <div class="card-kicker gold" id="p3-kicker">03 // COMPOUNDING PROOF</div>
          <div class="card-headline" id="p3-text"></div>
          <div class="card-visual-panel" id="p3-tracker-wrap" style="display:none;">
            <div class="day-grid" id="p3-day-grid"></div>
          </div>
          <div class="card-visual-panel" id="p3-checklist-wrap" style="display:none;">
            <div class="check-rows" id="p3-check-rows"></div>
          </div>
        </div>
      </section>

      <!-- BEAT 5: High-Signal Save / Share Takeaway -->
      <section class="beat-scene" id="scene-takeaway">
        <div class="takeaway-card">
          <div class="takeaway-pill">★ SAVE / SEND THIS</div>
          <div class="takeaway-quote" id="takeaway-text"></div>
          <div class="takeaway-bar" id="takeaway-bar"></div>
        </div>
      </section>

      <!-- BEAT 6: Tangible Deliverable Fan-Out CTA -->
      <section class="beat-scene" id="scene-footer">
        <div class="fan-stage">
          <div class="fan-headline" id="footer-hero-text"></div>
          <div class="fan-cards-wrap" id="fan-cards-wrap"></div>
          <svg id="cta-chevrons" width="120" height="72" viewBox="0 0 120 72">
            <path id="chev-1" d="M 30 10 L 60 32 L 90 10" fill="none" stroke="#0066FF" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
            <path id="chev-2" d="M 30 34 L 60 56 L 90 34" fill="none" stroke="#F59E0B" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </div>
      </section>
    </main>

    <div class="caption-box" id="caption-box">
      <div class="caption-line" id="caption-line"></div>
    </div>

    <div class="voice-eq" id="voice-eq"></div>

    <footer id="reel-footer">
      <div class="footer-shimmer" id="footer-shimmer"></div>
      <div class="footer-left">
        <span class="footer-tag" id="footer-tag">BIO LINK</span>
        <span class="footer-label-text" id="footer-static-label"></span>
      </div>
      <div class="footer-arrow-pill" id="footer-arrow-pill">
        <svg id="footer-arrow-svg" width="26" height="26" viewBox="0 0 24 24" fill="none">
          <path d="M5 12H19M19 12L13 6M19 12L13 18" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </div>
    </footer>
  </div>

  <script>
    const PAYLOAD = __PAYLOAD_JSON__;
    const TIMELINE = PAYLOAD.timeline;
    const TOTAL_DURATION = Math.max(PAYLOAD.totalDuration, 0.5);
    const IS_PROTOCOL = PAYLOAD.theme === "protocol";

    const clamp01 = (v) => Math.max(0, Math.min(1, v));
    const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
    const easeOutBack = (x) => {
      const t = clamp01(x) - 1;
      const c1 = 1.70158;
      const c3 = c1 + 1;
      return 1 + c3 * t * t * t + c1 * t * t;
    };

    // Progress rail
    const progressRailEl = document.getElementById("progress-rail");
    const segFillEls = [];
    TIMELINE.forEach((seg) => {
      const wrap = document.createElement("div");
      wrap.className = "progress-seg";
      wrap.style.flex = String(Math.max(0.2, seg.slotEnd - seg.start));
      const fill = document.createElement("div");
      fill.className = "progress-fill";
      wrap.appendChild(fill);
      progressRailEl.appendChild(wrap);
      segFillEls.push({ seg, fill });
    });

    // Populate beat texts
    document.getElementById("hook-before-text").textContent = PAYLOAD.beforeLabel;
    document.getElementById("hook-after-text").textContent = PAYLOAD.afterLabel;
    document.getElementById("hook-headline").textContent = TIMELINE[0].text;

    document.getElementById("lockin-before-txt").textContent = PAYLOAD.beforeLabel;
    document.getElementById("lockin-after-txt").textContent = PAYLOAD.afterLabel;
    document.getElementById("lockin-text").textContent = TIMELINE[1].text;

    document.getElementById("p1-text").textContent = TIMELINE[2].text;
    document.getElementById("p2-text").textContent = TIMELINE[3].text;
    document.getElementById("p3-text").textContent = TIMELINE[4].text;
    document.getElementById("takeaway-text").textContent = TIMELINE[5].text;
    document.getElementById("footer-hero-text").textContent = TIMELINE[6].text;
    document.getElementById("footer-static-label").textContent = PAYLOAD.footerLabel;

    if (IS_PROTOCOL) {
      document.getElementById("tl-lbl-0").textContent = "LOCK BLOCK";
      document.getElementById("tl-lbl-1").textContent = "ZERO TABS";
      document.getElementById("tl-lbl-2").textContent = "LOG DAY";
      document.getElementById("flow-t0").textContent = "BLOCK";
      document.getElementById("flow-t1").textContent = "EXECUTE";
      document.getElementById("flow-t2").textContent = "TRACKER";
      document.getElementById("p3-kicker").textContent = "03 // 30-DAY IDENTITY TRACKER";
      document.getElementById("p3-tracker-wrap").style.display = "block";
    } else {
      document.getElementById("flow-t0").textContent = "PROBLEM";
      document.getElementById("flow-t1").textContent = "OFFER MAP";
      document.getElementById("flow-t2").textContent = "LIVE LINK";
      document.getElementById("p3-kicker").textContent = "03 // 90-MIN LAUNCH CHECKLIST";
      document.getElementById("p3-checklist-wrap").style.display = "block";
    }

    // Build 30-Day Tracker cells
    const dayCells = [];
    const dayGridEl = document.getElementById("p3-day-grid");
    for (let d = 1; d <= 30; d++) {
      const cell = document.createElement("div");
      cell.className = "day-cell";
      cell.textContent = String(d).padStart(2, "0");
      dayGridEl.appendChild(cell);
      dayCells.push(cell);
    }

    // Build 3 Launch Checklist rows (for Compression System)
    const checkRows = [];
    const checkSpecs = ["ONE CORE PROBLEM DEFINED", "CLEAN 3-STEP SOLUTION BUILT", "CHECKOUT LINK PUBLISHED"];
    const checkRowsEl = document.getElementById("p3-check-rows");
    checkSpecs.forEach((txt) => {
      const r = document.createElement("div");
      r.className = "check-row";
      const box = document.createElement("div");
      box.className = "check-box";
      const label = document.createElement("div");
      label.className = "check-txt";
      label.textContent = txt;
      r.appendChild(box);
      r.appendChild(label);
      checkRowsEl.appendChild(r);
      checkRows.push({ row: r, box, label });
    });

    // Build 4 Deliverable Fan-Out Cards
    const fanWrapEl = document.getElementById("fan-cards-wrap");
    const fanCardSpecs = IS_PROTOCOL
      ? [
          { title: "DAY 01 - 10", type: "grid", activeCount: 10 },
          { title: "90M PROTOCOL", type: "lines" },
          { title: "DAY 11 - 20", type: "grid", activeCount: 10 },
          { title: "DAY 21 - 30", type: "grid", activeCount: 9 },
        ]
      : [
          { title: "01 // PROBLEM", type: "lines" },
          { title: "90M SPRINT", type: "grid", activeCount: 16 },
          { title: "02 // OFFER", type: "lines" },
          { title: "03 // LAUNCH", type: "lines" },
        ];

    const fanCardEls = [];
    fanCardSpecs.forEach((fc) => {
      const card = document.createElement("div");
      card.className = "fan-card";
      const bar = document.createElement("div");
      bar.className = "fan-card-bar";
      const title = document.createElement("div");
      title.className = "fan-card-title";
      title.textContent = fc.title;
      card.appendChild(bar);
      card.appendChild(title);

      if (fc.type === "grid") {
        const g = document.createElement("div");
        g.className = "fan-card-grid";
        for (let k = 0; k < 20; k++) {
          const cell = document.createElement("div");
          cell.className = "fan-cell" + (k < fc.activeCount ? (k % 3 === 0 ? " on-gold" : " on-blue") : "");
          g.appendChild(cell);
        }
        card.appendChild(g);
      } else {
        const lines = document.createElement("div");
        lines.className = "fan-lines";
        [88, 65, 92, 54, 78, 60].forEach((w, li) => {
          const ln = document.createElement("div");
          ln.className = "fan-line" + (li === 0 || li === 3 ? " hi" : "");
          ln.style.width = `${w}%`;
          lines.appendChild(ln);
        });
        card.appendChild(lines);
      }
      fanWrapEl.appendChild(card);
      fanCardEls.push(card);
    });

    // Equalizer
    const eqContainer = document.getElementById("voice-eq");
    const eqBars = [];
    for (let i = 0; i < 28; i++) {
      const bar = document.createElement("div");
      bar.className = "eq-bar";
      eqContainer.appendChild(bar);
      eqBars.push(bar);
    }

    const orbBlue = document.getElementById("orb-blue");
    const orbGold = document.getElementById("orb-gold");
    const gridOverlay = document.getElementById("grid-overlay");
    const hudBadge = document.getElementById("hud-badge");
    const hudDot = document.getElementById("hud-dot");
    const hudStep = document.getElementById("hud-step");
    const hudClock = document.getElementById("hud-clock");
    const captionLineEl = document.getElementById("caption-line");
    const footerEl = document.getElementById("reel-footer");
    const footerShimmer = document.getElementById("footer-shimmer");
    const footerTag = document.getElementById("footer-tag");
    const footerArrowPill = document.getElementById("footer-arrow-pill");
    const footerArrowSvg = document.getElementById("footer-arrow-svg");

    let lastChunkKey = "";
    let captionWordSpans = [];

    function renderCaptionChunk(activeSeg, t) {
      const chunks = activeSeg.chunks || [];
      let chosen = chunks[0] || null;
      for (let i = 0; i < chunks.length; i++) {
        if (t >= chunks[i].start) {
          chosen = chunks[i];
        }
      }
      if (!chosen) {
        captionLineEl.style.opacity = "0";
        return;
      }

      const chunkKey = `${activeSeg.id}:${chosen.start}`;
      if (chunkKey !== lastChunkKey) {
        lastChunkKey = chunkKey;
        captionLineEl.innerHTML = "";
        captionWordSpans = [];
        chosen.words.forEach((w) => {
          const sp = document.createElement("span");
          sp.className = "cap-word";
          sp.textContent = w.word;
          captionLineEl.appendChild(sp);
          captionWordSpans.push({ el: sp, data: w });
        });
      }

      const chunkEnter = easeOutBack((t - chosen.start + 0.03) / 0.14);
      const scale = 0.93 + 0.07 * chunkEnter;
      captionLineEl.style.opacity = "1";
      captionLineEl.style.transform = `scale(${scale.toFixed(4)})`;

      captionWordSpans.forEach(({ el, data }) => {
        el.classList.remove("active", "spoken");
        if (t >= data.start && t < data.end) {
          el.classList.add("active");
        } else if (t >= data.end) {
          el.classList.add("spoken");
        }
      });
    }

    window.seekToTime = function seekToTime(rawTime) {
      const t = Math.max(0, Math.min(TOTAL_DURATION, Number(rawTime) || 0));

      // Background drift
      orbBlue.style.transform = `translate3d(${(Math.sin(t * 0.75) * 44).toFixed(2)}px, ${(Math.cos(t * 0.6) * 38).toFixed(2)}px, 0)`;
      orbGold.style.transform = `translate3d(${(Math.cos(t * 0.7) * -42).toFixed(2)}px, ${(Math.sin(t * 0.55) * 36).toFixed(2)}px, 0)`;
      gridOverlay.style.transform = `translate3d(0, ${(-((t * 32) % 64)).toFixed(2)}px, 0)`;

      // Active beat resolution
      let activeIdx = 0;
      for (let i = 0; i < TIMELINE.length; i++) {
        if (t >= TIMELINE[i].start) {
          activeIdx = i;
        }
      }
      const activeSeg = TIMELINE[activeIdx];
      const beatId = activeSeg.id;
      const isGold = beatId === "lockin" || beatId === "point3" || beatId === "takeaway" || beatId === "footer";

      // HUD
      hudBadge.textContent = activeSeg.badge;
      hudStep.textContent = `0${activeIdx + 1} / 0${TIMELINE.length}`;
      const mins = Math.floor(t / 60);
      const secs = (t % 60).toFixed(1).padStart(4, "0");
      hudClock.textContent = `${String(mins).padStart(2, "0")}:${secs}`;

      const dotPulse = 0.85 + 0.35 * Math.sin(t * 7.5);
      hudDot.style.transform = `scale(${dotPulse.toFixed(3)})`;
      hudDot.style.background = isGold ? "#F59E0B" : "#0066FF";
      hudDot.style.boxShadow = isGold ? "0 0 18px #F59E0B" : "0 0 18px #0066FF";

      segFillEls.forEach(({ seg, fill }) => {
        const pct = clamp01((t - seg.start) / Math.max(0.05, seg.slotEnd - seg.start)) * 100;
        fill.style.width = `${pct.toFixed(2)}%`;
      });

      // Zero-dim crisp beat transitions (instant Frame 0 contrast snap on Beat 0)
      TIMELINE.forEach((seg, idx) => {
        const el = document.getElementById(`scene-${seg.id}`);
        if (!el) return;

        let opacity = 0;
        let translateY = 0;
        let scale = 1;

        if (idx === activeIdx) {
          if (idx === 0) {
            const snapP = easeOutBack((t + 0.16) / 0.24);
            opacity = 1;
            scale = 0.98 + 0.02 * snapP;
            translateY = (1 - snapP) * 14;
          } else {
            const enterP = easeOutBack((t - seg.start + 0.03) / 0.19);
            opacity = clamp01(enterP * 1.9);
            scale = 0.96 + 0.04 * enterP;
            translateY = (1 - enterP) * 28;
          }

          if (idx < TIMELINE.length - 1 && t > seg.slotEnd - 0.07) {
            const exitP = clamp01((t - (seg.slotEnd - 0.07)) / 0.07);
            opacity *= (1 - exitP * 0.7);
            translateY -= exitP * 16;
          }
        }

        el.style.opacity = opacity.toFixed(3);
        el.style.transform = `translate3d(0, ${translateY.toFixed(2)}px, 0) scale(${scale.toFixed(4)})`;
      });

      // Beat 0: Hook contrast snap bar
      const hookSeg = TIMELINE[0];
      const hookP = easeOutCubic((t + 0.12) / Math.max(0.45, hookSeg.end - hookSeg.start));
      document.getElementById("hook-snap-bar").style.width = `${(200 + hookP * 440).toFixed(1)}px`;

      // Beat 1: Before vs After emphasis
      const lockSeg = TIMELINE[1];
      if (beatId === "lockin") {
        const lP = easeOutBack((t - lockSeg.start) / 0.35);
        document.getElementById("split-card-before").style.transform = `translate3d(${((1 - lP) * -28).toFixed(1)}px, 0, 0)`;
        document.getElementById("split-card-after").style.transform = `translate3d(${((1 - lP) * 28).toFixed(1)}px, 0, 0) scale(${(1 + 0.02 * lP).toFixed(4)})`;
      }

      // Beat 2: 90-Min Timeline Sprint Block
      const p1Seg = TIMELINE[2];
      const p1Local = clamp01((t - p1Seg.start) / Math.max(0.4, p1Seg.end - p1Seg.start));
      const tlPct = easeOutCubic(p1Local * 1.15) * 100;
      document.getElementById("tl-fill").style.width = `${tlPct.toFixed(1)}%`;
      [0, 33, 66, 95].forEach((thresh, nIdx) => {
        const dot = document.getElementById(`tl-node-${nIdx}`);
        const active = tlPct >= thresh;
        dot.style.borderColor = active ? (nIdx === 3 ? "#F59E0B" : "#0066FF") : "rgba(255,255,255,0.22)";
        dot.style.background = active ? (nIdx === 3 ? "#F59E0B" : "#0066FF") : "#1E1E1E";
      });

      // Beat 3: System Flow SVG
      const p2Seg = TIMELINE[3];
      const p2Local = clamp01((t - p2Seg.start) / Math.max(0.4, p2Seg.end - p2Seg.start));
      document.getElementById("flow-line-anim").setAttribute("stroke-dashoffset", (-t * 130).toFixed(2));
      const packetX = 120 + ((p2Local * 1.35) % 1) * 540;
      document.getElementById("flow-packet").setAttribute("cx", packetX.toFixed(2));

      // Beat 4: 30-Day Tracker OR Launch Checklist
      const p3Seg = TIMELINE[4];
      const p3Local = clamp01((t - p3Seg.start) / Math.max(0.4, p3Seg.end - p3Seg.start));
      if (IS_PROTOCOL) {
        const litCount = Math.round(easeOutCubic(p3Local * 1.15) * 30);
        dayCells.forEach((cell, dIdx) => {
          if (dIdx < litCount) {
            const isGoldCell = dIdx >= 20 || (dIdx + 1) % 7 === 0;
            cell.style.background = isGoldCell ? "#F59E0B" : "#0066FF";
            cell.style.borderColor = isGoldCell ? "#F59E0B" : "#38BDF8";
            cell.style.color = "#121212";
          } else {
            cell.style.background = "rgba(255,255,255,0.07)";
            cell.style.borderColor = "rgba(255,255,255,0.08)";
            cell.style.color = "rgba(255,255,255,0.35)";
          }
        });
      } else {
        checkRows.forEach((cr, cIdx) => {
          const done = p3Local >= (cIdx * 0.28 + 0.12);
          cr.box.style.background = done ? "#F59E0B" : "transparent";
          cr.box.style.borderColor = done ? "#F59E0B" : "rgba(255,255,255,0.25)";
          cr.box.textContent = done ? "✓" : "";
          cr.row.style.borderColor = done ? "rgba(245, 158, 11, 0.55)" : "rgba(255,255,255,0.09)";
          cr.label.style.color = done ? "#FFFFFF" : "#94A3B8";
        });
      }

      // Beat 5: Save / Share Takeaway Bar
      const tkSeg = TIMELINE[5];
      const tkLocal = clamp01((t - tkSeg.start) / Math.max(0.4, tkSeg.end - tkSeg.start));
      document.getElementById("takeaway-bar").style.width = `${(easeOutCubic(tkLocal * 1.4) * 100).toFixed(1)}%`;

      // Beat 6: Deliverable Fan-Out CTA
      if (beatId === "footer") {
        const fElapsed = Math.max(0, t - activeSeg.start);
        const fanTargets = [
          { x: -245, y: 20, rot: -13 },
          { x: -82, y: -12, rot: -4 },
          { x: 82, y: -12, rot: 4 },
          { x: 245, y: 20, rot: 13 },
        ];
        fanCardEls.forEach((el, idx) => {
          const trg = fanTargets[idx];
          const cp = easeOutBack((fElapsed - idx * 0.04) / 0.28);
          const bob = Math.sin(fElapsed * 3.5 + idx * 0.9) * 5;
          el.style.opacity = clamp01(cp * 1.4).toFixed(3);
          el.style.transform = `translate3d(${(trg.x * cp).toFixed(1)}px, ${(trg.y * cp + bob).toFixed(1)}px, 0) rotate(${(trg.rot * cp).toFixed(2)}deg) scale(${(0.84 + 0.16 * cp).toFixed(3)})`;
        });
        const chevBob1 = Math.sin(fElapsed * 8.5) * 6;
        const chevBob2 = Math.sin(fElapsed * 8.5 - 0.85) * 6;
        document.getElementById("chev-1").setAttribute("transform", `translate(0 ${chevBob1.toFixed(2)})`);
        document.getElementById("chev-2").setAttribute("transform", `translate(0 ${chevBob2.toFixed(2)})`);
      }

      // Captions & Equalizer
      renderCaptionChunk(activeSeg, t);

      const isSpeaking = t >= activeSeg.start && t <= activeSeg.end;
      eqBars.forEach((bar, idx) => {
        const wave = Math.abs(Math.sin(t * 11.5 + idx * 0.55) * Math.cos(t * 5.2 - idx * 0.3));
        const h = isSpeaking ? (8 + wave * 28) : (6 + Math.abs(Math.sin(t * 2.5 + idx * 0.4)) * 5);
        bar.style.height = `${h.toFixed(1)}px`;
        bar.style.opacity = isSpeaking ? "0.90" : "0.35";
      });

      // Animated Footer CTA Bar
      const isFooterBeat = beatId === "footer";
      if (isFooterBeat) {
        const fElapsed = Math.max(0, t - activeSeg.start);
        const pulse = 1.022 + 0.015 * Math.sin(fElapsed * 7.8);
        const borderGlow = 0.72 + 0.25 * Math.sin(fElapsed * 6.5);
        const shimmerCycle = (fElapsed * 1.45) % 1;
        const shimmerX = -340 + shimmerCycle * 1560;
        const arrowSlide = Math.sin(fElapsed * 8.8) * 5;

        footerEl.style.borderColor = `rgba(245, 158, 11, ${borderGlow.toFixed(3)})`;
        footerEl.style.boxShadow = "0 20px 60px rgba(0, 102, 255, 0.40), 0 0 42px rgba(245, 158, 11, 0.30)";
        footerEl.style.transform = `scale(${pulse.toFixed(4)})`;
        footerShimmer.style.transform = `translateX(${shimmerX.toFixed(1)}px) skewX(-20deg)`;
        footerTag.style.background = "rgba(245, 158, 11, 0.28)";
        footerTag.style.boxShadow = "0 0 22px rgba(245, 158, 11, 0.40)";
        footerArrowPill.style.background = "linear-gradient(135deg, #0066FF 0%, #F59E0B 100%)";
        footerArrowPill.style.transform = `scale(${(1.05 + 0.05 * Math.sin(fElapsed * 8.8)).toFixed(4)})`;
        footerArrowSvg.style.transform = `translateX(${arrowSlide.toFixed(2)}px)`;
      } else {
        const idleCycle = (t % 3.2) / 3.2;
        const idleShimmer = idleCycle < 0.35 ? (-340 + (idleCycle / 0.35) * 1560) : -340;
        const idlePulse = 1 + 0.004 * Math.sin(t * 3.2);
        const idleArrowX = Math.sin(t * 4.2) * 2.2;

        footerEl.style.borderColor = "rgba(255, 255, 255, 0.16)";
        footerEl.style.boxShadow = "0 20px 50px rgba(0, 0, 0, 0.52)";
        footerEl.style.transform = `scale(${idlePulse.toFixed(4)})`;
        footerShimmer.style.transform = `translateX(${idleShimmer.toFixed(1)}px) skewX(-20deg)`;
        footerTag.style.background = "rgba(245, 158, 11, 0.16)";
        footerTag.style.boxShadow = "none";
        footerArrowPill.style.background = "#0066FF";
        footerArrowPill.style.transform = "scale(1)";
        footerArrowSvg.style.transform = `translateX(${idleArrowX.toFixed(2)}px)`;
      }
    };

    window.seekToTime(0);
  </script>
</body>
</html>
"""


def render_modular_reel(content: dict):
    ensure_dependencies()
    normalized = _normalize_content_payload(content)

    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    frames_dir = output_dir / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(exist_ok=True)

    audio_path, timeline, total_seconds, used_voice = generate_voiceover_and_timeline(normalized, output_dir)

    render_payload = {
        "product": normalized["product"],
        "theme": normalized["theme"],
        "totalDuration": round(total_seconds, 4),
        "footerLabel": normalized["footerLabel"],
        "beforeLabel": normalized["beforeLabel"],
        "afterLabel": normalized["afterLabel"],
        "timeline": timeline,
    }
    safe_payload_json = json.dumps(render_payload).replace("</", "<\\/")

    template_path = Path(__file__).parent / "template.html"
    rendered_html = HTML_TEMPLATE.replace("__PAYLOAD_JSON__", safe_payload_json)
    template_path.write_text(rendered_html, encoding="utf-8")

    total_frames = max(1, math.ceil(total_seconds * FPS))

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page = context.new_page()

        file_url = f"file://{template_path.resolve()}"
        page.goto(file_url, wait_until="networkidle")
        page.evaluate("document.fonts.ready")

        print(f"Capturing {total_frames} deterministic motion-graphics frames ({total_seconds:.2f}s @ {FPS}fps)...")
        for frame_idx in range(total_frames):
            t = frame_idx / FPS
            page.evaluate(f"window.seekToTime({t:.6f})")
            frame_path = frames_dir / f"frame_{frame_idx:04d}.png"
            page.screenshot(path=str(frame_path), type="png")

        browser.close()

    video_only_output = output_dir / "temp_video.mp4"
    final_output = output_dir / "output-reel.mp4"
    ensure_dependencies()

    if shutil.which("ffmpeg"):
        print("Compiling frames into MP4 via FFmpeg...")
        ffmpeg_video_cmd = [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames_dir / "frame_%04d.png"),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p",
            str(video_only_output),
        ]
        subprocess.run(ffmpeg_video_cmd, check=True)

        print("Muxing voiceover audio track with video...")
        ffmpeg_mux_cmd = [
            "ffmpeg", "-y",
            "-i", str(video_only_output),
            "-i", str(audio_path),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            str(final_output),
        ]
        subprocess.run(ffmpeg_mux_cmd, check=True)

        if video_only_output.exists():
            video_only_output.unlink()

    # Write structured telemetry metadata for publish_reel.py and Insights tracking
    telemetry_metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "product": normalized["product"],
        "theme": normalized["theme"],
        "angle_id": normalized["angle_id"],
        "hook_style": normalized["hook_style"],
        "visual_metaphor_set": VISUAL_METAPHOR_SET,
        "voice": used_voice,
        "duration_sec": round(total_seconds, 2),
        "fps": FPS,
        "script": {
            "hookText": normalized["hookText"],
            "lockInText": normalized["lockInText"],
            "point1": normalized["point1"],
            "point2": normalized["point2"],
            "point3": normalized["point3"],
            "takeawayText": normalized["takeawayText"],
            "footerLabel": normalized["footerLabel"],
        },
    }
    metadata_path = output_dir / "reel_metadata.json"
    metadata_path.write_text(json.dumps(telemetry_metadata, indent=2), encoding="utf-8")

    print(
        f"[TELEMETRY] product='{telemetry_metadata['product']}' "
        f"angle_id='{telemetry_metadata['angle_id']}' "
        f"hook_style='{telemetry_metadata['hook_style']}' "
        f"voice='{used_voice}' duration={telemetry_metadata['duration_sec']}s"
    )
    print(f"Motion-graphics Reel successfully created: {final_output}")


if __name__ == "__main__":
    content_payload = generate_modular_reel_content()
    render_modular_reel(content_payload)

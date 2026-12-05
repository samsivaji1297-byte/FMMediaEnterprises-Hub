import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

import asyncio
import concurrent.futures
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


DEFAULT_TTS_VOICE = os.getenv("REEL_TTS_VOICE", "en-US-ChristopherNeural")
DEFAULT_TTS_RATE = os.getenv("REEL_TTS_RATE", "+8%")
SEGMENT_GAP_SEC = 0.22
OUTRO_PAD_SEC = 0.22
FPS = 30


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
            "product": "The Compression System",
            "focus": "Cutting weeks of overthinking into one 90-minute digital product build sprint.",
            "hook": "STOP SPENDING WEEKS PLANNING ONE DIGITAL PRODUCT",
            "point1": "COMPRESS THE BUILD INTO ONE 90-MINUTE SPRINT",
            "point2": "USE A SIMPLE OFFER STRUCTURE INSTEAD OF TINKERING",
            "point3": "SHIP A CONCRETE PRODUCT PEOPLE CAN BUY TODAY",
            "footer": "GRAB THE COMPRESSION SYSTEM IN MY BIO",
        },
        {
            "product": "The Compression System",
            "focus": "Shipping a real offer fast instead of getting stuck in endless prep and tweaks.",
            "hook": "OVERTHINKING IS KILLING YOUR DIGITAL PRODUCT",
            "point1": "CUT OUT MONTHS OF ENDLESS RESEARCH AND PREP",
            "point2": "FOLLOW ONE CLEAR STRUCTURE FROM IDEA TO OFFER",
            "point3": "FINISH AND LAUNCH IN JUST 90 MINUTES",
            "footer": "LINK IN BIO FOR THE COMPRESSION SYSTEM",
        },
        {
            "product": "The Compression System",
            "focus": "Using a clean, simple offer structure over complex funnels or huge courses.",
            "hook": "YOU DO NOT NEED A HUGE COURSE TO MAKE SALES",
            "point1": "SOLVE ONE REAL PROBLEM IN 90 MINUTES",
            "point2": "SKIP FANCY TECH AND BUILD A CLEAN OFFER",
            "point3": "PUT A REAL PRODUCT LIVE BEFORE TONIGHT",
            "footer": "GET THE COMPRESSION SYSTEM AT THE LINK IN BIO",
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "focus": "Protecting one daily 90-minute focus block and building identity through execution.",
            "hook": "STOP WAITING FOR MOTIVATION TO GET WORK DONE",
            "point1": "PROTECT ONE 90-MINUTE FOCUS BLOCK EVERY MORNING",
            "point2": "TRACK EVERY COMPLETED DAY FOR 30 DAYS STRAIGHT",
            "point3": "LET DAILY EXECUTION REWIRE YOUR IDENTITY",
            "footer": "START THE 90-MINUTE PROTOCOL IN MY BIO",
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "focus": "Tracking 30-day consistency so daily proof replaces broken habits.",
            "hook": "CONSISTENCY BREAKS WHEN YOU HAVE NO DAILY SYSTEM",
            "point1": "LOCK IN ONE DISTRACTION-FREE 90-MINUTE BLOCK",
            "point2": "LOG YOUR PROOF INSIDE THE 30-DAY TRACKER",
            "point3": "BECOME SOMEONE WHO FINISHES WHAT THEY START",
            "footer": "GET THE 30-DAY TRACKER AT THE LINK IN BIO",
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "focus": "Why one focused 90-minute block beats scattered busywork over 30 days.",
            "hook": "NINETY MINUTES A DAY BEATS TEN HOURS OF BUSYWORK",
            "point1": "PICK ONE GOAL FOR YOUR DAILY 90-MINUTE BLOCK",
            "point2": "CHECK OFF EACH DAY ON YOUR 30-DAY TRACKER",
            "point3": "BUILD REAL MOMENTUM THROUGH DAILY PROOF",
            "footer": "LINK IN BIO FOR THE 90-MINUTE PROTOCOL",
        },
    ]

    selected = random.choice(angles)

    prompt = f"""
    You are an elite short-form video scriptwriter.
    Write a tight, punchy, plain-spoken Instagram Reel script anchored around this exact product and angle:
    - Product: {selected['product']}
    - Core Angle: {selected['focus']}

    Rules:
    1. Zero jargon, zero hype, zero fluff. Short, spoken-friendly lines (5 to 10 words per field).
    2. Do not use hashtags, emojis, slashes, or markdown.
    3. Keep footerLabel frictionless and point clearly to the bio/link for {selected['product']}.

    Return ONLY valid JSON matching this exact schema (use this blueprint as your quality bar):
    {{
      "hookText": "{selected['hook']}",
      "point1": "{selected['point1']}",
      "point2": "{selected['point2']}",
      "point3": "{selected['point3']}",
      "footerLabel": "{selected['footer']}"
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
        "hookText": str(parsed.get("hookText") or selected["hook"]).strip(),
        "point1": str(parsed.get("point1") or selected["point1"]).strip(),
        "point2": str(parsed.get("point2") or selected["point2"]).strip(),
        "point3": str(parsed.get("point3") or selected["point3"]).strip(),
        "footerLabel": str(parsed.get("footerLabel") or selected["footer"]).strip(),
    }


def _sanitize_for_tts(text: str) -> str:
    cleaned = re.sub(r"[#*_`~|]+", " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "Next step."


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

    shifted_events: list[dict] = []
    for ev in raw_word_events:
        s = max(0.0, float(ev["start"]) - lead_trimmed_sec)
        e = max(s + 0.04, float(ev["end"]) - lead_trimmed_sec)
        if s < duration_sec:
            shifted_events.append({
                "word": str(ev.get("word", "")).strip(),
                "start": min(s, duration_sec - 0.04),
                "end": min(e, duration_sec),
            })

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

            # Consume remaining parts of hyphenated/compound tokens (e.g. "90-MINUTE", "30-DAY")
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

    # Enforce clean, non-overlapping contiguous active spans per spoken word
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


async def _synthesize_edge_segment_async(text: str, mp3_path: Path, voice: str, rate: str) -> list[dict]:
    kwargs = {"rate": rate}
    try:
        sig = inspect.signature(edge_tts.Communicate.__init__)
        if "boundary" in sig.parameters:
            kwargs["boundary"] = "WordBoundary"
    except Exception:
        pass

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


def generate_voiceover_and_timeline(content: dict, output_dir: Path) -> tuple[Path, list[dict], float]:
    segment_specs = [
        {"id": "hook", "badge": "// SYSTEM DIAGNOSTIC", "text": content["hookText"]},
        {"id": "point1", "badge": "01 // CORE SHIFT", "text": content["point1"]},
        {"id": "point2", "badge": "02 // EXECUTION", "text": content["point2"]},
        {"id": "point3", "badge": "03 // COMPOUNDING", "text": content["point3"]},
        {"id": "footer", "badge": "// NEXT STEP", "text": content["footerLabel"]},
    ]

    temp_audio_dir = output_dir / "audio_segments"
    if temp_audio_dir.exists():
        shutil.rmtree(temp_audio_dir)
    temp_audio_dir.mkdir(exist_ok=True)

    master_audio_path = output_dir / "voiceover.mp3"

    if edge_tts is not None and shutil.which("ffmpeg") and shutil.which("ffprobe"):
        try:
            wav_paths: list[Path] = []
            segment_meta: list[tuple[float, list[dict], float]] = []

            for idx, spec in enumerate(segment_specs):
                spoken_text = _sanitize_for_tts(spec["text"])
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
                                DEFAULT_TTS_VOICE,
                                DEFAULT_TTS_RATE,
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

            filter_complex = ";".join(filter_parts) + f";{''.join(concat_inputs)}concat=n={len(wav_paths)}:v=0:a=1[outa]"
            ffmpeg_cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "[outa]",
                "-c:a", "libmp3lame", "-b:a", "192k",
                str(master_audio_path),
            ])
            subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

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
                timeline.append({
                    "id": spec["id"],
                    "badge": spec["badge"],
                    "text": spec["text"],
                    "start": round(seg_start, 4),
                    "end": round(seg_end, 4),
                    "slotEnd": round(seg_end + pad, 4),
                    "words": words,
                })
                cursor = seg_end + pad

            total_duration = max(measured_total, cursor)
            shutil.rmtree(temp_audio_dir, ignore_errors=True)
            print(f"Generated edge-tts voiceover ({DEFAULT_TTS_VOICE}): {total_duration:.2f}s across {len(timeline)} segments.")
            return master_audio_path, timeline, total_duration

        except Exception as exc:
            print(f"[WARN] edge-tts voiceover failed ({exc}); falling back to silent anullsrc track.")

    # Safe fallback to FFmpeg anullsrc when edge-tts is unavailable or offline
    timeline = []
    cursor = 0.0
    for idx, spec in enumerate(segment_specs):
        word_count = max(1, len(spec["text"].split()))
        seg_dur = max(1.5, word_count * 0.32 + 0.35)
        pad = OUTRO_PAD_SEC if idx == len(segment_specs) - 1 else SEGMENT_GAP_SEC
        seg_start = cursor
        seg_end = seg_start + seg_dur
        words = _align_word_timings(spec["text"], seg_dur, [], 0.0)
        for w in words:
            w["start"] = round(seg_start + w["start"], 4)
            w["end"] = round(seg_start + w["end"], 4)
        timeline.append({
            "id": spec["id"],
            "badge": spec["badge"],
            "text": spec["text"],
            "start": round(seg_start, 4),
            "end": round(seg_end, 4),
            "slotEnd": round(seg_end + pad, 4),
            "words": words,
        })
        cursor = seg_end + pad

    total_duration = cursor
    _generate_silent_fallback_audio(master_audio_path, total_duration)
    probed = _probe_audio_duration(master_audio_path)
    if probed > 0:
        total_duration = max(total_duration, probed)
    shutil.rmtree(temp_audio_dir, ignore_errors=True)
    return master_audio_path, timeline, total_duration


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Programmatic Motion Reel Engine</title>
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
      will-change: transform, opacity;
    }
    .orb-blue {
      width: 760px;
      height: 760px;
      top: -140px;
      left: -160px;
      background: radial-gradient(circle, rgba(0, 102, 255, 0.34) 0%, rgba(0, 102, 255, 0) 70%);
    }
    .orb-gold {
      width: 700px;
      height: 700px;
      bottom: 80px;
      right: -180px;
      background: radial-gradient(circle, rgba(245, 158, 11, 0.24) 0%, rgba(245, 158, 11, 0) 70%);
    }

    .grid-overlay {
      position: absolute;
      inset: -120px;
      background-image:
        linear-gradient(to right, rgba(255, 255, 255, 0.035) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
      background-size: 72px 72px;
      mask-image: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.95) 25%, rgba(0, 0, 0, 0.15) 85%);
      -webkit-mask-image: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.95) 25%, rgba(0, 0, 0, 0.15) 85%);
      pointer-events: none;
      z-index: 1;
    }

    .top-hud {
      position: absolute;
      top: 108px;
      left: 72px;
      right: 72px;
      z-index: 10;
      display: flex;
      flex-direction: column;
      gap: 22px;
    }

    .hud-meta-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .hud-pill {
      display: inline-flex;
      align-items: center;
      gap: 14px;
      padding: 12px 24px;
      background: rgba(30, 30, 30, 0.92);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 999px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }

    .hud-dot {
      width: 12px;
      height: 12px;
      border-radius: 999px;
      background: #0066FF;
      box-shadow: 0 0 16px #0066FF;
    }

    .hud-badge-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0.14em;
      color: #E2E8F0;
      text-transform: uppercase;
    }

    .hud-timer {
      font-family: 'JetBrains Mono', monospace;
      font-size: 24px;
      font-weight: 700;
      color: #94A3B8;
      letter-spacing: 0.06em;
      display: flex;
      align-items: center;
      gap: 18px;
    }

    .hud-step-count {
      color: #F59E0B;
    }

    .progress-rail {
      display: flex;
      align-items: center;
      gap: 10px;
      width: 100%;
      height: 8px;
    }

    .progress-seg {
      position: relative;
      height: 100%;
      background: #1E1E1E;
      border-radius: 999px;
      overflow: hidden;
      border: 1px solid rgba(255, 255, 255, 0.07);
    }

    .progress-fill {
      position: absolute;
      top: 0;
      left: 0;
      bottom: 0;
      width: 0%;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
      border-radius: 999px;
    }

    .stage {
      position: absolute;
      top: 280px;
      left: 72px;
      right: 72px;
      bottom: 350px;
      z-index: 6;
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

    .word-span {
      display: inline-block;
      margin-right: 0.22em;
      padding: 2px 8px;
      border-radius: 12px;
      color: rgba(248, 250, 252, 0.50);
      transform-origin: center bottom;
      will-change: transform, color, background-color;
    }

    .word-span.spoken {
      color: #F8FAFC;
    }

    .word-span.active-blue {
      color: #FFFFFF;
      background: rgba(0, 102, 255, 0.34);
      box-shadow: inset 0 -4px 0 #0066FF, 0 8px 24px rgba(0, 102, 255, 0.28);
    }

    .word-span.active-gold {
      color: #FFFFFF;
      background: rgba(245, 158, 11, 0.30);
      box-shadow: inset 0 -4px 0 #F59E0B, 0 8px 24px rgba(245, 158, 11, 0.26);
    }

    .hook-wrap {
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 42px;
    }

    .hook-gauge-card {
      position: relative;
      width: 300px;
      height: 300px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: radial-gradient(circle, rgba(30, 30, 30, 0.95) 55%, rgba(18, 18, 18, 0.4) 100%);
      border-radius: 999px;
      border: 1px solid rgba(255, 255, 255, 0.09);
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55), 0 0 60px rgba(0, 102, 255, 0.14);
    }

    .hook-gauge-center {
      position: absolute;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 4px;
    }

    .hook-gauge-num {
      font-family: 'JetBrains Mono', monospace;
      font-size: 62px;
      font-weight: 700;
      color: #F59E0B;
      letter-spacing: -0.04em;
    }

    .hook-gauge-sub {
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0.16em;
      color: #94A3B8;
      text-transform: uppercase;
    }

    .hook-headline {
      font-size: 76px;
      font-weight: 900;
      line-height: 1.1;
      letter-spacing: -0.035em;
      text-transform: uppercase;
      max-width: 920px;
    }

    .accent-divider {
      height: 6px;
      border-radius: 999px;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
      box-shadow: 0 0 24px rgba(0, 102, 255, 0.45);
    }

    .motion-card {
      position: relative;
      background: linear-gradient(165deg, #1E1E1E 0%, #171717 100%);
      border: 1px solid rgba(255, 255, 255, 0.11);
      border-radius: 36px;
      padding: 62px 54px;
      box-shadow: 0 32px 80px rgba(0, 0, 0, 0.58), inset 0 1px 0 rgba(255, 255, 255, 0.08);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      gap: 34px;
    }

    .card-left-rail {
      position: absolute;
      top: 36px;
      bottom: 36px;
      left: 0;
      width: 8px;
      border-radius: 0 8px 8px 0;
      background: #0066FF;
      box-shadow: 0 0 28px rgba(0, 102, 255, 0.65);
    }

    .card-left-rail.gold {
      background: #F59E0B;
      box-shadow: 0 0 28px rgba(245, 158, 11, 0.65);
    }

    .card-watermark {
      position: absolute;
      top: 12px;
      right: 40px;
      font-size: 168px;
      font-weight: 900;
      line-height: 1;
      letter-spacing: -0.06em;
      color: rgba(0, 102, 255, 0.10);
      pointer-events: none;
    }

    .card-watermark.gold {
      color: rgba(245, 158, 11, 0.11);
    }

    .card-kicker {
      display: inline-flex;
      align-items: center;
      gap: 14px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.18em;
      color: #0066FF;
      text-transform: uppercase;
    }

    .card-kicker.gold {
      color: #F59E0B;
    }

    .card-headline {
      font-size: 66px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      text-transform: uppercase;
    }

    .card-svg-box {
      width: 100%;
      background: rgba(18, 18, 18, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 24px;
      padding: 26px 30px;
    }

    .cta-spotlight-card {
      background: linear-gradient(155deg, rgba(0, 102, 255, 0.18) 0%, #1E1E1E 48%, rgba(245, 158, 11, 0.16) 100%);
      border: 1px solid rgba(245, 158, 11, 0.42);
      border-radius: 36px;
      padding: 66px 54px;
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 32px;
      box-shadow: 0 32px 90px rgba(0, 0, 0, 0.62), 0 0 70px rgba(0, 102, 255, 0.18);
    }

    .cta-headline {
      font-size: 68px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      text-transform: uppercase;
    }

    .voice-eq {
      position: absolute;
      bottom: 262px;
      left: 72px;
      right: 72px;
      height: 54px;
      z-index: 8;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
    }

    .eq-bar {
      width: 9px;
      height: 10px;
      border-radius: 999px;
      background: linear-gradient(180deg, #F59E0B 0%, #0066FF 100%);
      opacity: 0.75;
    }

    footer#reel-footer {
      position: absolute;
      bottom: 112px;
      left: 72px;
      right: 72px;
      height: 110px;
      z-index: 12;
      background: #1E1E1E;
      border: 1.5px solid rgba(255, 255, 255, 0.16);
      border-radius: 26px;
      padding: 0 32px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.52);
      overflow: hidden;
      will-change: transform, border-color, box-shadow;
    }

    .footer-shimmer {
      position: absolute;
      top: 0;
      bottom: 0;
      width: 260px;
      background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.18) 50%, transparent 100%);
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
      font-size: 25px;
      font-weight: 800;
      letter-spacing: 0.03em;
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
      will-change: transform, background-color, box-shadow;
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
          <div class="hud-badge-text" id="hud-badge">// SYSTEM DIAGNOSTIC</div>
        </div>
        <div class="hud-timer">
          <span class="hud-step-count" id="hud-step">01 / 05</span>
          <span id="hud-clock">00:00.0</span>
        </div>
      </div>
      <div class="progress-rail" id="progress-rail"></div>
    </header>

    <main class="stage">
      <!-- BEAT 0: HOOK -->
      <section class="beat-scene" id="beat-hook">
        <div class="hook-wrap">
          <div class="hook-gauge-card">
            <svg width="276" height="276" viewBox="0 0 286 286">
              <defs>
                <linearGradient id="hookGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stop-color="#0066FF" />
                  <stop offset="100%" stop-color="#F59E0B" />
                </linearGradient>
              </defs>
              <circle cx="143" cy="143" r="126" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="10" />
              <circle id="hook-outer-ring" cx="143" cy="143" r="136" fill="none" stroke="rgba(0,102,255,0.45)" stroke-width="2" stroke-dasharray="10 14" />
              <circle id="hook-arc" cx="143" cy="143" r="126" fill="none" stroke="url(#hookGrad)" stroke-width="12" stroke-linecap="round"
                stroke-dasharray="791.68" stroke-dashoffset="791.68" transform="rotate(-90 143 143)" />
            </svg>
            <div class="hook-gauge-center">
              <div class="hook-gauge-num" id="hook-metric-num">90M</div>
              <div class="hook-gauge-sub">EXECUTION</div>
            </div>
          </div>

          <div class="hook-headline" id="words-hook"></div>
          <div class="accent-divider" id="hook-divider" style="width: 140px;"></div>
        </div>
      </section>

      <!-- BEAT 1: POINT 1 -->
      <section class="beat-scene" id="beat-point1">
        <div class="motion-card">
          <div class="card-left-rail"></div>
          <div class="card-watermark">01</div>
          <div class="card-kicker">PILLAR 01 // CORE SHIFT</div>
          <div class="card-headline" id="words-point1"></div>
          <div class="accent-divider" id="p1-divider" style="width: 100%;"></div>
          <div class="card-svg-box">
            <svg width="100%" height="128" viewBox="0 0 780 128">
              <line x1="120" y1="64" x2="390" y2="64" stroke="rgba(255,255,255,0.12)" stroke-width="4" stroke-linecap="round" />
              <line x1="390" y1="64" x2="660" y2="64" stroke="rgba(255,255,255,0.12)" stroke-width="4" stroke-linecap="round" />
              <line id="p1-flow-line" x1="120" y1="64" x2="660" y2="64" stroke="#0066FF" stroke-width="4" stroke-dasharray="14 14" stroke-linecap="round" />
              <circle cx="120" cy="64" r="24" fill="#1E1E1E" stroke="#0066FF" stroke-width="4" />
              <circle id="p1-pulse-1" cx="120" cy="64" r="32" fill="none" stroke="#0066FF" stroke-width="2" opacity="0.5" />
              <circle cx="390" cy="64" r="24" fill="#1E1E1E" stroke="#F59E0B" stroke-width="4" />
              <circle cx="660" cy="64" r="24" fill="#1E1E1E" stroke="#38BDF8" stroke-width="4" />
              <circle id="p1-packet" cx="120" cy="64" r="9" fill="#F59E0B" />
              <text x="120" y="116" text-anchor="middle" fill="#94A3B8" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700">START</text>
              <text x="390" y="116" text-anchor="middle" fill="#F59E0B" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700">90M FOCUS</text>
              <text x="660" y="116" text-anchor="middle" fill="#38BDF8" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700">SHIPPED</text>
            </svg>
          </div>
        </div>
      </section>

      <!-- BEAT 2: POINT 2 -->
      <section class="beat-scene" id="beat-point2">
        <div class="motion-card">
          <div class="card-left-rail"></div>
          <div class="card-watermark">02</div>
          <div class="card-kicker">PILLAR 02 // EXECUTION</div>
          <div class="card-headline" id="words-point2"></div>
          <div class="accent-divider" id="p2-divider" style="width: 100%;"></div>
          <div class="card-svg-box">
            <svg width="100%" height="168" viewBox="0 0 780 168">
              <defs>
                <linearGradient id="barBlue" x1="0%" y1="100%" x2="0%" y2="0%">
                  <stop offset="0%" stop-color="#0066FF" />
                  <stop offset="100%" stop-color="#38BDF8" />
                </linearGradient>
                <linearGradient id="barGold" x1="0%" y1="100%" x2="0%" y2="0%">
                  <stop offset="0%" stop-color="#0066FF" />
                  <stop offset="100%" stop-color="#F59E0B" />
                </linearGradient>
              </defs>
              <line x1="40" y1="136" x2="740" y2="136" stroke="rgba(255,255,255,0.12)" stroke-width="2" />
              <rect id="p2-bar-1" x="85" y="136" width="90" height="0" rx="12" fill="rgba(255,255,255,0.16)" />
              <rect id="p2-bar-2" x="235" y="136" width="90" height="0" rx="12" fill="url(#barBlue)" />
              <rect id="p2-bar-3" x="385" y="136" width="90" height="0" rx="12" fill="url(#barBlue)" />
              <rect id="p2-bar-4" x="535" y="136" width="90" height="0" rx="12" fill="url(#barGold)" />
              <text id="p2-metric-label" x="670" y="76" fill="#F59E0B" font-family="JetBrains Mono, monospace" font-size="36" font-weight="700">10X</text>
              <text x="670" y="108" fill="#94A3B8" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700">PROOF</text>
            </svg>
          </div>
        </div>
      </section>

      <!-- BEAT 3: POINT 3 -->
      <section class="beat-scene" id="beat-point3">
        <div class="motion-card">
          <div class="card-left-rail gold"></div>
          <div class="card-watermark gold">03</div>
          <div class="card-kicker gold">PILLAR 03 // COMPOUNDING</div>
          <div class="card-headline" id="words-point3"></div>
          <div class="accent-divider" id="p3-divider" style="width: 100%;"></div>
          <div class="card-svg-box">
            <svg width="100%" height="154" viewBox="0 0 780 154">
              <defs>
                <linearGradient id="sparkGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stop-color="#0066FF" />
                  <stop offset="100%" stop-color="#F59E0B" />
                </linearGradient>
              </defs>
              <path d="M 48 124 C 190 120, 260 92, 390 74 C 520 56, 610 26, 732 22"
                fill="none" stroke="rgba(255,255,255,0.10)" stroke-width="5" stroke-linecap="round" />
              <path id="p3-spark-path" d="M 48 124 C 190 120, 260 92, 390 74 C 520 56, 610 26, 732 22"
                fill="none" stroke="url(#sparkGrad)" stroke-width="6" stroke-linecap="round"
                stroke-dasharray="720" stroke-dashoffset="720" />
              <circle cx="48" cy="124" r="10" fill="#0066FF" />
              <circle cx="390" cy="74" r="10" fill="#38BDF8" />
              <circle id="p3-end-dot" cx="732" cy="22" r="13" fill="#F59E0B" />
              <circle id="p3-end-halo" cx="732" cy="22" r="24" fill="none" stroke="#F59E0B" stroke-width="2" opacity="0.55" />
            </svg>
          </div>
        </div>
      </section>

      <!-- BEAT 4: CTA SPOTLIGHT -->
      <section class="beat-scene" id="beat-footer">
        <div class="cta-spotlight-card" id="cta-spotlight-card">
          <div class="card-kicker gold">LINK IN BIO // NEXT STEP</div>
          <div class="cta-headline" id="words-footer"></div>
          <div class="accent-divider" style="width: 260px;"></div>
          <svg id="cta-chevrons" width="120" height="84" viewBox="0 0 120 84">
            <path id="chev-1" d="M 30 14 L 60 38 L 90 14" fill="none" stroke="#0066FF" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
            <path id="chev-2" d="M 30 42 L 60 66 L 90 42" fill="none" stroke="#F59E0B" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </div>
      </section>
    </main>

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

    const clamp01 = (v) => Math.max(0, Math.min(1, v));
    const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
    const easeOutBack = (x) => {
      const t = clamp01(x) - 1;
      const c1 = 1.70158;
      const c3 = c1 + 1;
      return 1 + c3 * t * t * t + c1 * t * t;
    };

    const progressRailEl = document.getElementById("progress-rail");
    const segFillEls = [];
    TIMELINE.forEach((seg) => {
      const weight = Math.max(0.2, (seg.slotEnd - seg.start));
      const segWrap = document.createElement("div");
      segWrap.className = "progress-seg";
      segWrap.style.flex = String(weight);
      const fill = document.createElement("div");
      fill.className = "progress-fill";
      segWrap.appendChild(fill);
      progressRailEl.appendChild(segWrap);
      segFillEls.push({ seg, fill });
    });

    const wordDomMap = {};
    TIMELINE.forEach((seg) => {
      const container = document.getElementById(`words-${seg.id}`);
      const spans = [];
      if (container) {
        (seg.words || []).forEach((w) => {
          const sp = document.createElement("span");
          sp.className = "word-span";
          sp.textContent = w.word;
          container.appendChild(sp);
          spans.push({ el: sp, data: w });
        });
      }
      wordDomMap[seg.id] = spans;
    });

    const eqContainer = document.getElementById("voice-eq");
    const eqBars = [];
    for (let i = 0; i < 28; i++) {
      const bar = document.createElement("div");
      bar.className = "eq-bar";
      eqContainer.appendChild(bar);
      eqBars.push(bar);
    }

    document.getElementById("footer-static-label").textContent = PAYLOAD.footerLabel || "";

    const orbBlue = document.getElementById("orb-blue");
    const orbGold = document.getElementById("orb-gold");
    const gridOverlay = document.getElementById("grid-overlay");
    const hudBadge = document.getElementById("hud-badge");
    const hudDot = document.getElementById("hud-dot");
    const hudStep = document.getElementById("hud-step");
    const hudClock = document.getElementById("hud-clock");
    const footerEl = document.getElementById("reel-footer");
    const footerShimmer = document.getElementById("footer-shimmer");
    const footerTag = document.getElementById("footer-tag");
    const footerArrowPill = document.getElementById("footer-arrow-pill");
    const footerArrowSvg = document.getElementById("footer-arrow-svg");

    function updateWordHighlights(seg, t, isGoldTheme) {
      const spans = wordDomMap[seg.id] || [];
      const activeClass = isGoldTheme ? "active-gold" : "active-blue";
      spans.forEach(({ el, data }, idx) => {
        const isCurrent = t >= data.start && t < data.end;
        const isSpoken = t >= data.end;
        const enterLocal = clamp01((t - seg.start + 0.14 - idx * 0.025) / 0.18);
        const popY = (1 - easeOutCubic(enterLocal)) * 14;

        el.classList.remove("active-blue", "active-gold", "spoken");
        if (isCurrent) {
          el.classList.add(activeClass);
          el.style.transform = `translate3d(0, ${popY.toFixed(2)}px, 0) scale(1.04)`;
        } else if (isSpoken) {
          el.classList.add("spoken");
          el.style.transform = `translate3d(0, ${popY.toFixed(2)}px, 0) scale(1)`;
        } else {
          el.style.transform = `translate3d(0, ${popY.toFixed(2)}px, 0) scale(1)`;
        }
      });
    }

    window.seekToTime = function seekToTime(rawTime) {
      const t = Math.max(0, Math.min(TOTAL_DURATION, Number(rawTime) || 0));

      // 1. Background drift (immediate motion from frame 0)
      orbBlue.style.transform = `translate3d(${(Math.sin(t * 0.75) * 44).toFixed(2)}px, ${(Math.cos(t * 0.6) * 38).toFixed(2)}px, 0)`;
      orbGold.style.transform = `translate3d(${(Math.cos(t * 0.7) * -42).toFixed(2)}px, ${(Math.sin(t * 0.55) * 36).toFixed(2)}px, 0)`;
      const gridY = -((t * 34) % 72);
      gridOverlay.style.transform = `translate3d(0, ${gridY.toFixed(2)}px, 0)`;

      // 2. Active segment resolution
      let activeIdx = 0;
      for (let i = 0; i < TIMELINE.length; i++) {
        if (t >= TIMELINE[i].start) {
          activeIdx = i;
        }
      }
      const activeSeg = TIMELINE[activeIdx];
      const isGold = activeSeg.id === "hook" || activeSeg.id === "point3" || activeSeg.id === "footer";

      // 3. Top HUD & segmented progress bar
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

      // 4. Snappy beat transitions with zero dead gaps
      TIMELINE.forEach((seg, idx) => {
        const sceneEl = document.getElementById(`beat-${seg.id}`);
        if (!sceneEl) return;

        let opacity = 0;
        let translateY = 0;
        let scale = 1;

        if (idx === activeIdx) {
          const enterBase = idx === 0 ? (t + 0.14) / 0.26 : (t - seg.start + 0.04) / 0.22;
          const enterP = easeOutBack(enterBase);
          opacity = idx === 0 ? Math.max(0.90, clamp01(enterBase * 1.5)) : clamp01(enterBase * 1.8);
          translateY = (1 - enterP) * 38;
          scale = 0.965 + 0.035 * enterP;

          if (idx < TIMELINE.length - 1 && t > seg.slotEnd - 0.11) {
            const exitP = clamp01((t - (seg.slotEnd - 0.11)) / 0.11);
            opacity *= (1 - exitP);
            translateY -= exitP * 22;
          }
        }

        sceneEl.style.opacity = opacity.toFixed(3);
        sceneEl.style.transform = `translate3d(0, ${translateY.toFixed(2)}px, 0) scale(${scale.toFixed(4)})`;

        if (opacity > 0.01) {
          updateWordHighlights(seg, t, seg.id === "hook" || seg.id === "point3" || seg.id === "footer");
        }
      });

      // 5. Beat-specific SVG motion graphics
      const hookSeg = TIMELINE[0];
      const hookLocal = clamp01((t - hookSeg.start + 0.20) / Math.max(0.45, hookSeg.end - hookSeg.start));
      const hookArcVal = easeOutCubic(hookLocal) * 0.90;
      const circumference = 791.68;
      document.getElementById("hook-arc").setAttribute("stroke-dashoffset", (circumference * (1 - hookArcVal)).toFixed(2));
      document.getElementById("hook-outer-ring").setAttribute("transform", `rotate(${(t * 32).toFixed(2)} 143 143)`);
      document.getElementById("hook-metric-num").textContent = `${Math.round(hookArcVal * 100)}M`;
      document.getElementById("hook-divider").style.width = `${(140 + easeOutCubic(hookLocal) * 320).toFixed(1)}px`;

      const p1Seg = TIMELINE[1];
      const p1Local = clamp01((t - p1Seg.start) / Math.max(0.45, p1Seg.end - p1Seg.start));
      document.getElementById("p1-flow-line").setAttribute("stroke-dashoffset", (-t * 120).toFixed(2));
      const packetX = 120 + ((p1Local * 1.45) % 1) * 540;
      document.getElementById("p1-packet").setAttribute("cx", packetX.toFixed(2));
      const p1PulseR = 26 + ((t * 1.6) % 1) * 16;
      document.getElementById("p1-pulse-1").setAttribute("r", p1PulseR.toFixed(2));
      document.getElementById("p1-pulse-1").setAttribute("opacity", (1 - ((t * 1.6) % 1)).toFixed(2));
      document.getElementById("p1-divider").style.width = `${(easeOutCubic(p1Local * 1.8) * 100).toFixed(1)}%`;

      const p2Seg = TIMELINE[2];
      const p2Local = clamp01((t - p2Seg.start) / Math.max(0.45, p2Seg.end - p2Seg.start));
      const barTargets = [
        { id: "p2-bar-1", h: 36, delay: 0.0 },
        { id: "p2-bar-2", h: 64, delay: 0.08 },
        { id: "p2-bar-3", h: 92, delay: 0.16 },
        { id: "p2-bar-4", h: 122, delay: 0.24 },
      ];
      barTargets.forEach((b) => {
        const bp = easeOutBack((p2Local - b.delay) / 0.50);
        const h = Math.max(0, b.h * bp);
        const el = document.getElementById(b.id);
        el.setAttribute("height", h.toFixed(2));
        el.setAttribute("y", (136 - h).toFixed(2));
      });
      const scaleMult = Math.max(1, Math.round(1 + easeOutCubic(p2Local) * 9));
      document.getElementById("p2-metric-label").textContent = `${scaleMult}X`;
      document.getElementById("p2-divider").style.width = `${(easeOutCubic(p2Local * 1.8) * 100).toFixed(1)}%`;

      const p3Seg = TIMELINE[3];
      const p3Local = clamp01((t - p3Seg.start) / Math.max(0.45, p3Seg.end - p3Seg.start));
      const sparkP = easeOutCubic(p3Local * 1.25);
      document.getElementById("p3-spark-path").setAttribute("stroke-dashoffset", (720 * (1 - sparkP)).toFixed(2));
      const haloR = 16 + ((t * 1.8) % 1) * 18;
      document.getElementById("p3-end-halo").setAttribute("r", haloR.toFixed(2));
      document.getElementById("p3-end-halo").setAttribute("opacity", (1 - ((t * 1.8) % 1)).toFixed(2));
      document.getElementById("p3-divider").style.width = `${(easeOutCubic(p3Local * 1.8) * 100).toFixed(1)}%`;

      // Closing CTA chevrons bounce cleanly into the footer
      const chevBob1 = Math.sin(t * 8.0) * 6;
      const chevBob2 = Math.sin(t * 8.0 - 0.85) * 6;
      document.getElementById("chev-1").setAttribute("transform", `translate(0 ${chevBob1.toFixed(2)})`);
      document.getElementById("chev-2").setAttribute("transform", `translate(0 ${chevBob2.toFixed(2)})`);

      // 6. Voice Equalizer Strip
      const isSpeaking = t >= activeSeg.start && t <= activeSeg.end;
      eqBars.forEach((bar, idx) => {
        const wave = Math.abs(Math.sin(t * 11.5 + idx * 0.55) * Math.cos(t * 5.2 - idx * 0.3));
        const h = isSpeaking ? (10 + wave * 38) : (8 + Math.abs(Math.sin(t * 2.5 + idx * 0.4)) * 6);
        bar.style.height = `${h.toFixed(1)}px`;
        bar.style.opacity = isSpeaking ? "0.92" : "0.35";
      });

      // 7. Deterministic Footer CTA Motion (subtle baseline + heightened closing beat)
      const isFooterBeat = activeSeg.id === "footer";
      if (isFooterBeat) {
        const fElapsed = Math.max(0, t - activeSeg.start);
        const fSpan = Math.max(0.4, activeSeg.slotEnd - activeSeg.start);
        const fLocal = clamp01(fElapsed / fSpan);
        const pulse = 1.022 + 0.014 * Math.sin(fElapsed * 7.5);
        const borderGlow = 0.72 + 0.25 * Math.sin(fElapsed * 6.5);
        const shimmerCycle = (fElapsed * 1.35) % 1;
        const shimmerX = -340 + shimmerCycle * 1560;
        const arrowSlide = Math.sin(fElapsed * 8.5) * 4.5;

        footerEl.style.borderColor = `rgba(245, 158, 11, ${borderGlow.toFixed(3)})`;
        footerEl.style.boxShadow = "0 20px 60px rgba(0, 102, 255, 0.38), 0 0 42px rgba(245, 158, 11, 0.28)";
        footerEl.style.transform = `scale(${pulse.toFixed(4)})`;
        footerShimmer.style.transform = `translateX(${shimmerX.toFixed(1)}px) skewX(-20deg)`;
        footerTag.style.background = "rgba(245, 158, 11, 0.26)";
        footerTag.style.boxShadow = "0 0 20px rgba(245, 158, 11, 0.35)";
        footerArrowPill.style.background = "linear-gradient(135deg, #0066FF 0%, #F59E0B 100%)";
        footerArrowPill.style.transform = `scale(${(1.04 + 0.05 * Math.sin(fElapsed * 8.5)).toFixed(4)})`;
        footerArrowSvg.style.transform = `translateX(${arrowSlide.toFixed(2)}px)`;

        const spotScale = 1 + 0.010 * Math.sin(fLocal * Math.PI);
        document.getElementById("cta-spotlight-card").style.transform = `scale(${spotScale.toFixed(4)})`;
      } else {
        const idleCycle = (t % 3.4) / 3.4;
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
        document.getElementById("cta-spotlight-card").style.transform = "scale(1)";
      }
    };

    window.seekToTime(0);
  </script>
</body>
</html>
"""


def render_modular_reel(content: dict):
    ensure_dependencies()
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    frames_dir = output_dir / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(exist_ok=True)

    audio_path, timeline, total_seconds = generate_voiceover_and_timeline(content, output_dir)

    render_payload = {
        "totalDuration": round(total_seconds, 4),
        "footerLabel": content["footerLabel"],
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

        print(f"Motion-graphics Reel successfully created: {final_output}")


if __name__ == "__main__":
    content_payload = generate_modular_reel_content()
    render_modular_reel(content_payload)

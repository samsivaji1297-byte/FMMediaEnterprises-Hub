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
DEFAULT_TTS_RATE = os.getenv("REEL_TTS_RATE", "+9%")
SEGMENT_GAP_SEC = 0.16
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
            "theme": "compression",
            "focus": "Cutting weeks of overthinking into one 90-minute digital product build sprint.",
            "hook": "STOP SPENDING WEEKS PLANNING ONE DIGITAL PRODUCT",
            "lockin": "MOST CREATORS STALL BECAUSE THEY BUILD TOO BIG BEFORE TESTING.",
            "point1": "COMPRESS THE BUILD INTO ONE 90-MINUTE SPRINT",
            "point2": "USE A SIMPLE OFFER STRUCTURE INSTEAD OF TINKERING",
            "point3": "SHIP A CONCRETE PRODUCT PEOPLE CAN BUY TODAY",
            "proof": "THIS SIMPLE STRUCTURE WORKS FOR ANY SKILL AND TURNS IDEAS INTO LIVE OFFERS FAST.",
            "footer": "GRAB THE COMPRESSION SYSTEM IN MY BIO",
            "leftPills": ["90-MIN SPRINT", "ZERO TINKERING"],
            "rightPills": ["CLEAR OFFER", "FAST LAUNCH", "REAL SALES"],
        },
        {
            "product": "The Compression System",
            "theme": "compression",
            "focus": "Shipping a real offer fast instead of getting stuck in endless prep and tweaks.",
            "hook": "OVERTHINKING IS KILLING YOUR DIGITAL PRODUCT",
            "lockin": "YOU DO NOT NEED ANOTHER MONTH OF RESEARCH TO START SELLING.",
            "point1": "CUT OUT MONTHS OF ENDLESS RESEARCH AND PREP",
            "point2": "FOLLOW ONE CLEAR STRUCTURE FROM IDEA TO OFFER",
            "point3": "FINISH AND LAUNCH IN JUST 90 MINUTES",
            "proof": "ONE FOCUSED SPRINT REPLACES WEEKS OF DOUBT WITH A REAL ASSET ONLINE.",
            "footer": "LINK IN BIO FOR THE COMPRESSION SYSTEM",
            "leftPills": ["NO OVERTHINKING", "ONE CLEAN FLOW"],
            "rightPills": ["BUILT FAST", "READY TO SELL", "ZERO BLOAT"],
        },
        {
            "product": "The Compression System",
            "theme": "compression",
            "focus": "Using a clean, simple offer structure over complex funnels or huge courses.",
            "hook": "YOU DO NOT NEED A HUGE COURSE TO MAKE SALES",
            "lockin": "PEOPLE BUY CLEAR SOLUTIONS TO ONE PROBLEM, NOT HOURS OF FLUFF.",
            "point1": "SOLVE ONE REAL PROBLEM IN 90 MINUTES",
            "point2": "SKIP FANCY TECH AND BUILD A CLEAN OFFER",
            "point3": "PUT A REAL PRODUCT LIVE BEFORE TONIGHT",
            "proof": "SIMPLE OFFERS LAUNCH FASTER, CONVERT CLEANER, AND BUILD REAL MOMENTUM.",
            "footer": "GET THE COMPRESSION SYSTEM AT THE LINK IN BIO",
            "leftPills": ["ONE PROBLEM", "CLEAN OFFER"],
            "rightPills": ["NO FUNNEL MAZE", "SHIPPED TODAY", "BUYER READY"],
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Protecting one daily 90-minute focus block and building identity through execution.",
            "hook": "STOP WAITING FOR MOTIVATION TO GET WORK DONE",
            "lockin": "MOTIVATION FADES FAST, SO HIGH PERFORMERS RELY ON ONE DAILY BLOCK.",
            "point1": "PROTECT ONE 90-MINUTE FOCUS BLOCK EVERY MORNING",
            "point2": "TRACK EVERY COMPLETED DAY FOR 30 DAYS STRAIGHT",
            "point3": "LET DAILY EXECUTION REWIRE YOUR IDENTITY",
            "proof": "IT WORKS FOR ANY GOAL AND BUILDS FOCUS, PROOF, AND REAL DISCIPLINE.",
            "footer": "START THE 90-MINUTE PROTOCOL IN MY BIO",
            "leftPills": ["1 DAILY BLOCK", "30-DAY PROOF"],
            "rightPills": ["DEEP FOCUS", "STREAK BUILT", "NEW IDENTITY"],
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Tracking 30-day consistency so daily proof replaces broken habits.",
            "hook": "CONSISTENCY BREAKS WHEN YOU HAVE NO DAILY SYSTEM",
            "lockin": "WHEN EVERY DAY LOOKS RANDOM, YOUR BRAIN DEFAULTS BACK TO DISTRACTION.",
            "point1": "LOCK IN ONE DISTRACTION-FREE 90-MINUTE BLOCK",
            "point2": "LOG YOUR PROOF INSIDE THE 30-DAY TRACKER",
            "point3": "BECOME SOMEONE WHO FINISHES WHAT THEY START",
            "proof": "THIRTY VISIBLE CHECKMARKS TURN EFFORT INTO AN UNBREAKABLE DAILY HABIT.",
            "footer": "GET THE 30-DAY TRACKER AT THE LINK IN BIO",
            "leftPills": ["ZERO GUESSWORK", "DAILY CHECK-IN"],
            "rightPills": ["CLEAR HABIT", "VISIBLE PROOF", "REAL FOLLOW-THROUGH"],
        },
        {
            "product": "The 90-Minute Protocol: 30-Day Identity Tracker",
            "theme": "protocol",
            "focus": "Why one focused 90-minute block beats scattered busywork over 30 days.",
            "hook": "NINETY MINUTES A DAY BEATS TEN HOURS OF BUSYWORK",
            "lockin": "MOST PEOPLE STAY BUSY ALL DAY WITHOUT MOVING THEIR MAIN GOAL.",
            "point1": "PICK ONE GOAL FOR YOUR DAILY 90-MINUTE BLOCK",
            "point2": "CHECK OFF EACH DAY ON YOUR 30-DAY TRACKER",
            "point3": "BUILD REAL MOMENTUM THROUGH DAILY PROOF",
            "proof": "ONE PROTECTED BLOCK EACH DAY COMPOUNDS INTO UNDENIABLE RESULTS IN 30 DAYS.",
            "footer": "LINK IN BIO FOR THE 90-MINUTE PROTOCOL",
            "leftPills": ["ONE MAIN GOAL", "90 MIN DAILY"],
            "rightPills": ["LESS BUSYWORK", "HIGH OUTPUT", "30-DAY STREAK"],
        },
    ]

    selected = random.choice(angles)

    prompt = f"""
    You are an elite short-form video scriptwriter using a high-retention script format:
    1. hookText: Pattern-interrupt hook (5-9 words).
    2. lockInText: Underrated 1-sentence lock-in right after the hook explaining why it matters (9-13 words).
    3. point1: Step 1 (5-9 words).
    4. point2: Step 2 (5-9 words).
    5. point3: Step 3 (5-9 words).
    6. proofText: Short payoff sentence explaining why this works reliably (9-13 words).
    7. footerLabel: Frictionless bio/link CTA for {selected['product']} (5-8 words).

    Product & Angle:
    - Product: {selected['product']}
    - Focus: {selected['focus']}

    Rules:
    - Plain-spoken, zero jargon, zero hype, zero hashtags, emojis, slashes, or markdown.
    - Return ONLY valid JSON matching this exact schema:
    {{
      "hookText": "{selected['hook']}",
      "lockInText": "{selected['lockin']}",
      "point1": "{selected['point1']}",
      "point2": "{selected['point2']}",
      "point3": "{selected['point3']}",
      "proofText": "{selected['proof']}",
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
        "product": selected["product"],
        "theme": selected["theme"],
        "hookText": str(parsed.get("hookText") or selected["hook"]).strip(),
        "lockInText": str(parsed.get("lockInText") or selected["lockin"]).strip(),
        "point1": str(parsed.get("point1") or selected["point1"]).strip(),
        "point2": str(parsed.get("point2") or selected["point2"]).strip(),
        "point3": str(parsed.get("point3") or selected["point3"]).strip(),
        "proofText": str(parsed.get("proofText") or selected["proof"]).strip(),
        "footerLabel": str(parsed.get("footerLabel") or selected["footer"]).strip(),
        "leftPills": selected["leftPills"],
        "rightPills": selected["rightPills"],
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

    default_lockin = (
        "MOTIVATION FADES FAST, SO ONE PROTECTED 90-MINUTE BLOCK MAKES CONSISTENCY AUTOMATIC."
        if is_protocol
        else "MOST CREATORS STALL FOR WEEKS BECAUSE THEY OVERBUILD INSTEAD OF SHIPPING FAST."
    )
    default_proof = (
        "ONE DAILY EXECUTION BLOCK COMPOUNDS INTO UNDENIABLE IDENTITY PROOF IN 30 DAYS."
        if is_protocol
        else "THIS SIMPLE 90-MINUTE STRUCTURE TURNS OVERTHINKING INTO A REAL PRODUCT TODAY."
    )

    return {
        "product": str(content.get("product") or default_product).strip(),
        "theme": str(content.get("theme") or default_theme).strip(),
        "hookText": str(content.get("hookText") or "STOP WASTING WEEKS ON WHAT TAKES 90 MINUTES").strip(),
        "lockInText": str(content.get("lockInText") or default_lockin).strip(),
        "point1": str(content.get("point1") or "LOCK IN ONE 90-MINUTE SPRINT").strip(),
        "point2": str(content.get("point2") or "FOLLOW ONE SIMPLE STRUCTURE").strip(),
        "point3": str(content.get("point3") or "SHIP CONCRETE PROOF TODAY").strip(),
        "proofText": str(content.get("proofText") or default_proof).strip(),
        "footerLabel": str(content.get("footerLabel") or f"GET {default_product.upper()} IN MY BIO").strip(),
        "leftPills": content.get("leftPills") or (
            ["1 DAILY BLOCK", "30-DAY PROOF"] if is_protocol else ["90-MIN SPRINT", "ZERO TINKERING"]
        ),
        "rightPills": content.get("rightPills") or (
            ["DEEP FOCUS", "STREAK BUILT", "NEW IDENTITY"] if is_protocol else ["CLEAR OFFER", "FAST LAUNCH", "REAL SALES"]
        ),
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
    """Group spoken words into crisp 1-3 word caption chunks like top-performing Reels."""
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


def generate_voiceover_and_timeline(normalized_content: dict, output_dir: Path) -> tuple[Path, list[dict], float]:
    segment_specs = [
        {"id": "hook", "badge": "// HOOK", "text": normalized_content["hookText"]},
        {"id": "lockin", "badge": "// LOCK-IN ZONE", "text": normalized_content["lockInText"]},
        {"id": "point1", "badge": "01 // STEP ONE", "text": normalized_content["point1"]},
        {"id": "point2", "badge": "02 // STEP TWO", "text": normalized_content["point2"]},
        {"id": "point3", "badge": "03 // STEP THREE", "text": normalized_content["point3"]},
        {"id": "proof", "badge": "// WHY IT WORKS", "text": normalized_content["proofText"]},
        {"id": "footer", "badge": "// LINK IN BIO", "text": normalized_content["footerLabel"]},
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
            print(f"Generated edge-tts voiceover ({DEFAULT_TTS_VOICE}): {total_duration:.2f}s across {len(timeline)} beats.")
            return master_audio_path, timeline, total_duration

        except Exception as exc:
            print(f"[WARN] edge-tts voiceover failed ({exc}); falling back to silent anullsrc track.")

    timeline = []
    cursor = 0.0
    for idx, spec in enumerate(segment_specs):
        word_count = max(1, len(spec["text"].split()))
        seg_dur = max(1.4, word_count * 0.29 + 0.30)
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
      will-change: transform;
    }
    .orb-blue {
      width: 780px;
      height: 780px;
      top: -150px;
      left: -170px;
      background: radial-gradient(circle, rgba(0, 102, 255, 0.30) 0%, rgba(0, 102, 255, 0) 70%);
    }
    .orb-gold {
      width: 720px;
      height: 720px;
      bottom: 60px;
      right: -180px;
      background: radial-gradient(circle, rgba(245, 158, 11, 0.22) 0%, rgba(245, 158, 11, 0) 70%);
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

    /* Top Kinetic Headline Banner (Reference 00:00-00:05 & 00:22 & 00:32) */
    .top-headline-wrap {
      position: absolute;
      top: 222px;
      left: 68px;
      right: 68px;
      z-index: 16;
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 14px;
      will-change: transform, opacity;
    }

    .top-headline-box {
      position: relative;
      display: inline-block;
      padding: 14px 28px;
      border-radius: 18px;
    }

    .top-headline-bg {
      position: absolute;
      inset: 0;
      border-radius: 18px;
      background: linear-gradient(90deg, #0066FF 0%, #0052CC 100%);
      box-shadow: 0 12px 36px rgba(0, 102, 255, 0.35);
      transform-origin: left center;
      z-index: 0;
    }

    .top-headline-text {
      position: relative;
      z-index: 1;
      font-size: 52px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      text-transform: uppercase;
      color: #FFFFFF;
      text-shadow: 0 4px 18px rgba(0, 0, 0, 0.35);
    }

    .top-sub-kicker {
      font-family: 'JetBrains Mono', monospace;
      font-size: 21px;
      font-weight: 700;
      letter-spacing: 0.16em;
      color: #F59E0B;
      text-transform: uppercase;
    }

    /* Center Stage (Unified Living Diagram + Pattern Interrupts) */
    .stage {
      position: absolute;
      top: 410px;
      left: 68px;
      right: 68px;
      bottom: 420px;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    /* Persistent Living Blueprint Window */
    .blueprint-shell {
      position: absolute;
      width: 840px;
      background: linear-gradient(175deg, #1E1E1E 0%, #151517 100%);
      border: 2px solid rgba(255, 255, 255, 0.16);
      border-radius: 30px;
      padding: 34px 36px 36px;
      box-shadow: 0 36px 90px rgba(0, 0, 0, 0.68), inset 0 1px 0 rgba(255, 255, 255, 0.08);
      z-index: 12;
      will-change: transform, opacity;
    }

    .bp-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 20px;
      margin-bottom: 22px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.09);
    }

    .bp-title-group {
      display: flex;
      align-items: center;
      gap: 14px;
    }

    .bp-dots {
      display: flex;
      gap: 8px;
    }
    .bp-dot {
      width: 11px;
      height: 11px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.18);
    }
    .bp-dot.b { background: #0066FF; }
    .bp-dot.g { background: #F59E0B; }

    .bp-title {
      font-family: 'JetBrains Mono', monospace;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: #F8FAFC;
      text-transform: uppercase;
    }

    .bp-badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 18px;
      font-weight: 700;
      padding: 6px 14px;
      border-radius: 999px;
      background: rgba(0, 102, 255, 0.18);
      border: 1px solid rgba(0, 102, 255, 0.45);
      color: #38BDF8;
    }

    .bp-rows {
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .bp-row {
      position: relative;
      display: flex;
      align-items: center;
      gap: 18px;
      padding: 16px 20px;
      border-radius: 18px;
      background: rgba(18, 18, 18, 0.65);
      border: 1.5px solid rgba(255, 255, 255, 0.07);
      overflow: hidden;
      will-change: transform, border-color, background-color, opacity;
    }

    .bp-row-fill {
      position: absolute;
      inset: 0 auto 0 0;
      width: 0%;
      opacity: 0.16;
      pointer-events: none;
    }

    .bp-marker {
      position: relative;
      z-index: 2;
      flex-shrink: 0;
      width: 24px;
      height: 24px;
      border-radius: 7px;
      background: rgba(255, 255, 255, 0.14);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      font-weight: 700;
      color: #121212;
    }

    .bp-row-body {
      position: relative;
      z-index: 2;
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .bp-row-label {
      font-size: 24px;
      font-weight: 800;
      letter-spacing: -0.01em;
      line-height: 1.18;
      color: rgba(248, 250, 252, 0.35);
      text-transform: uppercase;
    }

    .bp-skeleton-bars {
      display: flex;
      gap: 8px;
      height: 6px;
    }
    .bp-sk-bar {
      height: 6px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.12);
    }

    /* Orbiting Hook Satellites (Reference 00:02) */
    .sat-layer {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      pointer-events: none;
      z-index: 11;
    }

    .sat-card {
      position: absolute;
      width: 220px;
      padding: 18px 20px;
      background: #1E1E1E;
      border: 1.5px solid rgba(0, 102, 255, 0.50);
      border-radius: 20px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
      text-align: center;
      will-change: transform, opacity;
    }

    .sat-card-num {
      font-family: 'JetBrains Mono', monospace;
      font-size: 16px;
      font-weight: 700;
      color: #F59E0B;
      margin-bottom: 6px;
    }

    .sat-card-title {
      font-size: 20px;
      font-weight: 800;
      color: #F8FAFC;
      text-transform: uppercase;
    }

    /* Lock-In Pattern Interrupt Card (Reference 00:06-00:09) */
    .lockin-stage {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 15;
      pointer-events: none;
    }

    .lockin-card {
      width: 100%;
      background: linear-gradient(155deg, rgba(0, 102, 255, 0.20) 0%, #1E1E1E 50%, rgba(245, 158, 11, 0.14) 100%);
      border: 2px solid rgba(245, 158, 11, 0.52);
      border-radius: 34px;
      padding: 58px 50px;
      box-shadow: 0 36px 96px rgba(0, 0, 0, 0.72), 0 0 60px rgba(0, 102, 255, 0.16);
      display: flex;
      flex-direction: column;
      gap: 30px;
      will-change: transform, opacity;
    }

    .lockin-kicker {
      font-family: 'JetBrains Mono', monospace;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0.18em;
      color: #F59E0B;
      text-transform: uppercase;
    }

    .lockin-headline {
      font-size: 62px;
      font-weight: 900;
      line-height: 1.12;
      letter-spacing: -0.03em;
      color: #FFFFFF;
      text-transform: uppercase;
    }

    .lockin-meter-wrap {
      display: flex;
      align-items: center;
      gap: 20px;
    }

    .lockin-meter-track {
      flex: 1;
      height: 12px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.10);
      overflow: hidden;
    }

    .lockin-meter-fill {
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: linear-gradient(90deg, #0066FF 0%, #F59E0B 100%);
    }

    .lockin-meter-val {
      font-family: 'JetBrains Mono', monospace;
      font-size: 24px;
      font-weight: 700;
      color: #38BDF8;
    }

    /* Split-Screen Proof Pills (Reference 00:21-00:25) */
    .split-stack {
      position: absolute;
      top: 50%;
      width: 390px;
      display: flex;
      flex-direction: column;
      gap: 20px;
      z-index: 14;
      pointer-events: none;
    }
    .split-stack.left {
      left: 0;
      transform: translateY(-50%);
    }
    .split-stack.right {
      right: 0;
      transform: translateY(-50%);
    }

    .split-pill {
      padding: 26px 28px;
      border-radius: 22px;
      background: #1E1E1E;
      border: 2px solid rgba(245, 158, 11, 0.55);
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.62);
      display: flex;
      align-items: center;
      justify-content: space-between;
      will-change: transform, opacity;
    }

    .split-pill.blue {
      border-color: rgba(0, 102, 255, 0.65);
    }

    .split-pill-text {
      font-size: 28px;
      font-weight: 900;
      letter-spacing: -0.02em;
      color: #FFFFFF;
      text-transform: uppercase;
    }

    .split-pill-tag {
      width: 14px;
      height: 36px;
      border-radius: 999px;
      background: #F59E0B;
    }
    .split-pill.blue .split-pill-tag {
      background: #0066FF;
    }

    /* Tangible Asset Fan-Out CTA (Reference 00:31-00:38) */
    .fan-stage {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 36px;
      z-index: 15;
      pointer-events: none;
    }

    .fan-cards-wrap {
      position: relative;
      width: 880px;
      height: 560px;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .fan-card {
      position: absolute;
      width: 270px;
      height: 370px;
      background: linear-gradient(170deg, #24262D 0%, #17181C 100%);
      border: 1.5px solid rgba(255, 255, 255, 0.16);
      border-radius: 22px;
      padding: 24px 22px;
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
    .fan-line.hi {
      background: rgba(245, 158, 11, 0.45);
    }

    /* Rapid 1-3 Word Synchronized Captions (Reference 00:00-00:38 bottom captions) */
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
      gap: 12px;
      padding: 12px 28px;
      border-radius: 20px;
      background: rgba(18, 18, 18, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.08);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
      will-change: transform, opacity;
    }

    .cap-word {
      font-size: 46px;
      font-weight: 900;
      letter-spacing: -0.025em;
      color: rgba(248, 250, 252, 0.62);
      text-shadow: 0 4px 16px rgba(0, 0, 0, 0.75);
      padding: 2px 8px;
      border-radius: 10px;
    }

    .cap-word.spoken {
      color: #FFFFFF;
    }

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

    /* Animated Bottom CTA Footer */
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
          <div class="hud-badge-text" id="hud-badge">// HOOK</div>
        </div>
        <div class="hud-timer">
          <span class="hud-step-count" id="hud-step">01 / 07</span>
          <span id="hud-clock">00:00.0</span>
        </div>
      </div>
      <div class="progress-rail" id="progress-rail"></div>
    </header>

    <div class="top-headline-wrap" id="top-headline-wrap">
      <div class="top-sub-kicker" id="top-sub-kicker"></div>
      <div class="top-headline-box">
        <div class="top-headline-bg" id="top-headline-bg"></div>
        <div class="top-headline-text" id="top-headline-text"></div>
      </div>
    </div>

    <main class="stage">
      <!-- Orbiting Hook Satellites -->
      <div class="sat-layer" id="sat-layer">
        <svg width="860" height="860" viewBox="0 0 860 860" style="position:absolute;">
          <circle id="sat-ring" cx="430" cy="430" r="370" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="2" stroke-dasharray="10 14" />
        </svg>
        <div class="sat-card" id="sat-0"><div class="sat-card-num">01</div><div class="sat-card-title" id="sat-t0">90M SPRINT</div></div>
        <div class="sat-card" id="sat-1"><div class="sat-card-num">02</div><div class="sat-card-title" id="sat-t1">ONE SYSTEM</div></div>
        <div class="sat-card" id="sat-2"><div class="sat-card-num">03</div><div class="sat-card-title" id="sat-t2">DAILY PROOF</div></div>
        <div class="sat-card" id="sat-3"><div class="sat-card-num">04</div><div class="sat-card-title" id="sat-t3">LIVE ASSET</div></div>
      </div>

      <!-- Persistent Living Blueprint UI Window -->
      <section class="blueprint-shell" id="blueprint-shell">
        <div class="bp-header">
          <div class="bp-title-group">
            <div class="bp-dots">
              <div class="bp-dot b"></div>
              <div class="bp-dot g"></div>
              <div class="bp-dot"></div>
            </div>
            <div class="bp-title" id="bp-title">SYSTEM BLUEPRINT</div>
          </div>
          <div class="bp-badge" id="bp-badge">90-MIN ENGINE</div>
        </div>
        <div class="bp-rows" id="bp-rows"></div>
      </section>

      <!-- Lock-In Pattern Interrupt Card -->
      <section class="lockin-stage" id="lockin-stage">
        <div class="lockin-card" id="lockin-card">
          <div class="lockin-kicker">// LOCK-IN ZONE</div>
          <div class="lockin-headline" id="lockin-headline"></div>
          <div class="lockin-meter-wrap">
            <div class="lockin-meter-track">
              <div class="lockin-meter-fill" id="lockin-meter-fill"></div>
            </div>
            <div class="lockin-meter-val" id="lockin-meter-val">90M</div>
          </div>
        </div>
      </section>

      <!-- Split-Screen Proof Stacks -->
      <div class="split-stack left" id="split-left-stack"></div>
      <div class="split-stack right" id="split-right-stack"></div>

      <!-- Tangible Deliverable Fan-Out CTA -->
      <section class="fan-stage" id="fan-stage">
        <div class="fan-cards-wrap" id="fan-cards-wrap"></div>
        <svg id="cta-chevrons" width="120" height="72" viewBox="0 0 120 72">
          <path id="chev-1" d="M 30 10 L 60 32 L 90 10" fill="none" stroke="#0066FF" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
          <path id="chev-2" d="M 30 34 L 60 56 L 90 34" fill="none" stroke="#F59E0B" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </section>
    </main>

    <!-- Snappy 1-3 Word Synchronized Captions -->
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

    // 1. Build Progress Rail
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

    // 2. Build Persistent Blueprint Rows
    document.getElementById("bp-title").textContent = IS_PROTOCOL ? "90-MIN PROTOCOL // 30 DAYS" : "COMPRESSION SYSTEM";
    document.getElementById("bp-badge").textContent = IS_PROTOCOL ? "30-DAY TRACKER" : "90-MIN SPRINT";

    const satTitles = IS_PROTOCOL
      ? ["90M BLOCK", "ZERO NOISE", "30-DAY LOG", "NEW IDENTITY"]
      : ["90M SPRINT", "CLEAN OFFER", "ZERO TINKER", "LIVE PRODUCT"];
    satTitles.forEach((lbl, i) => {
      document.getElementById(`sat-t${i}`).textContent = lbl;
    });

    const rowSpecs = [
      { id: "hook", color: "#EF4444", tag: "HOOK", text: TIMELINE[0].text },
      { id: "lockin", color: "#F59E0B", tag: "LOCK", text: TIMELINE[1].text },
      { id: "point1", color: "#0066FF", tag: "01", text: TIMELINE[2].text },
      { id: "point2", color: "#38BDF8", tag: "02", text: TIMELINE[3].text },
      { id: "point3", color: "#F59E0B", tag: "03", text: TIMELINE[4].text },
      { id: "footer", color: "#10B981", tag: "CTA", text: TIMELINE[6].text },
    ];

    const bpRowsEl = document.getElementById("bp-rows");
    const bpRowEls = [];
    rowSpecs.forEach((spec, idx) => {
      const row = document.createElement("div");
      row.className = "bp-row";
      const fill = document.createElement("div");
      fill.className = "bp-row-fill";
      fill.style.background = spec.color;

      const marker = document.createElement("div");
      marker.className = "bp-marker";
      marker.textContent = spec.tag;

      const body = document.createElement("div");
      body.className = "bp-row-body";

      const label = document.createElement("div");
      label.className = "bp-row-label";
      label.textContent = spec.text;

      const sk = document.createElement("div");
      sk.className = "bp-skeleton-bars";
      const b1 = document.createElement("div");
      b1.className = "bp-sk-bar";
      b1.style.width = `${55 + ((idx * 17) % 35)}%`;
      const b2 = document.createElement("div");
      b2.className = "bp-sk-bar";
      b2.style.width = `${22 + ((idx * 11) % 25)}%`;
      sk.appendChild(b1);
      sk.appendChild(b2);

      body.appendChild(label);
      body.appendChild(sk);
      row.appendChild(fill);
      row.appendChild(marker);
      row.appendChild(body);
      bpRowsEl.appendChild(row);
      bpRowEls.push({ spec, row, fill, marker, label, b1, b2 });
    });

    // 3. Populate Lock-In & Split Pills & Fan-Out Deliverable Cards
    document.getElementById("lockin-headline").textContent = TIMELINE[1].text;
    document.getElementById("footer-static-label").textContent = PAYLOAD.footerLabel || "";

    const leftStackEl = document.getElementById("split-left-stack");
    const leftPillEls = [];
    (PAYLOAD.leftPills || []).forEach((txt) => {
      const card = document.createElement("div");
      card.className = "split-pill blue";
      const sp = document.createElement("div");
      sp.className = "split-pill-text";
      sp.textContent = txt;
      const bar = document.createElement("div");
      bar.className = "split-pill-tag";
      card.appendChild(sp);
      card.appendChild(bar);
      leftStackEl.appendChild(card);
      leftPillEls.push(card);
    });

    const rightStackEl = document.getElementById("split-right-stack");
    const rightPillEls = [];
    (PAYLOAD.rightPills || []).forEach((txt) => {
      const card = document.createElement("div");
      card.className = "split-pill";
      const sp = document.createElement("div");
      sp.className = "split-pill-text";
      sp.textContent = txt;
      const bar = document.createElement("div");
      bar.className = "split-pill-tag";
      card.appendChild(sp);
      card.appendChild(bar);
      rightStackEl.appendChild(card);
      rightPillEls.push(card);
    });

    const fanWrapEl = document.getElementById("fan-cards-wrap");
    const fanCardSpecs = IS_PROTOCOL
      ? [
          { title: "DAY 01 - 10", type: "grid", activeCount: 10 },
          { title: "90M PROTOCOL", type: "lines" },
          { title: "DAY 11 - 20", type: "grid", activeCount: 10 },
          { title: "DAY 21 - 30", type: "grid", activeCount: 8 },
        ]
      : [
          { title: "01 // PROBLEM", type: "lines" },
          { title: "90M SPRINT", type: "grid", activeCount: 15 },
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

    // 4. Build Equalizer Bars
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
    const topHeadlineWrap = document.getElementById("top-headline-wrap");
    const topSubKicker = document.getElementById("top-sub-kicker");
    const topHeadlineText = document.getElementById("top-headline-text");
    const topHeadlineBg = document.getElementById("top-headline-bg");
    const satLayerEl = document.getElementById("sat-layer");
    const satRingEl = document.getElementById("sat-ring");
    const blueprintShell = document.getElementById("blueprint-shell");
    const lockinStage = document.getElementById("lockin-stage");
    const lockinCard = document.getElementById("lockin-card");
    const lockinMeterFill = document.getElementById("lockin-meter-fill");
    const fanStage = document.getElementById("fan-stage");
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
      const scale = 0.92 + 0.08 * chunkEnter;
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

      // 1. Background drift
      orbBlue.style.transform = `translate3d(${(Math.sin(t * 0.75) * 44).toFixed(2)}px, ${(Math.cos(t * 0.6) * 38).toFixed(2)}px, 0)`;
      orbGold.style.transform = `translate3d(${(Math.cos(t * 0.7) * -42).toFixed(2)}px, ${(Math.sin(t * 0.55) * 36).toFixed(2)}px, 0)`;
      gridOverlay.style.transform = `translate3d(0, ${(-((t * 32) % 64)).toFixed(2)}px, 0)`;

      // 2. Active beat resolution
      let activeIdx = 0;
      for (let i = 0; i < TIMELINE.length; i++) {
        if (t >= TIMELINE[i].start) {
          activeIdx = i;
        }
      }
      const activeSeg = TIMELINE[activeIdx];
      const beatId = activeSeg.id;
      const isGold = beatId === "lockin" || beatId === "point3" || beatId === "footer";

      // 3. Top HUD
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

      // 4. Top Dynamic Headline Banner (Reference 00:00-00:05, 00:22, 00:32)
      let headlineTitle = PAYLOAD.product;
      let headlineSub = IS_PROTOCOL ? "DAILY EXECUTION SYSTEM" : "90-MINUTE BUILD SYSTEM";
      let bgGrad = "linear-gradient(90deg, #0066FF 0%, #0052CC 100%)";

      if (beatId === "hook") {
        headlineTitle = TIMELINE[0].text;
        headlineSub = IS_PROTOCOL ? "90-MINUTE PROTOCOL" : "THE COMPRESSION SYSTEM";
      } else if (beatId === "lockin") {
        headlineTitle = "WHY THIS WORKS";
        headlineSub = "LOCK-IN PRINCIPLE";
        bgGrad = "linear-gradient(90deg, #F59E0B 0%, #D97706 100%)";
      } else if (beatId === "point1" || beatId === "point2" || beatId === "point3") {
        headlineTitle = PAYLOAD.product;
        headlineSub = "STEP-BY-STEP ARCHITECTURE";
      } else if (beatId === "proof") {
        headlineTitle = "BUILT FOR REAL EXECUTION";
        headlineSub = "ZERO GUESSWORK // FAST PROOF";
      } else if (beatId === "footer") {
        headlineTitle = TIMELINE[6].text;
        headlineSub = "LINK IN BIO";
        bgGrad = "linear-gradient(90deg, #0066FF 0%, #F59E0B 100%)";
      }

      topSubKicker.textContent = headlineSub;
      topHeadlineText.textContent = headlineTitle;
      topHeadlineBg.style.background = bgGrad;
      const headWipe = easeOutCubic((t - activeSeg.start + (activeIdx === 0 ? 0.16 : 0.04)) / 0.28);
      topHeadlineBg.style.transform = `scaleX(${Math.max(0.18, headWipe).toFixed(4)})`;
      topHeadlineWrap.style.opacity = "1";

      // 5. Persistent Living Blueprint Window Choreography
      let bpOpacity = 1;
      let bpX = 0;
      let bpY = 30;
      let bpScale = 1;

      if (beatId === "hook") {
        const hp = easeOutBack((t + 0.14) / 0.30);
        bpScale = 0.72 + 0.04 * hp;
        bpY = 44 - (1 - hp) * 20;
        bpOpacity = 0.96;
      } else if (beatId === "lockin") {
        bpOpacity = 0.12;
        bpScale = 0.86;
        bpY = 24;
      } else if (beatId === "point1" || beatId === "point2" || beatId === "point3") {
        bpOpacity = 1;
        bpScale = 0.98;
        bpY = 26;
      } else if (beatId === "proof") {
        const localP = clamp01((t - activeSeg.start) / Math.max(0.4, activeSeg.slotEnd - activeSeg.start));
        bpOpacity = 1;
        bpScale = 0.72;
        bpY = 24;
        if (localP < 0.48) {
          const slideRight = easeOutBack(localP / 0.18);
          bpX = slideRight * 205;
        } else {
          const slideLeft = easeOutCubic((localP - 0.48) / 0.18);
          bpX = 205 - slideLeft * 410;
        }
      } else if (beatId === "footer") {
        const fp = clamp01((t - activeSeg.start) / 0.22);
        bpOpacity = 1 - fp;
        bpScale = 0.72 - fp * 0.10;
      }

      blueprintShell.style.opacity = bpOpacity.toFixed(3);
      blueprintShell.style.transform = `translate3d(${bpX.toFixed(2)}px, ${bpY.toFixed(2)}px, 0) scale(${bpScale.toFixed(4)})`;

      // Illuminate rows cumulatively matching spoken timeline
      const stepMap = { hook: 0, lockin: 1, point1: 2, point2: 3, point3: 4, footer: 5 };
      const currentRowGate = stepMap[beatId] !== undefined ? stepMap[beatId] : 4;

      bpRowEls.forEach((item, rIdx) => {
        const segForRow = TIMELINE[rIdx === 5 ? 6 : rIdx];
        const isReached = t >= segForRow.start;
        const isCurrent = (beatId === item.spec.id);
        const rowProg = isCurrent
          ? clamp01((t - segForRow.start + 0.06) / Math.max(0.35, segForRow.end - segForRow.start))
          : (isReached ? 1 : 0);

        item.fill.style.width = `${(rowProg * 100).toFixed(1)}%`;
        if (isCurrent) {
          item.row.style.borderColor = item.spec.color;
          item.row.style.background = "rgba(30, 32, 38, 0.96)";
          item.row.style.transform = "scale(1.02)";
          item.marker.style.background = item.spec.color;
          item.label.style.color = "#FFFFFF";
          item.b1.style.background = item.spec.color;
          item.b2.style.background = "rgba(255,255,255,0.45)";
        } else if (isReached && currentRowGate >= rIdx) {
          item.row.style.borderColor = "rgba(255, 255, 255, 0.16)";
          item.row.style.background = "rgba(22, 24, 28, 0.85)";
          item.row.style.transform = "scale(1)";
          item.marker.style.background = item.spec.color;
          item.label.style.color = "rgba(248, 250, 252, 0.88)";
          item.b1.style.background = item.spec.color;
          item.b2.style.background = "rgba(255,255,255,0.28)";
        } else {
          item.row.style.borderColor = "rgba(255, 255, 255, 0.06)";
          item.row.style.background = "rgba(18, 18, 18, 0.55)";
          item.row.style.transform = "scale(1)";
          item.marker.style.background = "rgba(255, 255, 255, 0.16)";
          item.label.style.color = "rgba(248, 250, 252, 0.28)";
          item.b1.style.background = "rgba(255,255,255,0.12)";
          item.b2.style.background = "rgba(255,255,255,0.08)";
        }
      });

      // 6. Hook Satellites (Beat 0)
      if (beatId === "hook") {
        const satP = easeOutBack((t + 0.10) / 0.42);
        const exitFade = t > activeSeg.slotEnd - 0.12 ? (1 - clamp01((t - (activeSeg.slotEnd - 0.12)) / 0.12)) : 1;
        satLayerEl.style.opacity = (satP * exitFade).toFixed(3);
        satRingEl.setAttribute("transform", `rotate(${(t * 22).toFixed(2)} 430 430)`);
        const angles = [-138, -42, 42, 138];
        angles.forEach((deg, idx) => {
          const rad = (deg + t * 8) * (Math.PI / 180);
          const radius = 365 * satP;
          const x = Math.cos(rad) * radius;
          const y = Math.sin(rad) * radius + 35;
          document.getElementById(`sat-${idx}`).style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) scale(${(0.85 + 0.15 * satP).toFixed(3)})`;
        });
      } else {
        satLayerEl.style.opacity = "0";
      }

      // 7. Lock-In Pattern Interrupt Card (Beat 1)
      if (beatId === "lockin") {
        const lP = easeOutBack((t - activeSeg.start + 0.04) / 0.24);
        const exitP = t > activeSeg.slotEnd - 0.12 ? clamp01((t - (activeSeg.slotEnd - 0.12)) / 0.12) : 0;
        const meterP = easeOutCubic((t - activeSeg.start) / Math.max(0.4, activeSeg.end - activeSeg.start));
        lockinStage.style.opacity = (lP * (1 - exitP)).toFixed(3);
        lockinCard.style.transform = `translate3d(0, ${((1 - lP) * 40).toFixed(1)}px, 0) scale(${(0.92 + 0.08 * lP).toFixed(4)})`;
        lockinMeterFill.style.width = `${(15 + meterP * 85).toFixed(1)}%`;
      } else {
        lockinStage.style.opacity = "0";
      }

      // 8. Split-Screen Proof Stacks (Beat 5)
      if (beatId === "proof") {
        const localP = clamp01((t - activeSeg.start) / Math.max(0.4, activeSeg.slotEnd - activeSeg.start));
        const showLeft = localP < 0.50;
        leftPillEls.forEach((el, idx) => {
          if (showLeft) {
            const p = easeOutBack((localP - idx * 0.07) / 0.16);
            el.style.opacity = clamp01(p * 1.4).toFixed(3);
            el.style.transform = `translate3d(${((1 - p) * -120).toFixed(1)}px, 0, 0)`;
          } else {
            const fade = 1 - clamp01((localP - 0.46) / 0.08);
            el.style.opacity = fade.toFixed(3);
            el.style.transform = "translate3d(-30px, 0, 0)";
          }
        });
        rightPillEls.forEach((el, idx) => {
          if (!showLeft) {
            const p = easeOutBack(((localP - 0.48) - idx * 0.06) / 0.16);
            el.style.opacity = clamp01(p * 1.4).toFixed(3);
            el.style.transform = `translate3d(${((1 - p) * 120).toFixed(1)}px, 0, 0)`;
          } else {
            el.style.opacity = "0";
          }
        });
      } else {
        leftPillEls.forEach((el) => { el.style.opacity = "0"; });
        rightPillEls.forEach((el) => { el.style.opacity = "0"; });
      }

      // 9. Tangible Deliverable Fan-Out CTA (Beat 6)
      if (beatId === "footer") {
        const fElapsed = Math.max(0, t - activeSeg.start);
        const fP = easeOutBack((fElapsed + 0.04) / 0.28);
        fanStage.style.opacity = clamp01(fP * 1.5).toFixed(3);
        const fanTargets = [
          { x: -245, y: 24, rot: -13 },
          { x: -82, y: -12, rot: -4 },
          { x: 82, y: -12, rot: 4 },
          { x: 245, y: 24, rot: 13 },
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
      } else {
        fanStage.style.opacity = "0";
      }

      // 10. Rapid 1-3 Word Synchronized Captions
      renderCaptionChunk(activeSeg, t);

      // 11. Equalizer
      const isSpeaking = t >= activeSeg.start && t <= activeSeg.end;
      eqBars.forEach((bar, idx) => {
        const wave = Math.abs(Math.sin(t * 11.5 + idx * 0.55) * Math.cos(t * 5.2 - idx * 0.3));
        const h = isSpeaking ? (8 + wave * 28) : (6 + Math.abs(Math.sin(t * 2.5 + idx * 0.4)) * 5);
        bar.style.height = `${h.toFixed(1)}px`;
        bar.style.opacity = isSpeaking ? "0.90" : "0.35";
      });

      // 12. Deterministic Footer CTA Motion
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

    audio_path, timeline, total_seconds = generate_voiceover_and_timeline(normalized, output_dir)

    render_payload = {
        "product": normalized["product"],
        "theme": normalized["theme"],
        "totalDuration": round(total_seconds, 4),
        "footerLabel": normalized["footerLabel"],
        "leftPills": normalized["leftPills"],
        "rightPills": normalized["rightPills"],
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

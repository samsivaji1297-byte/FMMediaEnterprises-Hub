#!/usr/bin/env python3
"""
Standalone Reels Explainer Engine Builder (the_finalmindset) - v8 Cinema Engine
Audio-first pipeline:
  1. Resolves variant_seed, topic rotation, layout_variant, blueprint_variant, accent_mode, voice/rate.
  2. Synthesizes TTS clips first (edge-tts with WordBoundary capture + retry/rotation -> offline Piper fallback).
  3. Dynamically computes tight beat start_s / end_s / total_duration_s + punctuation-aware word-level phrase_cues.
  4. Generates phrase-level out/reel.srt, mixes master audio, renders exact frames via Playwright CDP (JPEG -> MJPEG pipe) -> FFmpeg,
     and writes out/analytics.json.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
from datetime import datetime
import hashlib
import inspect
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import wave
from zoneinfo import ZoneInfo

AEDT_TZ = ZoneInfo("Australia/Sydney")
ALLOWED_PRIMITIVES = {
    "folio_collapse",
    "shatter_drain",
    "conduit_couple",
    "sieve_wipe",
    "compression_ratio",
    "blueprint_pullback",
}
LAYOUT_VARIANTS = ["sieve_vertical", "split_ledger", "signal_rail"]
BLUEPRINT_VARIANTS = ["flow_schematic", "audit_ledger", "orbital_lock"]
ACCENT_MODES = ["gold_orbital", "crimson_crosshair", "brass_telemetry"]
VOICE_POOL = [
    "en-US-AndrewMultilingualNeural",
    "en-US-BrianNeural",
    "en-GB-RyanNeural",
    "en-AU-WilliamNeural",
]
RATE_POOL = ["+0%", "+2%"]
PIPER_VOICE_POOL = ["en_US-john-medium", "en_US-joe-medium"]

BEAT_1_LEAD_IN_S = 0.08
BEAT_LEAD_IN_PAD_S = 0.14
BEAT_TAIL_BREATH_S = 0.22

DIAG_JS = (
    "() => ({"
    " readyState: document.readyState,"
    " reelReady: Boolean(window.__reelReady),"
    " initError: window.__reelInitError || null,"
    " hookOverlayOpacity: document.getElementById('hook-overlay')?.style?.opacity || null,"
    " hookSetup: document.getElementById('hook-setup')?.textContent || null,"
    " hookPayoff: document.getElementById('hook-payoff')?.textContent || null"
    " })"
)

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="[reels_engine] %(levelname)s | %(message)s",
)
log = logging.getLogger("build_reel")


def require_binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Required system binary '{name}' not found on PATH.")
    return path


def run_cmd(cmd: list[str], label: str) -> None:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"{label} failed (exit {proc.returncode}):\n{proc.stderr.strip()}"
        )


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {media_path}: {proc.stderr.strip()}")
    return float(proc.stdout.strip())


def validate_single_payload(data: dict[str, Any]) -> dict[str, Any]:
    for key in ("meta", "audio_config", "beats"):
        if key not in data:
            raise ValueError(f"Missing top-level key in payload.json: '{key}'")

    meta = data["meta"]
    for req in ("reel_id", "title", "fps", "width", "height", "total_duration_s"):
        if req not in meta:
            raise ValueError(f"Missing meta.{req}")

    if int(meta["fps"]) != 30:
        raise ValueError(f"Expected fps=30, got {meta['fps']}")
    if int(meta["width"]) != 1080 or int(meta["height"]) != 1920:
        raise ValueError(f"Expected 1080x1920, got {meta['width']}x{meta['height']}")

    total_dur = float(meta["total_duration_s"])
    if not (15.0 <= total_dur <= 60.0):
        raise ValueError(f"total_duration_s must be in [15, 60], got {total_dur}")

    beats = data["beats"]
    if not isinstance(beats, list) or not beats:
        raise ValueError("beats must be a non-empty list")

    cursor = 0.0
    for idx, beat in enumerate(beats):
        for req in ("id", "start_s", "end_s", "primitive", "anchor_text", "vo_line", "nodes"):
            if req not in beat:
                raise ValueError(f"Beat index {idx} missing '{req}'")

        start_s = float(beat["start_s"])
        end_s = float(beat["end_s"])
        if abs(start_s - cursor) > 1e-4:
            raise ValueError(
                f"Beat '{beat['id']}' start_s={start_s} is not contiguous with previous end_s={cursor}"
            )
        if end_s <= start_s:
            raise ValueError(f"Beat '{beat['id']}' has end_s <= start_s")
        if beat["primitive"] not in ALLOWED_PRIMITIVES:
            raise ValueError(f"Beat '{beat['id']}' has invalid primitive '{beat['primitive']}'")

        words = beat["anchor_text"].strip().split()
        if not (2 <= len(words) <= 5):
            raise ValueError(
                f"Beat '{beat['id']}' anchor_text must be 2–5 words (got {len(words)}: '{beat['anchor_text']}')"
            )
        cursor = end_s

    if abs(cursor - total_dur) > 1e-4:
        raise ValueError(
            f"Final beat end_s={cursor} does not match meta.total_duration_s={total_dur}"
        )

    return json.loads(json.dumps(data))


def resolve_seed_and_variant(
    raw_json: dict[str, Any],
    cli_seed: str | None,
    no_rotate: bool,
) -> tuple[dict[str, Any], dict[str, str]]:
    primary = {
        "meta": raw_json["meta"],
        "audio_config": raw_json["audio_config"],
        "beats": raw_json["beats"],
    }
    pool = [primary]
    if not no_rotate and isinstance(raw_json.get("payload_pool"), list):
        for entry in raw_json["payload_pool"]:
            if isinstance(entry, dict) and {"meta", "audio_config", "beats"} <= entry.keys():
                pool.append(entry)

    seed_source = cli_seed or os.environ.get("GITHUB_RUN_NUMBER") or str(primary["meta"]["reel_id"])

    if seed_source.isdigit():
        topic_idx = int(seed_source) % len(pool)
    else:
        digest_int = int(hashlib.sha256(seed_source.encode("utf-8")).hexdigest()[:8], 16)
        topic_idx = 0 if no_rotate else (digest_int % len(pool))

    chosen = validate_single_payload(pool[topic_idx])
    reel_id = str(chosen["meta"]["reel_id"])
    variant_seed = hashlib.sha256(f"{reel_id}:{seed_source}".encode("utf-8")).hexdigest()[:12]
    seed_int = int(variant_seed, 16)

    layout_variant = LAYOUT_VARIANTS[seed_int % len(LAYOUT_VARIANTS)]
    blueprint_variant = BLUEPRINT_VARIANTS[(seed_int >> 3) % len(BLUEPRINT_VARIANTS)]
    accent_mode = ACCENT_MODES[(seed_int >> 6) % len(ACCENT_MODES)]

    configured_voice = str(chosen["audio_config"].get("voice") or "").strip()
    if configured_voice in VOICE_POOL:
        voice = configured_voice
    else:
        voice = VOICE_POOL[(seed_int >> 9) % len(VOICE_POOL)]

    tts_rate = "+0%" if (seed_source.isdigit() and int(seed_source) == 0) else RATE_POOL[(seed_int >> 12) % len(RATE_POOL)]
    piper_voice = PIPER_VOICE_POOL[(seed_int >> 16) % len(PIPER_VOICE_POOL)]

    variant_config = {
        "variant_seed": variant_seed,
        "layout_variant": layout_variant,
        "blueprint_variant": blueprint_variant,
        "accent_mode": accent_mode,
        "voice": voice,
        "tts_rate": tts_rate,
        "piper_voice": piper_voice,
    }
    chosen["variant_config"] = {
        "variant_seed": variant_seed,
        "layout_variant": layout_variant,
        "blueprint_variant": blueprint_variant,
        "accent_mode": accent_mode,
    }

    log.info(
        "Resolved variant | reel_id=%s source=%s beats=%d seed=%s layout=%s blueprint=%s accent=%s voice=%s rate=%s",
        reel_id, chosen["meta"].get("payload_source", "static"), len(chosen["beats"]),
        variant_seed, layout_variant, blueprint_variant, accent_mode, voice, tts_rate,
    )
    return chosen, variant_config


async def _edge_tts_save_with_boundaries(
    text: str,
    voice: str,
    rate: str,
    out_mp3: Path,
) -> list[dict[str, Any]]:
    import edge_tts  # type: ignore

    comm_kwargs: dict[str, Any] = {"text": text, "voice": voice, "rate": rate}
    try:
        if "boundary" in inspect.signature(edge_tts.Communicate.__init__).parameters:
            comm_kwargs["boundary"] = "WordBoundary"
    except Exception:
        pass

    communicate = edge_tts.Communicate(**comm_kwargs)
    word_events: list[dict[str, Any]] = []

    async def _collect() -> None:
        with open(out_mp3, "wb") as audio_f:
            async for chunk in communicate.stream():
                ctype = chunk.get("type")
                if ctype == "audio" and chunk.get("data"):
                    audio_f.write(chunk["data"])
                elif ctype == "WordBoundary":
                    offset_s = float(chunk.get("offset", 0)) / 10_000_000.0
                    dur_s = float(chunk.get("duration", 0)) / 10_000_000.0
                    word_txt = str(chunk.get("text") or "").strip()
                    if word_txt:
                        word_events.append({
                            "text": word_txt,
                            "start_s": offset_s,
                            "end_s": offset_s + max(0.05, dur_s),
                        })

    await asyncio.wait_for(_collect(), timeout=22.0)
    return word_events


def _edge_tts_synth_beat(
    beat_id: str,
    vo_line: str,
    voice: str,
    tts_rate: str,
    out_mp3: Path,
) -> tuple[bool, float, list[dict[str, Any]], str | None]:
    try:
        word_events = asyncio.run(_edge_tts_save_with_boundaries(vo_line, voice, tts_rate, out_mp3))
        if not out_mp3.is_file() or out_mp3.stat().st_size == 0:
            raise RuntimeError("edge-tts generated empty audio file")
        tts_dur = probe_duration(out_mp3)
        print(
            f"[TTS] OK beat_id={beat_id} voice={voice} rate={tts_rate} duration={tts_dur:.2f}s boundaries={len(word_events)}",
            flush=True,
        )
        return True, tts_dur, word_events, None
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        print(f"[TTS] FAIL beat_id={beat_id} voice={voice} error={err}", flush=True)
        return False, 0.0, [], err


def _synthesize_edge_tts_with_rotation(
    beats: list[dict[str, Any]],
    primary_voice: str,
    tts_rate: str,
    work_dir: Path,
) -> tuple[list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]] | None, str | None, str | None]:
    try:
        import edge_tts  # noqa: F401
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        print(f"[TTS] FAIL beat_id=ALL error={err}", flush=True)
        return None, None, err

    rotated_pool = [v for v in VOICE_POOL if v != primary_voice]
    active_voice = primary_voice
    fallback_voice_used: str | None = None
    last_err: str | None = None
    clips: list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]] = []

    for beat in beats:
        beat_id = str(beat["id"])
        vo_line = str(beat["vo_line"]).strip()
        if not vo_line:
            continue

        raw_mp3 = work_dir / f"{beat_id}_edge.mp3"
        ok, dur, word_events, err = _edge_tts_synth_beat(beat_id, vo_line, active_voice, tts_rate, raw_mp3)

        if not ok:
            last_err = f"beat_id={beat_id}: {err}"
            if "ConnectionClosedBeforeAudio" in (err or "") or "1006" in (err or ""):
                print(f"[TTS] RETRY beat_id={beat_id} voice={active_voice} backoff=1.5s", flush=True)
                time.sleep(1.5)
                ok, dur, word_events, err = _edge_tts_synth_beat(beat_id, vo_line, active_voice, tts_rate, raw_mp3)
                if not ok:
                    last_err = f"beat_id={beat_id}: {err}"

        if not ok:
            for candidate in rotated_pool:
                time.sleep(0.75)
                print(f"[TTS] ROTATE beat_id={beat_id} fallback_voice={candidate}", flush=True)
                ok, dur, word_events, err = _edge_tts_synth_beat(beat_id, vo_line, candidate, tts_rate, raw_mp3)
                if ok:
                    active_voice = candidate
                    fallback_voice_used = candidate
                    rotated_pool = [v for v in rotated_pool if v != candidate]
                    break
                last_err = f"beat_id={beat_id}: {err}"

        if not ok:
            return None, fallback_voice_used, last_err

        clips.append((beat, raw_mp3, dur, word_events))

    return clips, fallback_voice_used, None


def _synthesize_piper_tts(
    beats: list[dict[str, Any]],
    piper_voice: str,
    tts_rate: str,
    work_dir: Path,
) -> tuple[list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]] | None, str | None]:
    try:
        from piper import PiperVoice  # type: ignore
    except Exception as exc:
        return None, f"piper import failed: {type(exc).__name__}: {exc}"

    voices_dir = Path(os.environ.get("PIPER_VOICES_DIR", Path.home() / ".cache" / "piper-voices"))
    voices_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = voices_dir / f"{piper_voice}.onnx"

    if not onnx_path.is_file():
        try:
            run_cmd(
                [sys.executable, "-m", "piper.download_voices", "--data-dir", str(voices_dir), piper_voice],
                f"download piper voice {piper_voice}",
            )
        except Exception as exc:
            return None, f"piper download failed: {exc}"

    try:
        voice_obj = PiperVoice.load(str(onnx_path))
    except Exception as exc:
        return None, f"piper model load failed: {exc}"

    syn_kwargs: dict[str, Any] = {}
    try:
        from piper.config import SynthesisConfig  # type: ignore

        pct = int(tts_rate.replace("%", "").replace("+", ""))
        length_scale = 1.0 + max(0, -pct) / 100.0
        if "syn_config" in inspect.signature(voice_obj.synthesize_wav).parameters:
            syn_kwargs["syn_config"] = SynthesisConfig(length_scale=length_scale)
    except Exception:
        pass

    clips: list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]] = []
    for beat in beats:
        beat_id = str(beat["id"])
        vo_line = str(beat["vo_line"]).strip()
        if not vo_line:
            continue

        raw_wav = work_dir / f"{beat_id}_piper.wav"
        try:
            with wave.open(str(raw_wav), "wb") as wav_f:
                if hasattr(voice_obj, "synthesize_wav"):
                    voice_obj.synthesize_wav(vo_line, wav_f, **syn_kwargs)
                else:
                    voice_obj.synthesize(vo_line, wav_f)
            dur = probe_duration(raw_wav)
            print(f"[TTS-PIPER] OK beat_id={beat_id} voice={piper_voice} duration={dur:.2f}s", flush=True)
        except Exception as exc:
            err = f"piper beat_id={beat_id}: {type(exc).__name__}: {exc}"
            print(f"[TTS-PIPER] FAIL {err}", flush=True)
            return None, err

        clips.append((beat, raw_wav, dur, []))

    return clips, None


def _split_clauses_respecting_punctuation(vo_line: str) -> list[list[str]]:
    """Split a spoken line into balanced 2-4 word phrases without crossing punctuation boundaries."""
    raw_clauses = [c.strip() for c in re.split(r"(?<=[.,;!?—])\s+", vo_line.strip()) if c.strip()]
    phrase_word_lists: list[list[str]] = []

    for clause in raw_clauses:
        c_words = clause.split()
        if len(c_words) <= 4:
            phrase_word_lists.append(c_words)
            continue

        idx = 0
        rem = len(c_words)
        while rem > 0:
            if rem <= 4:
                phrase_word_lists.append(c_words[idx : idx + rem])
                break
            take = 3 if rem in (5, 6) else 4
            phrase_word_lists.append(c_words[idx : idx + take])
            idx += take
            rem -= take

    return [p for p in phrase_word_lists if p]


def build_phrase_cues(
    vo_line: str,
    lead_in_s: float,
    spoken_dur_s: float,
    word_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    words = vo_line.strip().split()
    if not words:
        return []

    phrase_lists = _split_clauses_respecting_punctuation(vo_line)

    if len(word_events) == len(words):
        word_timings = [
            {
                "text": words[i],
                "start_offset": round(lead_in_s + word_events[i]["start_s"], 3),
                "end_offset": round(lead_in_s + max(word_events[i]["start_s"] + 0.08, word_events[i]["end_s"]), 3),
            }
            for i in range(len(words))
        ]
    else:
        real_start = lead_in_s + (word_events[0]["start_s"] if word_events else 0.0)
        real_end = lead_in_s + (word_events[-1]["end_s"] if word_events else spoken_dur_s)
        total_span = max(0.8, real_end - real_start)
        total_weight = sum(max(2, len(re.sub(r"[^a-zA-Z0-9]", "", w))) for w in words) or 1

        word_timings = []
        cur = real_start
        for w in words:
            weight = max(2, len(re.sub(r"[^a-zA-Z0-9]", "", w)))
            span = max(0.09, total_span * (weight / total_weight))
            word_timings.append({
                "text": w,
                "start_offset": round(cur, 3),
                "end_offset": round(cur + span, 3),
            })
            cur += span

    phrases: list[dict[str, Any]] = []
    cursor = 0
    for p_words in phrase_lists:
        count = len(p_words)
        slice_words = word_timings[cursor : cursor + count]
        cursor += count
        if not slice_words:
            continue
        phrases.append({
            "text": " ".join(w["text"] for w in slice_words),
            "start_offset": slice_words[0]["start_offset"],
            "end_offset": max(slice_words[0]["start_offset"] + 0.22, slice_words[-1]["end_offset"]),
            "words": slice_words,
        })
    return phrases


def apply_audio_driven_timings(
    payload: dict[str, Any],
    clip_durations_by_id: dict[str, float],
    word_events_by_id: dict[str, list[dict[str, Any]]],
) -> None:
    beats = payload["beats"]
    cursor = 0.0
    last_idx = len(beats) - 1

    for idx, beat in enumerate(beats):
        bid = str(beat["id"])
        spoken_dur = clip_durations_by_id.get(bid, 0.0)
        lead_in = BEAT_1_LEAD_IN_S if idx == 0 else BEAT_LEAD_IN_PAD_S
        if spoken_dur <= 0.0:
            beat_dur = float(beat["end_s"]) - float(beat["start_s"])
        else:
            min_floor = 3.8 if idx == 0 else (5.0 if idx == last_idx else 3.8)
            raw_dur = max(min_floor, lead_in + spoken_dur + BEAT_TAIL_BREATH_S)
            beat_dur = round(raw_dur, 1)

        beat["start_s"] = round(cursor, 1)
        cursor = round(cursor + beat_dur, 1)
        beat["end_s"] = cursor
        beat["phrase_cues"] = build_phrase_cues(
            str(beat["vo_line"]),
            lead_in,
            spoken_dur if spoken_dur > 0 else max(1.0, beat_dur - lead_in - BEAT_TAIL_BREATH_S),
            word_events_by_id.get(bid, []),
        )

    if cursor < 26.0:
        extra = round(26.0 - cursor, 1)
        beats[-1]["end_s"] = round(beats[-1]["end_s"] + extra, 1)
        cursor = beats[-1]["end_s"]

    payload["meta"]["total_duration_s"] = round(cursor, 1)
    log.info(
        "Audio-driven timeline locked | total_duration_s=%.1fs beats=%d",
        payload["meta"]["total_duration_s"], len(beats),
    )


def format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    ms_total %= 3_600_000
    minutes = ms_total // 60_000
    ms_total %= 60_000
    secs = ms_total // 1000
    millis = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_srt(beats: list[dict[str, Any]], srt_path: Path) -> None:
    blocks: list[str] = []
    cue_idx = 1
    for beat in beats:
        beat_start = float(beat["start_s"])
        phrases = beat.get("phrase_cues") or []
        if phrases:
            for ph in phrases:
                s_ts = format_srt_ts(beat_start + float(ph["start_offset"]))
                e_ts = format_srt_ts(beat_start + float(ph["end_offset"]))
                blocks.append(f"{cue_idx}\n{s_ts} --> {e_ts}\n{ph['text']}")
                cue_idx += 1
        else:
            s_ts = format_srt_ts(beat_start)
            e_ts = format_srt_ts(float(beat["end_s"]))
            blocks.append(f"{cue_idx}\n{s_ts} --> {e_ts}\n{str(beat['vo_line']).strip()}")
            cue_idx += 1

    srt_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    log.info("Wrote SRT sidecar: %s (%d cues)", srt_path, len(blocks))


def synthesize_ambient_bed(bed_type: str, duration_s: float, out_wav: Path) -> None:
    if bed_type == "none":
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", f"{duration_s:.3f}",
            "-c:a", "pcm_s16le", str(out_wav),
        ]
        run_cmd(cmd, "ambient silence bed")
        return

    fade_out_start = max(0.0, duration_s - 0.6)
    filter_complex = (
        f"[0:a]volume=0.32[sub];"
        f"[1:a]volume=0.14[oct];"
        f"[2:a]lowpass=frequency=210,volume=0.65[air];"
        f"[sub][oct][air]amix=inputs=3:duration=first:normalize=0,"
        f"aformat=sample_rates=48000:channel_layouts=stereo,"
        f"volume=-22dB,"
        f"afade=t=in:st=0:d=0.4,"
        f"afade=t=out:st={fade_out_start:.3f}:d=0.6,"
        f"atrim=0:{duration_s:.3f}[aout]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=55:sample_rate=48000:duration={duration_s:.3f}",
        "-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={duration_s:.3f}",
        "-f", "lavfi", "-i", f"anoisesrc=color=pink:sample_rate=48000:duration={duration_s:.3f}:amplitude=0.04",
        "-filter_complex", filter_complex,
        "-map", "[aout]",
        "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    run_cmd(cmd, f"ambient bed ({bed_type})")


def synthesize_foley_track(beats: list[dict[str, Any]], duration_s: float, out_wav: Path) -> None:
    inputs = [
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
    ]
    filter_parts: list[str] = [f"[0:a]atrim=0:{duration_s:.3f}[base]"]
    mix_labels = ["[base]"]

    for i, beat in enumerate(beats, start=1):
        trigger_s = max(0.02, float(beat["start_s"]))
        delay_ms = int(round(trigger_s * 1000))
        inputs.extend([
            "-f", "lavfi",
            "-i", "anoisesrc=color=white:sample_rate=48000:duration=0.045:amplitude=0.28",
        ])
        lbl = f"[f{i}]"
        filter_parts.append(
            f"[{i}:a]bandpass=frequency=1650:width_type=h:width=850,"
            f"afade=t=out:st=0.004:d=0.040,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms}{lbl}"
        )
        mix_labels.append(lbl)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"volume=-20dB,atrim=0:{duration_s:.3f}[aout]"
    )

    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "pcm_s16le", str(out_wav)]
    run_cmd(cmd, "foley transients")


def _assemble_vo_track(
    beat_clips: list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]],
    duration_s: float,
    out_wav: Path,
) -> bool:
    if not beat_clips:
        return False

    inputs = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    filter_parts = [f"[0:a]atrim=0:{duration_s:.3f}[base]"]
    mix_labels = ["[base]"]

    for idx, (beat, clip_path, clip_dur, _) in enumerate(beat_clips, start=1):
        start_s = float(beat["start_s"])
        lead_in = BEAT_1_LEAD_IN_S if idx == 1 else BEAT_LEAD_IN_PAD_S
        placed_start_s = start_s + lead_in
        fade_out_start = max(0.0, clip_dur - 0.03)

        af_steps = [
            "highpass=f=85",
            "acompressor=threshold=-18dB:ratio=2.2:attack=12:release=140",
            "aformat=sample_rates=48000:channel_layouts=stereo",
            "afade=t=in:st=0:d=0.020",
            f"afade=t=out:st={fade_out_start:.3f}:d=0.030",
        ]
        delay_ms = int(round(placed_start_s * 1000))
        if delay_ms > 0:
            af_steps.append(f"adelay={delay_ms}|{delay_ms}")

        inputs.extend(["-i", str(clip_path)])
        lbl = f"[v{idx}]"
        filter_parts.append(f"[{idx}:a]{','.join(af_steps)}{lbl}")
        mix_labels.append(lbl)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"atrim=0:{duration_s:.3f}[aout]"
    )
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "pcm_s16le", str(out_wav)]
    run_cmd(cmd, "assemble VO track")
    return True


def build_audio_and_sync_timeline(
    payload: dict[str, Any],
    variant_config: dict[str, str],
    work_dir: Path,
    out_m4a: Path,
) -> tuple[str, str | None, str | None]:
    audio_cfg = payload["audio_config"]
    beats = payload["beats"]

    voice = variant_config["voice"]
    tts_rate = variant_config["tts_rate"]
    piper_voice = variant_config["piper_voice"]

    edge_clips, edge_fallback_voice, edge_err = _synthesize_edge_tts_with_rotation(
        beats, voice, tts_rate, work_dir
    )
    chosen_clips: list[tuple[dict[str, Any], Path, float, list[dict[str, Any]]]] | None = None
    audio_mode = "foley_only_fallback"
    tts_error = edge_err
    tts_fallback_voice: str | None = edge_fallback_voice

    if edge_clips:
        chosen_clips = edge_clips
        audio_mode = "edge_tts"
    else:
        piper_clips, piper_err = _synthesize_piper_tts(beats, piper_voice, tts_rate, work_dir)
        if piper_clips:
            chosen_clips = piper_clips
            audio_mode = "piper_tts_fallback"
            tts_fallback_voice = piper_voice
        elif piper_err:
            tts_error = f"{edge_err} | {piper_err}" if edge_err else piper_err

    if chosen_clips:
        dur_map = {str(b["id"]): dur for (b, _, dur, _) in chosen_clips}
        wb_map = {str(b["id"]): wb for (b, _, _, wb) in chosen_clips}
        apply_audio_driven_timings(payload, dur_map, wb_map)

    duration_s = float(payload["meta"]["total_duration_s"])
    bed_wav = work_dir / "bed.wav"
    foley_wav = work_dir / "foley.wav"
    vo_wav = work_dir / "vo.wav"

    bed_type = str(audio_cfg.get("ambient_bed", "obsidian_drone"))
    foley_enabled = bool(audio_cfg.get("foley_enabled", True))

    synthesize_ambient_bed(bed_type, duration_s, bed_wav)
    if foley_enabled:
        synthesize_foley_track(payload["beats"], duration_s, foley_wav)
    else:
        synthesize_ambient_bed("none", duration_s, foley_wav)

    if chosen_clips and _assemble_vo_track(chosen_clips, duration_s, vo_wav):
        filter_complex = (
            f"[0:a][1:a]amix=inputs=2:duration=first:normalize=0[bg];"
            f"[bg][2:a]sidechaincompress=threshold=0.015:ratio=6:attack=30:release=320[bg_ducked];"
            f"[bg_ducked][2:a]amix=inputs=2:duration=first:normalize=0,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11,"
            f"atrim=0:{duration_s:.3f}[aout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(bed_wav),
            "-i", str(foley_wav),
            "-i", str(vo_wav),
            "-filter_complex", filter_complex,
            "-map", "[aout]",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            str(out_m4a),
        ]
    else:
        audio_mode = "foley_only_fallback"
        filter_complex = (
            f"[0:a][1:a]amix=inputs=2:duration=first:normalize=0,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11,"
            f"atrim=0:{duration_s:.3f}[aout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(bed_wav),
            "-i", str(foley_wav),
            "-filter_complex", filter_complex,
            "-map", "[aout]",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            str(out_m4a),
        ]

    run_cmd(cmd, f"master audio mix ({audio_mode})")
    log.info(
        "Audio master built: audio_mode=%s tts_fallback_voice=%s tts_error=%s",
        audio_mode, tts_fallback_voice, tts_error,
    )
    return audio_mode, tts_fallback_voice, tts_error


def render_video_with_playwright(
    payload: dict[str, Any],
    template_path: Path,
    audio_m4a: Path,
    out_mp4: Path,
    work_dir: Path,
) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is required. Install with: pip install playwright && playwright install chromium"
        ) from exc

    meta = payload["meta"]
    fps = int(meta["fps"])
    width = int(meta["width"])
    height = int(meta["height"])
    total_dur = float(meta["total_duration_s"])
    total_frames = int(round(total_dur * fps))

    ffmpeg_log_path = work_dir / "ffmpeg_encode.log"
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-framerate", str(fps),
        "-i", "-",
        "-i", str(audio_m4a),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "copy",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    log.info(
        "Rendering %d frames (%dx%d @ %dfps, %.1fs) via Playwright CDP -> FFmpeg...",
        total_frames, width, height, fps, total_dur,
    )

    page_errors: list[str] = []
    console_errors: list[str] = []

    def on_pageerror(err: Any) -> None:
        msg = str(err)
        page_errors.append(msg)
        log.error("Browser pageerror: %s", msg)

    def on_console(msg: Any) -> None:
        if msg.type == "error":
            text = msg.text
            console_errors.append(text)
            log.error("Browser console.error: %s", text)

    with open(ffmpeg_log_path, "w", encoding="utf-8") as ff_log:
        ff_proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=ff_log,
        )
        assert ff_proc.stdin is not None

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=1,
                )
                page = context.new_page()
                page.on("pageerror", on_pageerror)
                page.on("console", on_console)
                page.add_init_script(f"window.__REEL_PAYLOAD__ = {json.dumps(payload)};")
                page.goto(template_path.resolve().as_uri(), wait_until="domcontentloaded")

                if page_errors:
                    raise RuntimeError(f"Template JS syntax/runtime error: {page_errors[0]}")

                try:
                    page.wait_for_function("() => window.__reelReady === true", timeout=45000)
                except Exception as exc:
                    diag: dict[str, Any] = {}
                    try:
                        diag = page.evaluate(DIAG_JS)
                    except Exception as eval_exc:
                        diag = {"eval_error": str(eval_exc)}
                    log.error(
                        "Readiness timeout diagnostics | state=%s pageErrors=%s consoleErrors=%s",
                        json.dumps(diag), page_errors, console_errors,
                    )
                    raise RuntimeError(f"Template readiness check failed: {exc}") from exc

                init_err = page.evaluate("() => window.__reelInitError || null")
                if init_err or page_errors:
                    raise RuntimeError(
                        f"Template init failed | initError={init_err} | pageErrors={page_errors} | consoleErrors={console_errors}"
                    )

                cdp = context.new_cdp_session(page)
                render_t0 = time.monotonic()
                for frame_idx in range(total_frames):
                    t = min(total_dur, frame_idx / fps)
                    page.evaluate("(sec) => window.setTime(sec)", t)
                    res = cdp.send(
                        "Page.captureScreenshot",
                        {"format": "jpeg", "quality": 92, "fromSurface": True},
                    )
                    ff_proc.stdin.write(base64.b64decode(res["data"]))

                    if frame_idx > 0 and frame_idx % (fps * 5) == 0:
                        log.info(
                            "Captured frame %d / %d (%.1fs) | elapsed=%.1fs",
                            frame_idx, total_frames, t, time.monotonic() - render_t0,
                        )

                cdp.detach()
                context.close()
                browser.close()
        finally:
            ff_proc.stdin.close()

        ret = ff_proc.wait()
        if ret != 0:
            err_tail = ffmpeg_log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise RuntimeError(f"FFmpeg encode failed (exit {ret}):\n{err_tail}")

    log.info("Rendered MP4: %s", out_mp4)


def write_analytics(
    payload: dict[str, Any],
    variant_config: dict[str, str],
    audio_mode: str,
    tts_fallback_voice: str | None,
    tts_error: str | None,
    analytics_path: Path,
) -> None:
    meta = payload["meta"]
    manifest = {
        "reel_id": meta["reel_id"],
        "title": meta["title"],
        "payload_source": meta.get("payload_source", "static"),
        "duration_s": meta["total_duration_s"],
        "beats_count": len(payload["beats"]),
        "variant_seed": variant_config["variant_seed"],
        "layout_variant": variant_config["layout_variant"],
        "blueprint_variant": variant_config["blueprint_variant"],
        "accent_mode": variant_config["accent_mode"],
        "voice": variant_config["voice"],
        "tts_rate": variant_config["tts_rate"],
        "audio_mode": audio_mode,
        "tts_fallback_voice": tts_fallback_voice,
        "tts_error": tts_error,
        "generated_at": datetime.now(AEDT_TZ).isoformat(timespec="seconds"),
    }
    analytics_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log.info("Wrote analytics manifest: %s", analytics_path)


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Build standalone obsidian-dossier Reel.")
    parser.add_argument("--payload", type=Path, default=base_dir / "payload.json")
    parser.add_argument("--template", type=Path, default=base_dir / "template.html")
    parser.add_argument("--out-dir", type=Path, default=base_dir / "out")
    parser.add_argument("--seed", type=str, default=None, help="Optional variant seed (defaults to GITHUB_RUN_NUMBER or reel_id)")
    parser.add_argument("--no-rotate", action="store_true", help="Always render primary payload instead of rotating payload_pool")
    args = parser.parse_args()

    require_binary("ffmpeg")
    require_binary("ffprobe")

    if not args.payload.is_file():
        raise FileNotFoundError(f"Payload not found: {args.payload}")
    if not args.template.is_file():
        raise FileNotFoundError(f"Template not found: {args.template}")

    raw_json = json.loads(args.payload.read_text(encoding="utf-8"))
    payload, variant_config = resolve_seed_and_variant(raw_json, args.seed, args.no_rotate)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = args.out_dir / "reel.mp4"
    out_srt = args.out_dir / "reel.srt"
    out_analytics = args.out_dir / "analytics.json"

    with tempfile.TemporaryDirectory(prefix="reels_engine_") as tmp:
        work_dir = Path(tmp)
        audio_m4a = work_dir / "master_audio.m4a"
        audio_mode, tts_fallback_voice, tts_error = build_audio_and_sync_timeline(
            payload, variant_config, work_dir, audio_m4a
        )
        write_srt(payload["beats"], out_srt)
        render_video_with_playwright(payload, args.template, audio_m4a, out_mp4, work_dir)

    write_analytics(payload, variant_config, audio_mode, tts_fallback_voice, tts_error, out_analytics)
    log.info("Build complete -> %s", args.out_dir)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log.error("Build aborted: %s", exc)
        raise SystemExit(1)

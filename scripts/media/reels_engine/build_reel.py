#!/usr/bin/env python3
"""
Standalone Reels Explainer Engine Builder (the_finalmindset)
Reads payload.json + template.html and renders:
  - out/reel.mp4       (1080x1920, 30fps, H.264 yuv420p, +faststart)
  - out/reel.srt       (beat-synced captions from payload.json vo_line)
  - out/analytics.json (execution manifest with variant telemetry, audio_mode, tts_error)
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any
from zoneinfo import ZoneInfo

AEDT_TZ = ZoneInfo("Australia/Sydney")
ALLOWED_PRIMITIVES = {
    "folio_collapse",
    "conduit_couple",
    "sieve_wipe",
    "blueprint_pullback",
}
LAYOUT_VARIANTS = ["sieve_vertical", "conduit_split", "folio_stack"]
ACCENT_MODES = ["gold_orbital", "crimson_crosshair", "brass_telemetry"]
VOICE_POOL = [
    "en-US-AndrewMultilingualNeural",
    "en-AU-WilliamNeural",
    "en-GB-RyanNeural",
    "en-US-BrianNeural",
]
RATE_POOL = ["+2%", "+5%", "+8%"]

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
    if not (15.0 <= total_dur <= 30.0):
        raise ValueError(f"total_duration_s must be in [15, 30], got {total_dur}")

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

    return data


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
        seed_num = int(seed_source)
        topic_idx = seed_num % len(pool)
    else:
        digest_int = int(hashlib.sha256(seed_source.encode("utf-8")).hexdigest()[:8], 16)
        topic_idx = 0 if no_rotate else (digest_int % len(pool))

    chosen = validate_single_payload(pool[topic_idx])
    reel_id = str(chosen["meta"]["reel_id"])
    variant_seed = hashlib.sha256(f"{reel_id}:{seed_source}".encode("utf-8")).hexdigest()[:12]
    seed_int = int(variant_seed, 16)

    layout_variant = LAYOUT_VARIANTS[seed_int % len(LAYOUT_VARIANTS)]
    accent_mode = ACCENT_MODES[(seed_int >> 4) % len(ACCENT_MODES)]

    # Deterministic voice & slight rate variation around curated neural pool
    configured_voice = str(chosen["audio_config"].get("voice") or "").strip()
    if configured_voice in VOICE_POOL:
        base_voice_idx = VOICE_POOL.index(configured_voice)
    else:
        base_voice_idx = 0

    if seed_source.isdigit() and int(seed_source) == 0:
        voice = VOICE_POOL[base_voice_idx]
        tts_rate = "+5%"
    else:
        voice = VOICE_POOL[(base_voice_idx + (seed_int >> 8)) % len(VOICE_POOL)]
        tts_rate = RATE_POOL[(seed_int >> 12) % len(RATE_POOL)]

    variant_config = {
        "variant_seed": variant_seed,
        "layout_variant": layout_variant,
        "accent_mode": accent_mode,
        "voice": voice,
        "tts_rate": tts_rate,
    }
    chosen["variant_config"] = {
        "variant_seed": variant_seed,
        "layout_variant": layout_variant,
        "accent_mode": accent_mode,
    }

    log.info(
        "Resolved variant | reel_id=%s seed=%s layout=%s accent=%s voice=%s rate=%s",
        reel_id, variant_seed, layout_variant, accent_mode, voice, tts_rate,
    )
    return chosen, variant_config


# ---------------------------------------------------------------------------
# SRT Generation
# ---------------------------------------------------------------------------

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
    for idx, beat in enumerate(beats, start=1):
        start_ts = format_srt_ts(float(beat["start_s"]))
        end_ts = format_srt_ts(float(beat["end_s"]))
        vo_line = str(beat["vo_line"]).strip()
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{vo_line}")

    srt_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    log.info("Wrote SRT sidecar: %s (%d cues)", srt_path, len(blocks))


# ---------------------------------------------------------------------------
# Audio Synthesis + Hardened Per-Beat edge-tts
# ---------------------------------------------------------------------------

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


async def _edge_tts_save(text: str, voice: str, rate: str, out_mp3: Path) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await asyncio.wait_for(communicate.save(str(out_mp3)), timeout=20.0)


def synthesize_edge_tts_track(
    beats: list[dict[str, Any]],
    voice: str,
    tts_rate: str,
    duration_s: float,
    work_dir: Path,
    out_wav: Path,
) -> tuple[bool, str | None]:
    try:
        import edge_tts  # noqa: F401
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        print(f"[TTS] FAIL beat_id=ALL error={err}", flush=True)
        return False, err

    beat_clips: list[tuple[int, Path]] = []

    for beat in beats:
        beat_id = str(beat["id"])
        vo_line = str(beat["vo_line"]).strip()
        if not vo_line:
            continue

        raw_mp3 = work_dir / f"{beat_id}.mp3"
        try:
            asyncio.run(_edge_tts_save(vo_line, voice, tts_rate, raw_mp3))
            if not raw_mp3.is_file() or raw_mp3.stat().st_size == 0:
                raise RuntimeError("edge-tts generated empty audio file")
            tts_dur = probe_duration(raw_mp3)
            print(f"[TTS] OK beat_id={beat_id} duration={tts_dur:.2f}s", flush=True)
        except Exception as exc:
            err = f"beat_id={beat_id}: {type(exc).__name__}: {exc}"
            print(f"[TTS] FAIL beat_id={beat_id} error={type(exc).__name__}: {exc}", flush=True)
            return False, err

        start_ms = int(round(float(beat["start_s"]) * 1000))
        beat_clips.append((start_ms, raw_mp3))

    if not beat_clips:
        err = "No non-empty vo_line entries found in beats"
        print(f"[TTS] FAIL beat_id=ALL error={err}", flush=True)
        return False, err

    inputs = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    filter_parts = [f"[0:a]atrim=0:{duration_s:.3f}[base]"]
    mix_labels = ["[base]"]

    for idx, (delay_ms, clip_path) in enumerate(beat_clips, start=1):
        inputs.extend(["-i", str(clip_path)])
        lbl = f"[v{idx}]"
        delay_filter = f"adelay={delay_ms}|{delay_ms}," if delay_ms > 0 else ""
        filter_parts.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,{delay_filter}anull{lbl}"
        )
        mix_labels.append(lbl)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"atrim=0:{duration_s:.3f}[aout]"
    )
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "pcm_s16le", str(out_wav)]
    run_cmd(cmd, "assemble VO track")
    return True, None


def build_audio_master(
    payload: dict[str, Any],
    variant_config: dict[str, str],
    work_dir: Path,
    out_m4a: Path,
) -> tuple[str, str | None]:
    audio_cfg = payload["audio_config"]
    beats = payload["beats"]
    duration_s = float(payload["meta"]["total_duration_s"])

    bed_wav = work_dir / "bed.wav"
    foley_wav = work_dir / "foley.wav"
    vo_wav = work_dir / "vo.wav"

    bed_type = str(audio_cfg.get("ambient_bed", "obsidian_drone"))
    foley_enabled = bool(audio_cfg.get("foley_enabled", True))
    voice = variant_config["voice"]
    tts_rate = variant_config["tts_rate"]

    synthesize_ambient_bed(bed_type, duration_s, bed_wav)

    if foley_enabled:
        synthesize_foley_track(beats, duration_s, foley_wav)
    else:
        synthesize_ambient_bed("none", duration_s, foley_wav)

    tts_ok, tts_error = synthesize_edge_tts_track(
        beats, voice, tts_rate, duration_s, work_dir, vo_wav
    )

    if tts_ok:
        audio_mode = "edge_tts"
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
    log.info("Audio master built: audio_mode=%s tts_error=%s", audio_mode, tts_error)
    return audio_mode, tts_error


# ---------------------------------------------------------------------------
# Headless Chromium Frame Capture + Direct Pipe to FFmpeg
# ---------------------------------------------------------------------------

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
        "-vcodec", "png",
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
        "Rendering %d frames (%dx%d @ %dfps, %.2fs) via Playwright -> FFmpeg...",
        total_frames, width, height, fps, total_dur,
    )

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
                page.add_init_script(f"window.__REEL_PAYLOAD__ = {json.dumps(payload)};")
                page.goto(template_path.resolve().as_uri(), wait_until="load")
                page.wait_for_function("() => window.__ENGINE_READY__ === true", timeout=15000)

                for frame_idx in range(total_frames):
                    t = min(total_dur, frame_idx / fps)
                    page.evaluate("(sec) => window.setTime(sec)", t)
                    png_bytes = page.screenshot(type="png")
                    ff_proc.stdin.write(png_bytes)

                    if frame_idx > 0 and frame_idx % (fps * 5) == 0:
                        log.info("Captured frame %d / %d (%.1fs)", frame_idx, total_frames, t)

                context.close()
                browser.close()
        finally:
            ff_proc.stdin.close()

        ret = ff_proc.wait()
        if ret != 0:
            err_tail = ffmpeg_log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise RuntimeError(f"FFmpeg encode failed (exit {ret}):\n{err_tail}")

    log.info("Rendered MP4: %s", out_mp4)


# ---------------------------------------------------------------------------
# Analytics Manifest
# ---------------------------------------------------------------------------

def write_analytics(
    payload: dict[str, Any],
    variant_config: dict[str, str],
    audio_mode: str,
    tts_error: str | None,
    analytics_path: Path,
) -> None:
    meta = payload["meta"]
    manifest = {
        "reel_id": meta["reel_id"],
        "title": meta["title"],
        "duration_s": meta["total_duration_s"],
        "beats_count": len(payload["beats"]),
        "variant_seed": variant_config["variant_seed"],
        "layout_variant": variant_config["layout_variant"],
        "accent_mode": variant_config["accent_mode"],
        "voice": variant_config["voice"],
        "tts_rate": variant_config["tts_rate"],
        "audio_mode": audio_mode,
        "tts_error": tts_error,
        "generated_at": datetime.now(AEDT_TZ).isoformat(timespec="seconds"),
    }
    analytics_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log.info("Wrote analytics manifest: %s", analytics_path)


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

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

    write_srt(payload["beats"], out_srt)

    with tempfile.TemporaryDirectory(prefix="reels_engine_") as tmp:
        work_dir = Path(tmp)
        audio_m4a = work_dir / "master_audio.m4a"
        audio_mode, tts_error = build_audio_master(payload, variant_config, work_dir, audio_m4a)
        render_video_with_playwright(payload, args.template, audio_m4a, out_mp4, work_dir)

    write_analytics(payload, variant_config, audio_mode, tts_error, out_analytics)
    log.info("Build complete -> %s", args.out_dir)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log.error("Build aborted: %s", exc)
        raise SystemExit(1)

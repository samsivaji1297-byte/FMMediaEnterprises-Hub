from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
import requests


def resolve_project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts" / "config.py").exists() or (parent / ".github").exists():
            return parent
    return current.parents[2] if len(current.parents) >= 3 else current.parent


PROJECT_ROOT = resolve_project_root()
OUTPUT_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Instagram" / "Reels"

ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_USER_ID = os.getenv("IG_USER_ID")
MAX_IG_HASHTAGS = 5
WATERMARK_BLOCKLIST = ("tiktok", "capcut", "snaptik", "watermark", "repost", "musically")


def get_reel_public_url(video_path: Path) -> str:
    repo_name = os.getenv("GITHUB_REPOSITORY", "samsivaji1297-byte/FMMediaEnterprises-Hub")
    branch = "main"
    relative_path = f"DistributionPlatforms/Instagram/Reels/{video_path.name}"
    return f"https://raw.githubusercontent.com/{repo_name}/{branch}/{relative_path}"


def load_reel_metadata(output_dir: Path) -> dict:
    meta_path = output_dir / "reel_metadata.json"
    if meta_path.exists():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[WARN] Could not parse reel_metadata.json ({exc}); using fallback caption.")
    return {}


def _clean_ig_caption_text(raw_text: str) -> str:
    txt = re.sub(r"[*_`~]+", "", str(raw_text or ""))
    txt = re.sub(r"\b(from\s+the\s+|at\s+the\s+)?link\s+below\b", "link in bio", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _limit_hashtags(raw_hashtags: str, max_tags: int = MAX_IG_HASHTAGS) -> str:
    seen: set[str] = set()
    kept: list[str] = []
    for token in str(raw_hashtags or "").split():
        cleaned = re.sub(r"[^\w#]", "", token)
        if not cleaned.startswith("#") or len(cleaned) <= 1:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        kept.append(cleaned)
        if len(kept) >= max_tags:
            break
    return " ".join(kept)


def _verify_original_non_watermarked_render(video_path: Path, metadata: dict):
    if not video_path.exists():
        raise FileNotFoundError(f"Reel video file not found at: {video_path}")
    file_size = video_path.stat().st_size
    if file_size < 10_000:
        raise ValueError(f"Reel video file appears invalid/too small ({file_size} bytes): {video_path}")

    meta_blob = json.dumps(metadata or {}).lower()
    for marker in WATERMARK_BLOCKLIST:
        if marker in meta_blob:
            raise ValueError(f"Blocked potentially watermarked or non-original render (marker='{marker}').")
    print(f"Verified original non-watermarked render: {video_path.name} ({file_size:,} bytes)")


def build_product_caption_and_comment(metadata: dict) -> tuple[str, str]:
    product = metadata.get("product", "The Compression System")
    theme = metadata.get("theme", "compression")
    cta_mode = metadata.get("cta_mode", "bio")
    script = metadata.get("script", {})
    takeaway = _clean_ig_caption_text(script.get("takeawayText", ""))

    if theme == "protocol" or "protocol" in product.lower() or "tracker" in product.lower():
        lead = takeaway or "90 focused minutes stacked daily beats 10 hours of scattered busywork."
        cta = (
            "Comment FM and I'll send you The 90-Minute Protocol: 30-Day Identity Tracker link."
            if cta_mode == "comment_fm"
            else "Grab The 90-Minute Protocol: 30-Day Identity Tracker at the link in my bio."
        )
        hashtags = _limit_hashtags(
            "#The90MinuteProtocol #30DayIdentityTracker #DeepWork #DailyExecution #IdentityHabits",
            MAX_IG_HASHTAGS,
        )
        comment_msg = (
            "Comment FM and I'll send you The 90-Minute Protocol: 30-Day Identity Tracker."
            if cta_mode == "comment_fm"
            else "Link in my bio for The 90-Minute Protocol: 30-Day Identity Tracker."
        )
    else:
        lead = takeaway or "A shipped 90-minute offer beats a polished draft sitting in your folders."
        cta = (
            "Comment FM and I'll send you The Compression System link."
            if cta_mode == "comment_fm"
            else "Grab The Compression System at the link in my bio."
        )
        hashtags = _limit_hashtags(
            "#TheCompressionSystem #DigitalProducts #90MinuteSprint #SoloBuilder #ShipFast",
            MAX_IG_HASHTAGS,
        )
        comment_msg = (
            "Comment FM to get The Compression System link."
            if cta_mode == "comment_fm"
            else "Link in my bio to grab The Compression System."
        )

    lead_clean = _clean_ig_caption_text(lead)
    cta_clean = _clean_ig_caption_text(cta)
    caption = f"{lead_clean}\n\n{cta_clean}\n\n{hashtags}".strip()
    return caption, _clean_ig_caption_text(comment_msg)


def write_telemetry_summary(metadata: dict, metadata_path: Path, creation_id: str, media_id: str):
    metadata["ig_creation_id"] = creation_id
    metadata["ig_post_id"] = media_id
    metadata["published_at_utc"] = datetime.now(timezone.utc).isoformat()
    if "duration" not in metadata and "duration_sec" in metadata:
        metadata["duration"] = metadata["duration_sec"]
    if "product_focus" not in metadata and "product" in metadata:
        metadata["product_focus"] = metadata["product"]

    try:
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    except Exception:
        pass

    product = metadata.get("product", "unknown")
    product_focus = metadata.get("product_focus") or product
    design_id = metadata.get("design_id", "unknown")
    cta_mode = metadata.get("cta_mode", "unknown")
    angle_id = metadata.get("angle_id", "unknown")
    hook_style = metadata.get("hook_style", "unknown")
    voice = metadata.get("voice", "unknown")
    duration = metadata.get("duration_sec", metadata.get("duration", "unknown"))
    hook_text = metadata.get("script", {}).get("hookText", "")

    print(
        f"[PUBLISHED TELEMETRY] ig_post_id={media_id} design='{design_id}' "
        f"product='{product}' product_focus='{product_focus}' angle_id='{angle_id}' "
        f"hook_style='{hook_style}' cta_mode='{cta_mode}' "
        f"voice='{voice}' duration={duration}s"
    )

    summary_file = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_file:
        lines = [
            "### Instagram Reel Published — Telemetry Log",
            "| Field | Value |",
            "|---|---|",
            f"| **IG Post ID** | `{media_id}` |",
            f"| **Product** | {product} |",
            f"| **Product Focus** | {product_focus} |",
            f"| **Design Engine** | `{design_id}` |",
            f"| **Angle ID** | `{angle_id}` |",
            f"| **Hook Style** | `{hook_style}` |",
            f"| **CTA Mode** | `{cta_mode}` |",
            f"| **Voice** | `{voice}` |",
            f"| **Duration** | {duration}s |",
            f"| **Hook Line** | {hook_text} |",
            "",
        ]
        try:
            with open(summary_file, "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        except Exception:
            pass


def ensure_url_accessible(url: str, max_retries: int = 12, delay: int = 5):
    print(f"Verifying public availability of CDN video URL: {url}")
    for attempt in range(1, max_retries + 1):
        try:
            res = requests.head(url, timeout=10)
            if res.status_code == 200 and int(res.headers.get("Content-Length", 0)) > 1000:
                print("CDN URL verified and ready for Meta ingestion.")
                return True
        except Exception:
            pass
        print(f"Waiting for GitHub CDN propagation... (Attempt {attempt}/{max_retries})")
        time.sleep(delay)
    raise TimeoutError(f"Video URL failed to propagate on GitHub CDN: {url}")


def wait_for_reel_ready(creation_id: str, max_attempts: int = 15, delay_seconds: int = 10):
    status_url = f"https://graph.facebook.com/v19.0/{creation_id}"
    params = {"fields": "status_code,status", "access_token": ACCESS_TOKEN}

    for attempt in range(1, max_attempts + 1):
        res = requests.get(status_url, params=params, timeout=15).json()
        status_code = res.get("status_code")
        if status_code == "FINISHED":
            print("Meta Reel processing completed successfully.")
            return True
        elif status_code == "ERROR":
            raise Exception(f"Meta Reel processing failed: {res}")
        print(f"Meta Reel container processing... ({attempt}/{max_attempts})")
        time.sleep(delay_seconds)
    raise TimeoutError("Reel container processing timed out on Meta servers.")


def publish_reel_to_ig():
    if not ACCESS_TOKEN or not IG_USER_ID:
        raise ValueError("IG_ACCESS_TOKEN or IG_USER_ID environment variables are missing.")

    video_path = OUTPUT_DIR / "output-reel.mp4"
    metadata = load_reel_metadata(OUTPUT_DIR)
    _verify_original_non_watermarked_render(video_path, metadata)

    caption, comment_msg = build_product_caption_and_comment(metadata)

    video_url = get_reel_public_url(video_path)
    ensure_url_accessible(video_url)

    container_url = f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media"
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "thumb_offset": "0",
        "access_token": ACCESS_TOKEN,
    }

    print("Initiating Meta Reel container creation...")
    response = {}
    for attempt in range(1, 4):
        response = requests.post(container_url, data=payload, timeout=30).json()
        if "id" in response:
            break
        print(f"Transient Meta API error encountered. Retrying in 10s... (Attempt {attempt}/3)")
        time.sleep(10)

    if "id" not in response:
        raise Exception(f"Failed to create Reel container after 3 attempts: {response}")

    creation_id = response["id"]
    wait_for_reel_ready(creation_id)

    print("Waiting 10s for Meta media container to stabilize...")
    time.sleep(10)

    publish_url = f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media_publish"
    publish_payload = {"creation_id": creation_id, "access_token": ACCESS_TOKEN}

    publish_response = requests.post(publish_url, data=publish_payload, timeout=30).json()
    if "id" not in publish_response:
        raise Exception(f"Failed to publish Reel: {publish_response}")

    published_media_id = publish_response["id"]
    print(f"Successfully published Instagram Reel! Post ID: {published_media_id}")

    write_telemetry_summary(metadata, OUTPUT_DIR / "reel_metadata.json", creation_id, published_media_id)

    comment_url = f"https://graph.facebook.com/v19.0/{published_media_id}/comments"
    comment_payload = {
        "message": comment_msg,
        "access_token": ACCESS_TOKEN,
    }
    try:
        comment_response = requests.post(comment_url, data=comment_payload, timeout=15).json()
        if "id" in comment_response:
            print(f"Successfully posted engagement comment! Comment ID: {comment_response['id']}")
        else:
            print(f"[INFO] Skipped/unauthorized engagement comment: {comment_response}")
    except Exception as exc:
        print(f"[INFO] Engagement comment skipped due to error: {exc}")


if __name__ == "__main__":
    publish_reel_to_ig()

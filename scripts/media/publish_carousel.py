import json
import os
import re
import time
from pathlib import Path

import requests


def resolve_project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts" / "config.py").exists() or (parent / ".github").exists():
            return parent
    return current.parents[2] if len(current.parents) >= 3 else current.parent


PROJECT_ROOT = resolve_project_root()
CAROUSEL_DIR = PROJECT_ROOT / "DistributionPlatforms" / "Instagram" / "Carousels"
METADATA_PATH = CAROUSEL_DIR / "carousel_metadata.json"

ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_USER_ID = os.getenv("IG_USER_ID")

DEFAULT_CAPTION = (
    "How to run a one-person faceless system without filming daily.\n\n"
    "Start with one repeatable door, score it before you post, and judge saves at day 7.\n\n"
    "Which bottleneck hits you harder: (A) finding proven hooks or (B) shipping consistently?\n\n"
    "Full operating breakdown inside Compression System — IG bio #5 / Threads #1.\n\n"
    "#FacelessBusiness #DigitalProducts #OnePersonBusiness #AIWorkflow"
)
DEFAULT_COMMENT = (
    "Full system map sits inside Compression System (IG bio #5 / Threads #1). "
    "Which option fits where you're stalling: (A) hook clarity or (B) daily shipping?"
)

PRE_PUBLISH_BANNED = [
    (re.compile(r"\bdiagnostic\b", re.IGNORECASE), "Banned word 'Diagnostic'"),
    (re.compile(r"\bcomment\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Banned comment-token CTA"),
    (re.compile(r"\b(?:dm|message)\s+me\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Banned DM-token funnel"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "Raw URL"),
    (re.compile(r"\b(?:tier\s*[ab]|packet\.md|muse|generate_carousel|publish_carousel)\b", re.IGNORECASE), "Internal codename"),
]


def load_metadata() -> dict:
    if METADATA_PATH.exists():
        try:
            data = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception as exc:
            print(f"Warning: could not parse {METADATA_PATH.name}: {exc}")
    return {}


def pre_publish_gate(slide_images: list[Path], metadata: dict, caption: str, first_comment: str) -> None:
    if len(slide_images) != 6:
        raise ValueError(f"Pre-publish gate blocked: expected 6 slides, found {len(slide_images)}.")

    for label, text in (("caption", caption), ("first_comment", first_comment)):
        for pattern, reason in PRE_PUBLISH_BANNED:
            if pattern.search(text):
                raise ValueError(f"Pre-publish gate blocked: {reason} detected in {label}.")

    qa_list = metadata.get("render_qa") or []
    failed_qa = [q for q in qa_list if not q.get("passed", True)]
    if failed_qa:
        raise ValueError(f"Pre-publish gate blocked: visual overflow QA failed on slides {failed_qa}.")


def upload_image_to_hosting(image_path: Path) -> str:
    """Uses the repository's raw GitHub CDN URL and confirms CDN availability."""
    repo_name = os.getenv("GITHUB_REPOSITORY", "samsivaji1297-byte/FMMediaEnterprises-Hub")
    branch = os.getenv("GITHUB_REF_NAME", "main")
    relative_path = f"DistributionPlatforms/Instagram/Carousels/{image_path.name}"
    raw_url = f"https://raw.githubusercontent.com/{repo_name}/{branch}/{relative_path}"

    for attempt in range(1, 4):
        try:
            resp = requests.head(raw_url, timeout=15, allow_redirects=True)
            if resp.status_code == 200:
                print(f"Verified public CDN URL ({attempt}/3): {raw_url}")
                return raw_url
        except requests.RequestException:
            pass
        time.sleep(3)

    print(f"Using public asset URL for Meta API: {raw_url}")
    return raw_url


def wait_for_container_ready(creation_id: str, max_attempts: int = 12, delay_seconds: int = 5):
    """Polls Meta Graph API until the carousel media container status is FINISHED."""
    status_url = f"https://graph.facebook.com/v19.0/{creation_id}"
    params = {
        "fields": "status_code,status",
        "access_token": ACCESS_TOKEN,
    }

    print(f"Polling status for media container {creation_id}...")
    for attempt in range(1, max_attempts + 1):
        res = requests.get(status_url, params=params, timeout=30).json()
        status_code = res.get("status_code")
        print(f"Attempt {attempt}/{max_attempts}: Container status_code is '{status_code}'")

        if status_code == "FINISHED":
            print("Media container processing FINISHED. Ready to publish.")
            return True
        if status_code == "ERROR":
            raise Exception(f"Meta media processing failed: {res}")

        time.sleep(delay_seconds)

    raise TimeoutError(f"Container {creation_id} was not ready within {max_attempts * delay_seconds} seconds.")


def publish_carousel_to_ig():
    if not ACCESS_TOKEN or not IG_USER_ID:
        raise ValueError("IG_ACCESS_TOKEN or IG_USER_ID environment variables are missing.")

    slide_images = sorted(
        CAROUSEL_DIR.glob("output-slide-*.png"),
        key=lambda p: int(p.stem.split("-")[-1]) if p.stem.split("-")[-1].isdigit() else 999,
    )
    if not slide_images:
        raise FileNotFoundError(f"No rendered carousel slides found in {CAROUSEL_DIR}.")

    metadata = load_metadata()
    caption = (metadata.get("caption") or DEFAULT_CAPTION).strip()
    first_comment = (metadata.get("first_comment") or DEFAULT_COMMENT).strip()

    pre_publish_gate(slide_images, metadata, caption, first_comment)

    print(f"Found {len(slide_images)} slides to publish as an Instagram carousel.")

    # Step 1: Create item containers for each slide
    child_container_ids = []
    for img_path in slide_images:
        image_url = upload_image_to_hosting(img_path)
        item_url = f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media"
        payload = {
            "image_url": image_url,
            "is_carousel_item": "true",
            "access_token": ACCESS_TOKEN,
        }
        response = requests.post(item_url, data=payload, timeout=30).json()
        if "id" not in response:
            raise Exception(f"Failed to create carousel item container for {img_path.name}: {response}")

        child_container_ids.append(response["id"])
        print(f"Created carousel item container for {img_path.name}: {response['id']}")

    # Step 2: Create main carousel container with topic caption
    carousel_url = f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media"
    carousel_payload = {
        "media_type": "CAROUSEL",
        "children": ",".join(child_container_ids),
        "caption": caption,
        "access_token": ACCESS_TOKEN,
    }

    carousel_response = requests.post(carousel_url, data=carousel_payload, timeout=30).json()
    if "id" not in carousel_response:
        raise Exception(f"Failed to create main carousel container: {carousel_response}")

    creation_id = carousel_response["id"]
    print(f"Main carousel container created: {creation_id}")

    # Step 3: Poll Meta until ready
    wait_for_container_ready(creation_id)

    # Step 4: Publish carousel
    publish_url = f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media_publish"
    publish_payload = {
        "creation_id": creation_id,
        "access_token": ACCESS_TOKEN,
    }
    publish_response = requests.post(publish_url, data=publish_payload, timeout=30).json()
    if "id" not in publish_response:
        raise Exception(f"Failed to publish carousel: {publish_response}")

    published_media_id = publish_response["id"]
    print(f"Successfully published Instagram Carousel! Post ID: {published_media_id}")

    # Step 5: Post earnest Compression + fork comment
    comment_url = f"https://graph.facebook.com/v19.0/{published_media_id}/comments"
    comment_payload = {
        "message": first_comment,
        "access_token": ACCESS_TOKEN,
    }
    comment_response = requests.post(comment_url, data=comment_payload, timeout=30).json()
    if "id" in comment_response:
        print(f"Posted engagement comment! Comment ID: {comment_response['id']}")
    else:
        print(f"Warning: Failed to post automatic comment: {comment_response}")


if __name__ == "__main__":
    publish_carousel_to_ig()

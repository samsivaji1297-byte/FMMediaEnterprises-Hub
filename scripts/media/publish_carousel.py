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
GRAPH_API_VERSION = os.getenv("IG_GRAPH_API_VERSION", "v27.0")
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

DEFAULT_CAPTION = (
    "How to create products people pay for.\n\n"
    "People don't pay for information. They pay to have what they didn't have.\n\n"
    "Find the gap. Run the 10 prompts. Build it in 90 minutes. Put it where people can pay for it.\n\n"
    "Full system in bio.\n\n"
    "What product have you been sitting on?\n\n"
    "#DigitalProducts #FacelessBusiness #AIWorkflow #OnePersonBusiness"
)
DEFAULT_COMMENT = (
    "Full system in bio. Which part slows you down more right now: picking the gap or shipping?"
)

# Allows real public tools (Claude, ChatGPT, Gumroad).
# Blocks internal codenames, comment/DM token bait, raw URLs, prices, and income claims.
PRE_PUBLISH_BANNED = [
    (re.compile(r"\bdiagnostic\b", re.IGNORECASE), "Banned word 'Diagnostic'"),
    (re.compile(r"\bcomment\s+[\"']?[a-z0-9_-]{2,}[\"']?(?:\s+(?:below|to get|for))?", re.IGNORECASE), "Banned comment-token CTA"),
    (re.compile(r"\b(?:dm|message)\s+me\s+[\"']?[a-z0-9_-]{2,}[\"']?", re.IGNORECASE), "Banned DM-token funnel"),
    (re.compile(r"\b(?:drop|type)\s+[\"'][a-z0-9_-]+[\"']", re.IGNORECASE), "Banned keyword-drop token"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "Raw URL"),
    (re.compile(r"\b(?:tier\s*[ab]|packet\.md|muse|generate_carousel|publish_carousel|groq|gemini|llama|gpt-oss)\b", re.IGNORECASE), "Internal codename"),
    (re.compile(r"(?:make|earn|made|revenue|income|profit)\s*(?:of\s*)?\$\s*\d+|\b(?:six|seven|6|7)[-\s]figures?\b|\b\d+k\s*/\s*mo(?:nth)?\b|\bguaranteed\s+income\b", re.IGNORECASE), "Income claim"),
    (re.compile(r"(?:only|just|for|price|cost|buy|join)\s+\$\s*\d+|\$\s*\d+(?:\.\d{2})?\s*(?:/mo|per\s+month|usd|aud)\b|[£€]\s*\d+", re.IGNORECASE), "Price reference"),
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


def collect_slide_files(metadata: dict) -> list[Path]:
    """
    Collects slides 1..N in exact order, preferring output-slide-1.mp4 when present
    and falling back to output-slide-1.png.
    """
    asset_list = (metadata.get("assets") or {}).get("slides") or []
    if asset_list:
        resolved = [CAROUSEL_DIR / name for name in asset_list if (CAROUSEL_DIR / name).exists()]
        if 5 <= len(resolved) <= 6:
            return resolved

    slides: list[Path] = []
    for idx in range(1, 7):
        mp4 = CAROUSEL_DIR / f"output-slide-{idx}.mp4"
        png = CAROUSEL_DIR / f"output-slide-{idx}.png"
        if idx == 1 and mp4.exists():
            slides.append(mp4)
        elif png.exists():
            slides.append(png)
    return slides


def pre_publish_gate(slide_files: list[Path], metadata: dict, caption: str, first_comment: str) -> None:
    if not (5 <= len(slide_files) <= 6):
        raise ValueError(f"Pre-publish gate blocked: expected 5-6 slides, found {len(slide_files)}.")

    for label, text in (("caption", caption), ("first_comment", first_comment)):
        for pattern, reason in PRE_PUBLISH_BANNED:
            if pattern.search(text):
                raise ValueError(f"Pre-publish gate blocked: {reason} detected in {label}.")

    qa_list = metadata.get("render_qa") or []
    failed_qa = [q for q in qa_list if not q.get("passed", True)]
    if failed_qa:
        raise ValueError(f"Pre-publish gate blocked: visual overflow QA failed on slides {failed_qa}.")


def resolve_public_asset_url(asset_path: Path, cache_buster: str) -> str:
    """Uses the repository's raw GitHub CDN URL with cache-busting query string."""
    repo_name = os.getenv("GITHUB_REPOSITORY", "samsivaji1297-byte/FMMediaEnterprises-Hub")
    branch = os.getenv("GITHUB_REF_NAME", "main")
    relative_path = f"DistributionPlatforms/Instagram/Carousels/{asset_path.name}"
    clean_url = f"https://raw.githubusercontent.com/{repo_name}/{branch}/{relative_path}"
    busted_url = f"{clean_url}?v={cache_buster}"

    for attempt in range(1, 4):
        try:
            resp = requests.head(clean_url, timeout=15, allow_redirects=True)
            if resp.status_code == 200:
                print(f"Verified public CDN URL ({attempt}/3): {busted_url}")
                return busted_url
        except requests.RequestException:
            pass
        time.sleep(3)

    print(f"Using public asset URL for Meta API: {busted_url}")
    return busted_url


def wait_for_container_ready(creation_id: str, max_attempts: int = 24, delay_seconds: int = 5):
    """Polls Meta Graph API until a media container status is FINISHED."""
    status_url = f"{GRAPH_BASE}/{creation_id}"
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
            print("Media container processing FINISHED. Ready to proceed.")
            return True
        if status_code == "ERROR":
            raise Exception(f"Meta media processing failed: {res}")

        time.sleep(delay_seconds)

    raise TimeoutError(f"Container {creation_id} was not ready within {max_attempts * delay_seconds} seconds.")


def publish_carousel_to_ig():
    if not ACCESS_TOKEN or not IG_USER_ID:
        raise ValueError("IG_ACCESS_TOKEN or IG_USER_ID environment variables are missing.")

    metadata = load_metadata()
    slide_files = collect_slide_files(metadata)
    if not slide_files:
        raise FileNotFoundError(f"No rendered carousel slides found in {CAROUSEL_DIR}.")

    caption = (metadata.get("caption") or DEFAULT_CAPTION).strip()
    first_comment = (metadata.get("first_comment") or DEFAULT_COMMENT).strip()

    pre_publish_gate(slide_files, metadata, caption, first_comment)

    cache_buster = os.getenv("GITHUB_SHA", str(int(time.time())))[:12]
    print(f"Found {len(slide_files)} slides to publish: {[p.name for p in slide_files]}")

    # Step 1: Create child item containers (supporting MP4 video cover + PNG slides)
    child_container_ids = []
    for asset_path in slide_files:
        asset_url = resolve_public_asset_url(asset_path, cache_buster)
        item_url = f"{GRAPH_BASE}/{IG_USER_ID}/media"
        is_video = asset_path.suffix.lower() == ".mp4"

        if is_video:
            payload = {
                "media_type": "VIDEO",
                "video_url": asset_url,
                "is_carousel_item": "true",
                "access_token": ACCESS_TOKEN,
            }
        else:
            payload = {
                "image_url": asset_url,
                "is_carousel_item": "true",
                "access_token": ACCESS_TOKEN,
            }

        response = requests.post(item_url, data=payload, timeout=30).json()
        if "id" not in response:
            raise Exception(f"Failed to create carousel item container for {asset_path.name}: {response}")

        child_id = response["id"]
        print(f"Created {'VIDEO' if is_video else 'IMAGE'} item container for {asset_path.name}: {child_id}")

        # Video child containers encode asynchronously and must reach FINISHED before bundling
        if is_video:
            wait_for_container_ready(child_id, max_attempts=30, delay_seconds=5)

        child_container_ids.append(child_id)

    # Step 2: Create main carousel container with topic caption
    carousel_url = f"{GRAPH_BASE}/{IG_USER_ID}/media"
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
    publish_url = f"{GRAPH_BASE}/{IG_USER_ID}/media_publish"
    publish_payload = {
        "creation_id": creation_id,
        "access_token": ACCESS_TOKEN,
    }
    publish_response = requests.post(publish_url, data=publish_payload, timeout=30).json()
    if "id" not in publish_response:
        raise Exception(f"Failed to publish carousel: {publish_response}")

    published_media_id = publish_response["id"]
    print(f"Successfully published Instagram Carousel! Post ID: {published_media_id}")

    # Step 5: Post follow-up comment
    comment_url = f"{GRAPH_BASE}/{published_media_id}/comments"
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

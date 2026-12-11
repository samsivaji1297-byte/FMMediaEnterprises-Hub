from datetime import datetime, timezone
import json
import xml.etree.ElementTree as ET
from pathlib import Path


DEFAULT_MIN_FLOOR = 17


class GuardrailError(RuntimeError):
    """Raised when a proposed write would shrink or drop live catalog/sitemap entries."""


def _entry_key(entry: dict) -> str:
    if not isinstance(entry, dict):
        return ""
    raw = entry.get("slug") or entry.get("id") or entry.get("url") or ""
    return str(raw).strip()


def load_existing_registry(registry_path: str = "tools/registry.json") -> list[dict]:
    path = Path(registry_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GuardrailError(f"Invalid JSON in {registry_path}: {exc}") from exc

    if isinstance(data, dict):
        if isinstance(data.get("utilities"), list):
            return [item for item in data["utilities"] if isinstance(item, dict)]
        if isinstance(data.get("tools"), list):
            return [item for item in data["tools"] if isinstance(item, dict)]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]

    raise GuardrailError(
        f"Unrecognized registry structure in {registry_path}: expected object with 'utilities' list."
    )


def extract_registry_slugs(entries: list[dict]) -> set[str]:
    slugs = set()
    for item in entries:
        key = _entry_key(item)
        if key:
            slugs.add(key)
    return slugs


def merge_registry_entries(existing_entries: list[dict], incoming_entries: list[dict]) -> list[dict]:
    """Additively merge incoming entries while preserving all existing entries by slug/id/url."""
    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    merged_by_key = {}
    ordered_keys = []

    for entry in existing_entries:
        key = _entry_key(entry)
        if not key:
            continue
        item = dict(entry)
        if not item.get("created_at"):
            item["created_at"] = now_iso
        if key not in merged_by_key:
            ordered_keys.append(key)
        merged_by_key[key] = item

    for entry in incoming_entries:
        key = _entry_key(entry)
        if not key:
            continue
        if key not in merged_by_key:
            item = dict(entry)
            if not item.get("created_at"):
                item["created_at"] = now_iso
            ordered_keys.append(key)
            merged_by_key[key] = item
        else:
            existing_item = merged_by_key[key]
            preserved_created_at = existing_item.get("created_at") or now_iso
            was_pinned = bool(existing_item.get("pinned"))
            updated = dict(existing_item)
            updated.update({k: v for k, v in entry.items() if v is not None})
            updated["created_at"] = preserved_created_at
            if was_pinned:
                updated["pinned"] = True
            merged_by_key[key] = updated

    return [merged_by_key[k] for k in ordered_keys]


def guarded_write_registry(
    candidate_entries: list[dict],
    registry_path: str = "tools/registry.json",
    min_floor: int = DEFAULT_MIN_FLOOR,
    preserve_container_dict: bool = True,
) -> dict:
    clean_candidates = []
    seen_keys = set()
    for entry in candidate_entries:
        key = _entry_key(entry)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        clean_candidates.append(dict(entry))

    existing_entries = load_existing_registry(registry_path)
    existing_count = len(existing_entries)
    candidate_count = len(clean_candidates)

    if candidate_count < min_floor:
        raise GuardrailError(
            f"BLOCKED registry write: candidate count ({candidate_count}) is below minimum floor ({min_floor})."
        )

    if existing_count > 0 and candidate_count < existing_count:
        raise GuardrailError(
            f"BLOCKED registry write: candidate count ({candidate_count}) is smaller than existing count ({existing_count})."
        )

    existing_slugs = extract_registry_slugs(existing_entries)
    candidate_slugs = extract_registry_slugs(clean_candidates)
    missing_slugs = sorted(existing_slugs - candidate_slugs)
    if missing_slugs:
        raise GuardrailError(
            f"BLOCKED registry write: would drop {len(missing_slugs)} existing slugs: {missing_slugs[:10]}"
        )

    path = Path(registry_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if preserve_container_dict:
        payload = {
            "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "count": candidate_count,
            "utilities": clean_candidates,
        }
    else:
        payload = clean_candidates

    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary = {
        "status": "PASS",
        "existing_registry_count": existing_count,
        "written_registry_count": candidate_count,
        "preserved_slugs": len(existing_slugs),
    }
    print(f"[GUARDRAIL PASS] Registry updated: {summary}")
    return summary


def load_existing_sitemap_urls(sitemap_path: str = "sitemap.xml") -> list[str]:
    path = Path(sitemap_path)
    if not path.exists():
        return []
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        raise GuardrailError(f"Invalid XML in {sitemap_path}: {exc}") from exc

    root = tree.getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    seen = set()
    for loc in root.findall(".//sm:url/sm:loc", ns):
        if loc.text and loc.text.strip():
            val = loc.text.strip()
            if val not in seen:
                seen.add(val)
                urls.append(val)
    if not urls:
        for loc in root.findall(".//loc"):
            if loc.text and loc.text.strip():
                val = loc.text.strip()
                if val not in seen:
                    seen.add(val)
                    urls.append(val)
    return urls


def guarded_write_sitemap(
    candidate_urls: list[str],
    sitemap_path: str = "sitemap.xml",
    min_floor: int = DEFAULT_MIN_FLOOR,
) -> dict:
    cleaned_urls = []
    seen = set()
    for u in candidate_urls:
        u_clean = str(u).strip()
        if u_clean and u_clean not in seen:
            seen.add(u_clean)
            cleaned_urls.append(u_clean)

    existing_urls = load_existing_sitemap_urls(sitemap_path)
    existing_count = len(existing_urls)
    candidate_count = len(cleaned_urls)

    if candidate_count < min_floor:
        raise GuardrailError(
            f"BLOCKED sitemap write: candidate URL count ({candidate_count}) is below minimum floor ({min_floor})."
        )

    if existing_count > 0 and candidate_count < existing_count:
        raise GuardrailError(
            f"BLOCKED sitemap write: candidate URL count ({candidate_count}) is smaller than existing count ({existing_count})."
        )

    missing_urls = sorted(set(existing_urls) - set(cleaned_urls))
    if missing_urls:
        raise GuardrailError(
            f"BLOCKED sitemap write: would drop {len(missing_urls)} existing URLs: {missing_urls[:10]}"
        )

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u in cleaned_urls:
        escaped = (
            u.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;")
        )
        lines.extend([
            "  <url>",
            f"    <loc>{escaped}</loc>",
            f"    <lastmod>{today}</lastmod>",
            "    <changefreq>weekly</changefreq>",
            "  </url>",
        ])
    lines.append("</urlset>")

    Path(sitemap_path).write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {
        "status": "PASS",
        "existing_sitemap_urls": existing_count,
        "written_sitemap_urls": candidate_count,
    }
    print(f"[GUARDRAIL PASS] Sitemap updated: {summary}")
    return summary

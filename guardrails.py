import json
import xml.etree.ElementTree as ET
from pathlib import Path


class GuardrailError(RuntimeError):
    """Raised when a proposed write would shrink or drop live catalog/sitemap entries."""


def load_existing_registry(registry_path: str = "tools/registry.json") -> list[dict]:
    path = Path(registry_path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "tools" in data and isinstance(data["tools"], list):
        return data["tools"]
    if isinstance(data, list):
        return data
    raise GuardrailError(f"Unrecognized registry structure in {registry_path}")


def extract_registry_slugs(entries: list[dict]) -> set[str]:
    slugs = set()
    for item in entries:
        if isinstance(item, dict):
            slug = item.get("slug") or item.get("id") or item.get("url")
            if slug:
                slugs.add(str(slug).strip())
    return slugs


def merge_registry_entries(existing_entries: list[dict], incoming_entries: list[dict]) -> list[dict]:
    """Additively merge incoming entries while preserving all existing entries by slug/id."""
    merged_by_key = {}
    ordered_keys = []

    for entry in existing_entries:
        key = str(entry.get("slug") or entry.get("id") or entry.get("url") or id(entry)).strip()
        if key not in merged_by_key:
            ordered_keys.append(key)
        merged_by_key[key] = entry

    for entry in incoming_entries:
        key = str(entry.get("slug") or entry.get("id") or entry.get("url") or id(entry)).strip()
        if key not in merged_by_key:
            ordered_keys.append(key)
            merged_by_key[key] = entry
        else:
            # Update metadata if present, while keeping existing fields intact
            updated = dict(merged_by_key[key])
            updated.update({k: v for k, v in entry.items() if v is not None})
            merged_by_key[key] = updated

    return [merged_by_key[k] for k in ordered_keys]


def guarded_write_registry(
    candidate_entries: list[dict],
    registry_path: str = "tools/registry.json",
    min_floor: int = 15,
    preserve_container_dict: bool = True,
) -> dict:
    existing_entries = load_existing_registry(registry_path)
    existing_count = len(existing_entries)
    candidate_count = len(candidate_entries)

    if candidate_count < min_floor:
        raise GuardrailError(
            f"BLOCKED registry write: candidate count ({candidate_count}) is below minimum floor ({min_floor})."
        )

    if existing_count > 0 and candidate_count < existing_count:
        raise GuardrailError(
            f"BLOCKED registry write: candidate count ({candidate_count}) is smaller than existing count ({existing_count})."
        )

    existing_slugs = extract_registry_slugs(existing_entries)
    candidate_slugs = extract_registry_slugs(candidate_entries)
    missing_slugs = sorted(existing_slugs - candidate_slugs)
    if missing_slugs:
        raise GuardrailError(
            f"BLOCKED registry write: would drop {len(missing_slugs)} existing slugs: {missing_slugs[:10]}"
        )

    path = Path(registry_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {"tools": candidate_entries} if preserve_container_dict else candidate_entries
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
    tree = ET.parse(path)
    root = tree.getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    for loc in root.findall(".//sm:url/sm:loc", ns):
        if loc.text and loc.text.strip():
            urls.append(loc.text.strip())
    if not urls:
        for loc in root.findall(".//loc"):
            if loc.text and loc.text.strip():
                urls.append(loc.text.strip())
    return urls


def guarded_write_sitemap(
    candidate_urls: list[str],
    sitemap_path: str = "sitemap.xml",
    min_floor: int = 15,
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
        lines.append(f"  <url><loc>{escaped}</loc></url>")
    lines.append("</urlset>")

    Path(sitemap_path).write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {
        "status": "PASS",
        "existing_sitemap_urls": existing_count,
        "written_sitemap_urls": candidate_count,
    }
    print(f"[GUARDRAIL PASS] Sitemap updated: {summary}")
    return summary

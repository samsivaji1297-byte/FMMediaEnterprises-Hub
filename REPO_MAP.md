# REPO_MAP.md — Automated System, Flow & Provenance Architecture
> Auto-generated on `2026-12-12 11:37 AEDT` | **9** Workflows | **13** Python Scripts (`8,073` lines) | Root HTML: `1,073` lines

## 1. Health & Broken-Reference Audit
- [!] **Broken Root HTML Link:** `index.html` links to `/FMMediaEnterprises-Hub/partners/` (target not found)
- **Pages Not Linked in Root `index.html` (56):** `/tools/90-minute-block-yield-scorecard/`, `/tools/change-mindset-for-success-diagnostic/`, `/tools/cook-self-improvement-system-diagnostic/`, `/tools/deep-work-flow-analyzer/`, `/tools/deep-work-space-audit/`, `/tools/digital-product-automation-analyzer/`, `/tools/digital-product-launch-scorecard/`, `/tools/digital-product-pricing-analyzer/`, `/tools/digital-product-profit-analyzer/`, `/tools/digital-product-revenue-calculator/` (+46 more)

## 2. End-to-End Execution & Data Flow
```mermaid
flowchart LR
    N0["arepo-inventory.yml<br/>(cron(0 21 * * *), manual)"]
    N1["blogger_pipeline.yml<br/>(cron(15 22 * * *, 15 10 * * *), manual)"]
    N2["scripts/publishing/stage_and_transform.py"]
    N1 --> N2
    N3["scripts/publishing/publish_to_blogger.py"]
    N1 --> N3
    N4["download_reel.yml<br/>(manual)"]
    N5["openrouter-test.yml<br/>(manual)"]
    N6["publishinstagramcarouselengine.yml<br/>(cron(23 */2 * * *), manual)"]
    N7["scripts/media/generate_carousel.py"]
    N6 --> N7
    N8["scripts/media/publish_carousel.py"]
    N6 --> N8
    N9["publishreelengine.yml<br/>(cron(41 * * * *), manual)"]
    N10["scripts/media/generate_reel.py"]
    N9 --> N10
    N11["scripts/media/publish_reel.py"]
    N9 --> N11
    N12["research_pipeline.yml<br/>(cron(0 9 * * *), manual)"]
    N13["research_engine.py"]
    N12 --> N13
    N14["traffic_harvester.yml<br/>(cron(0 2 * * *), manual)"]
    N15["scripts/traffic/demand_harvester.py"]
    N14 --> N15
    N16["scripts/traffic/matrix_compiler.py"]
    N14 --> N16
    N17["scripts/traffic/wiki_compiler.py"]
    N14 --> N17
    N18["scripts/traffic/syndicator.py"]
    N14 --> N18
    N19["update_repo_map.yml<br/>(manual, push)"]
    N20["scripts/core/generate_repo_map.py"]
    N19 --> N20
    N21["scripts/config.py"]
    N20["scripts/core/generate_repo_map.py"]
    N7["scripts/media/generate_carousel.py"]
    N7 -.->|imports| N21
    N10["scripts/media/generate_reel.py"]
    N10 -.->|imports| N21
    N8["scripts/media/publish_carousel.py"]
    N11["scripts/media/publish_reel.py"]
    N3["scripts/publishing/publish_to_blogger.py"]
    N3 -.->|imports| N21
    N2["scripts/publishing/stage_and_transform.py"]
    N2 -.->|imports| N21
    N15["scripts/traffic/demand_harvester.py"]
    N22(["validated_demand.json"])
    N15 ==>|writes| N22
    N23["scripts/traffic/guardrails.py"]
    N16["scripts/traffic/matrix_compiler.py"]
    N16 -.->|imports| N23
    N24(["robots.txt"])
    N16 ==>|writes| N24
    N22(["validated_demand.json"])
    N22 ==>|reads| N16
    N18["scripts/traffic/syndicator.py"]
    N25(["syndication_log.json"])
    N18 ==>|writes| N25
    N26(["llms.txt"])
    N26 ==>|reads| N18
    N25(["syndication_log.json"])
    N25 ==>|reads| N18
    N17["scripts/traffic/wiki_compiler.py"]
    N26(["llms.txt"])
    N17 ==>|writes| N26
    N27(["sitemap.xml"])
    N17 ==>|writes| N27
    N26(["llms.txt"])
    N26 ==>|reads| N17
    N27(["sitemap.xml"])
    N27 ==>|reads| N17
    N28(["tools/registry.json"])
    N28 ==>|reads| N17
```

## 3. GitHub Actions Workflows (`.github/workflows/`)
| Workflow | Trigger | Executes | Secrets Used |
| :--- | :--- | :--- | :--- |
| `.github/workflows/arepo-inventory.yml` | cron(0 21 * * *), manual | — | — |
| `.github/workflows/blogger_pipeline.yml` | cron(15 22 * * *, 15 10 * * *), manual | `scripts/publishing/stage_and_transform.py`, `scripts/publishing/publish_to_blogger.py` | `BLOGGER_BLOG_ID`, `BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`, `GEMINI_API_KEY`, `GROQ_API_KEY` |
| `.github/workflows/download_reel.yml` | manual | — | — |
| `.github/workflows/openrouter-test.yml` | manual | — | `OPENROUTER_API_KEY` |
| `.github/workflows/publishinstagramcarouselengine.yml` | cron(23 */2 * * *), manual | `scripts/media/generate_carousel.py`, `scripts/media/publish_carousel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/publishreelengine.yml` | cron(41 * * * *), manual | `scripts/media/generate_reel.py`, `scripts/media/publish_reel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/research_pipeline.yml` | cron(0 9 * * *), manual | `research_engine.py` | — |
| `.github/workflows/traffic_harvester.yml` | cron(0 2 * * *), manual | `scripts/traffic/demand_harvester.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py`, `scripts/traffic/syndicator.py` | `DEVTO_API_KEY`, `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL` |
| `.github/workflows/update_repo_map.yml` | manual, push | `scripts/core/generate_repo_map.py` | — |

## 4. File Provenance & Evolution Matrix (`git log`)
| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |
| :--- | :---: | :---: | :---: | :--- |
| `.github/workflows/arepo-inventory.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/blogger_pipeline.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/download_reel.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/openrouter-test.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/publishinstagramcarouselengine.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/publishreelengine.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/research_pipeline.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/traffic_harvester.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/update_repo_map.yml` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/config.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/core/generate_repo_map.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/media/generate_carousel.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/media/generate_reel.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/media/publish_carousel.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/media/publish_reel.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/publishing/publish_to_blogger.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/publishing/stage_and_transform.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/traffic/demand_harvester.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/traffic/guardrails.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/traffic/matrix_compiler.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/traffic/syndicator.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `scripts/traffic/wiki_compiler.py` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |
| `index.html` | 2026-12-12 | 2026-12-12 11:37 | 1 | Update and rename publishcarouselengine.yml to publishi… |

## 5. Python Engines & Modules (`scripts/`)
### `scripts/config.py` (103 lines)
- **Purpose:** —
- **Imports:** `google, google.genai.errors, groq, os, random, time, typing`
- **Env / Secrets:** `GEMINI_API_KEY`, `GROQ_API_KEY`
- **Signatures:** `get_client(), get_groq_client(), call_with_fallback(gemini_api_func_builder, groq_api_func_builder, model_chain, max_retries_per_model)`

### `scripts/core/generate_repo_map.py` (624 lines)
- **Purpose:** Zero-Dependency Repository Process, Dependency, Git Provenance & Health Mapper (v2).
- **Imports:** `ast, collections, datetime, html.parser, pathlib, re, subprocess`
- **Signatures:** `class PyFileAnalyzer, class RootHTMLAnalyzer, get_git_provenance(rel_path), parse_workflows(), _extract_str_template(node, var_paths), __init__(rel_path), visit_Assign(node), visit_Import(node), visit_ImportFrom(node), visit_ClassDef(node), visit_FunctionDef(node), visit_AsyncFunctionDef(node)` ...

### `scripts/media/generate_carousel.py` (228 lines)
- **Purpose:** —
- **Imports:** `config, json, pathlib, playwright.sync_api, random, sys, time`
- **Signatures:** `resolve_project_root(), generate_carousel_deck(), gemini_builder(model_name), execute(), groq_builder(model_name), execute(), render_carousel(slides)`

### `scripts/media/generate_reel.py` (2066 lines)
- **Purpose:** —
- **Imports:** `asyncio, concurrent.futures, config, datetime, edge_tts, inspect, json, math, os, pathlib, playwright.sync_api, random, re, shutil, subprocess, sys`
- **Env / Secrets:** `REEL_DESIGN`, `REEL_TTS_VOICE`
- **Signatures:** `resolve_project_root(), ensure_dependencies(), _choose_design_id(), _enforce_ig_cta(raw_footer, product, theme, cta_mode), generate_modular_reel_content(), gemini_builder(model_name), execute(), groq_builder(model_name), execute(), _normalize_content_payload(content), _prepare_tts_text(text), _probe_audio_duration(audio_path)` ...

### `scripts/media/publish_carousel.py` (145 lines)
- **Purpose:** —
- **Imports:** `os, pathlib, requests, sys, time`
- **External APIs:** `graph.facebook.com`
- **Env / Secrets:** `GITHUB_REPOSITORY`, `IG_ACCESS_TOKEN`, `IG_USER_ID`
- **Signatures:** `resolve_project_root(), upload_image_to_hosting(image_path), wait_for_container_ready(creation_id, max_attempts, delay_seconds), publish_carousel_to_ig()`

### `scripts/media/publish_reel.py` (237 lines)
- **Purpose:** —
- **Imports:** `datetime, json, os, pathlib, requests, sys, time`
- **External APIs:** `graph.facebook.com`
- **Env / Secrets:** `GITHUB_REPOSITORY`, `GITHUB_STEP_SUMMARY`, `IG_ACCESS_TOKEN`, `IG_USER_ID`
- **Signatures:** `resolve_project_root(), get_reel_public_url(video_path), load_reel_metadata(output_dir), build_product_caption_and_comment(metadata), write_telemetry_summary(metadata, metadata_path, creation_id, media_id), ensure_url_accessible(url, max_retries, delay), wait_for_reel_ready(creation_id, max_attempts, delay_seconds), publish_reel_to_ig()`

### `scripts/publishing/publish_to_blogger.py` (468 lines)
- **Purpose:** —
- **Imports:** `__future__, config, datetime, google.auth.transport.requests, google.genai, google.oauth2.credentials, googleapiclient.discovery, html, json, os, pathlib, random, re, sys, time, urllib.request, yaml`
- **External APIs:** `samsivaji1297-byte.github.io`
- **Env / Secrets:** `BLOGGER_BLOG_ID`, `BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`
- **Signatures:** `resolve_project_root(), get_blogger_service(), fetch_canonical_citations(), parse_markdown_file(filepath), strip_existing_json_ld(text), extract_description_from_body(body, title), clean_html_output(raw_html), inject_json_ld_schema(title, html_body, tags, description), transform_markdown_to_html(markdown_text, title, citations), _gemini_func_builder(target_model), _api_call(), _groq_func_builder(target_model)` ...

### `scripts/publishing/stage_and_transform.py` (458 lines)
- **Purpose:** —
- **Imports:** `config, datetime, google.genai, json, pathlib, re, sys`
- **Signatures:** `resolve_project_root(), normalize_title(title), is_duplicate_title(title, history), select_framing_angle(history_count), sync_markdown_title(markdown_text, new_title), get_recent_titles(), record_title(title), extract_section(content, tag_name), parse_blogger_metadata(blogger_markdown), build_json_ld(title, tags, description), inject_blogger_schema(blogger_markdown), generate_recognition_assets(raw_payload, angle, banned_titles)` ...

### `scripts/traffic/demand_harvester.py` (1576 lines)
- **Purpose:** —
- **Imports:** `datetime, google.oauth2, googleapiclient.discovery, json, os, re, time, urllib.error, urllib.parse, urllib.request`
- **Outputs (Writes):** `validated_demand.json`
- **External APIs:** `api.groq.com`, `suggestqueries.google.com`
- **Env / Secrets:** `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL`
- **Signatures:** `is_low_intent_or_navigational(text), is_vague_or_generic_slug(slug), is_actionable_query(text), is_niche_relevant(text), fetch_json_with_status(url, headers, timeout), harvest_autocomplete(query), harvest_marketplace_proof(), harvest_google_autocomplete(), harvest_gsc_telemetry(), _parse_json_loose(raw_text), _pick_archetype(text, idx), _sanitize_slug(raw_slug, fallback_text)` ...

### `scripts/traffic/guardrails.py` (246 lines)
- **Purpose:** —
- **Imports:** `datetime, json, pathlib, xml.etree.ElementTree`
- **Signatures:** `class GuardrailError, _entry_key(entry), load_existing_registry(registry_path), extract_registry_slugs(entries), merge_registry_entries(existing_entries, incoming_entries), guarded_write_registry(candidate_entries, registry_path, min_floor, preserve_container_dict), load_existing_sitemap_urls(sitemap_path), guarded_write_sitemap(candidate_urls, sitemap_path, min_floor)`

### `scripts/traffic/matrix_compiler.py` (1198 lines)
- **Purpose:** —
- **Imports:** `datetime, guardrails, html, json, os, shutil`
- **Inputs (Reads):** `validated_demand.json`
- **Outputs (Writes):** `robots.txt`
- **Env / Secrets:** `GSC_SITE_URL`
- **Signatures:** `resolve_base_url(), utility_page_url(slug), hub_page_url(), build_triangulated_jsonld(title, slug, description, category), compile_llms_txt(tools_manifest, wiki_manifest, output_path), _core_slug_tokens(slug), is_valid_new_slug(slug, active_slugs), load_persistent_registry(), _find_page_metrics(slug, gsc_page_metrics), merge_and_prune_utilities(existing_utils, fresh_utils, gsc_page_metrics), save_persistent_registry(utilities), cleanup_stale_folders(active_slugs)` ...

### `scripts/traffic/syndicator.py` (190 lines)
- **Purpose:** —
- **Imports:** `datetime, json, os, pathlib, re, urllib.error, urllib.request`
- **Inputs (Reads):** `llms.txt`, `syndication_log.json`
- **Outputs (Writes):** `syndication_log.json`
- **External APIs:** `dev.to`
- **Env / Secrets:** `DEVTO_API_KEY`
- **Signatures:** `load_log(), save_log(log_data), parse_llms_txt(), build_article_payload(entry), post_to_devto(api_key, payload), main()`

### `scripts/traffic/wiki_compiler.py` (534 lines)
- **Purpose:** —
- **Imports:** `datetime, json, os, pathlib, re`
- **Inputs (Reads):** `llms.txt`, `sitemap.xml`, `tools/registry.json`
- **Outputs (Writes):** `llms.txt`, `sitemap.xml`
- **Signatures:** `slugify(text), escape_html(text), load_tools_registry(), build_wiki_jsonld(entry, page_url), render_wiki_page(entry, related_tools), render_wiki_index(entries), sync_llms_txt(entries), sync_sitemap(entries), main()`

## 6. Root HTML Hub (`index.html`)
- **Size:** 1073 lines | **Client Storage/Query:** No
- **Internal Routes (8):** `./`, `./llms.txt`, `./partners/`, `./tools/90-minute-block-yield-scorecard/`, `./tools/digital-product-revenue-calculator/`, `./wiki/`, `./wiki/90-minute-execution-compression/`, `/FMMediaEnterprises-Hub/partners/`
- **External Destinations (2):** `https://fmframeworks.gumroad.com/l/90Minute-ProtocolTracker?wanted=true`, `https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true`
- **Interactive Inputs/Controls:** `button#resetDiagBtn`, `input#q1`, `input#q2`, `input#q3`, `input#q4`
- **JS Functions / Fetch Calls:** `evaluateAndRender, readSelections, resetDiagnostic`

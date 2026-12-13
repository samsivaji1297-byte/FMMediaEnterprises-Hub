# REPO_MAP.md — Automated System, Flow & Provenance Architecture
> Auto-generated on `2026-12-13 13:10 AEDT` | **10** Workflows | **17** Python Scripts (`11,485` lines) | Root HTML: `1,073` lines

## 0. Map Authority & Blind-Spot Boundaries
- **Verified (100% Deterministic):** Workflow cron/manual triggers, `python` CLI targets, direct module imports, literal/resolved `Path` & `open()` I/O, Git provenance (`fetch-depth: 0`), and root HTML broken-route checks.
- **Inferred (Verify Before Major Refactors):** AI purpose summaries (`openrouter/free` / fallback `:free`) and helper-wrapped file writes.
- **Static Blind Spots:** Shell-only workflow steps (`curl`, `git`, inline `python - <<`), dynamically interpolated slug folders (`tools/<slug>/`), and live API token/rate-limit health.

## 1. Health & Broken-Reference Audit
- **Pages Not Linked in Root `index.html` (52):** `/tools/change-mindset-for-success-diagnostic/`, `/tools/cook-self-improvement-system-diagnostic/`, `/tools/deep-work-flow-analyzer/`, `/tools/deep-work-space-audit/`, `/tools/digital-product-automation-analyzer/`, `/tools/digital-product-launch-scorecard/`, `/tools/digital-product-pricing-analyzer/`, `/tools/digital-product-profit-analyzer/`, `/tools/discipline-exam-scorecard/`, `/tools/dopamine-detox-efficiency-planner/` (+42 more)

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
    N5["intelligence_and_portfolio.yml<br/>(cron(30 15 * * *), manual)"]
    N6["scripts/intelligence/opportunity_scorer.py"]
    N5 --> N6
    N7["scripts/portfolio/sync_portfolio.py"]
    N5 --> N7
    N8["openrouter-test.yml<br/>(manual)"]
    N9["publishinstagramcarouselengine.yml<br/>(cron(23 */2 * * *), manual)"]
    N10["scripts/media/generate_carousel.py"]
    N9 --> N10
    N11["scripts/media/publish_carousel.py"]
    N9 --> N11
    N12["publishinstagramreelengine.yml<br/>(cron(41 * * * *), manual)"]
    N13["scripts/media/generate_reel.py"]
    N12 --> N13
    N14["scripts/media/publish_reel.py"]
    N12 --> N14
    N15["research_pipeline.yml<br/>(cron(0 9 * * *), manual)"]
    N16["scripts/intelligence/research_engine.py"]
    N15 --> N16
    N17["traffic_harvester.yml<br/>(cron(0 2 * * *), manual)"]
    N18["scripts/traffic/demand_harvester.py"]
    N17 --> N18
    N19["scripts/traffic/matrix_compiler.py"]
    N17 --> N19
    N20["scripts/traffic/wiki_compiler.py"]
    N17 --> N20
    N21["scripts/traffic/syndicator.py"]
    N17 --> N21
    N22["update_repo_map.yml<br/>(manual, push)"]
    N23["scripts/core/generate_repo_map.py"]
    N22 --> N23
    N24["scripts/config.py"]
    N25(["REPO_MAP.md"])
    N25 ==>|reads| N23
    N26(["index.html"])
    N26 ==>|reads| N23
    N23 ==>|writes| N25
    N27["scripts/core/llm_router.py"]
    N28(["data/ledgers/market_signals.json"])
    N28 ==>|reads| N6
    N29(["data/ledgers/opportunity_ledger.json"])
    N29 ==>|reads| N6
    N30(["data/ledgers/opportunity_seeds.json"])
    N30 ==>|reads| N6
    N31(["validated_demand.json"])
    N31 ==>|reads| N6
    N6 ==>|writes| N29
    N28 ==>|reads| N16
    N16 ==>|writes| N28
    N32(["latest_research.md"])
    N16 ==>|writes| N32
    N10 -.->|imports| N24
    N33(["template.html"])
    N10 ==>|writes| N33
    N13 -.->|imports| N24
    N34(["reel_metadata.json"])
    N13 ==>|writes| N34
    N13 ==>|writes| N33
    N34 ==>|reads| N14
    N14 ==>|writes| N34
    N35(["data/ledgers/asset_portfolio.json"])
    N35 ==>|reads| N7
    N26 ==>|reads| N7
    N36(["tools/registry.json"])
    N36 ==>|reads| N7
    N31 ==>|reads| N7
    N7 ==>|writes| N35
    N3 -.->|imports| N24
    N2 -.->|imports| N24
    N37(["posted_history.json"])
    N37 ==>|reads| N2
    N38(["latest_blogger.md"])
    N2 ==>|writes| N38
    N2 ==>|writes| N37
    N36 ==>|reads| N18
    N18 ==>|writes| N31
    N39["scripts/traffic/guardrails.py"]
    N19 -.->|imports| N39
    N40(["sitemap.xml"])
    N40 ==>|reads| N19
    N31 ==>|reads| N19
    N41(["robots.txt"])
    N19 ==>|writes| N41
    N20 ==>|writes| N26
```

## 3. GitHub Actions Workflows (`.github/workflows/`)
| Workflow | Trigger | Executes | Secrets Used |
| :--- | :--- | :--- | :--- |
| `.github/workflows/arepo-inventory.yml` | cron(0 21 * * *), manual | *(shell/inline)* | — |
| `.github/workflows/blogger_pipeline.yml` | cron(15 22 * * *, 15 10 * * *), manual | `scripts/publishing/stage_and_transform.py`, `scripts/publishing/publish_to_blogger.py` | `BLOGGER_BLOG_ID`, `BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`, `GEMINI_API_KEY`, `GROQ_API_KEY` |
| `.github/workflows/download_reel.yml` | manual | *(shell/inline)* | — |
| `.github/workflows/intelligence_and_portfolio.yml` | cron(30 15 * * *), manual | `scripts/intelligence/opportunity_scorer.py`, `scripts/portfolio/sync_portfolio.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL`, `GUMROAD_ACCESS_TOKEN`, `OPENROUTER_API_KEY` |
| `.github/workflows/openrouter-test.yml` | manual | *(shell/inline)* | `OPENROUTER_API_KEY` |
| `.github/workflows/publishinstagramcarouselengine.yml` | cron(23 */2 * * *), manual | `scripts/media/generate_carousel.py`, `scripts/media/publish_carousel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/publishinstagramreelengine.yml` | cron(41 * * * *), manual | `scripts/media/generate_reel.py`, `scripts/media/publish_reel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/research_pipeline.yml` | cron(0 9 * * *), manual | `scripts/intelligence/research_engine.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` |
| `.github/workflows/traffic_harvester.yml` | cron(0 2 * * *), manual | `scripts/traffic/demand_harvester.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py`, `scripts/traffic/syndicator.py` | `DEVTO_API_KEY`, `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL` |
| `.github/workflows/update_repo_map.yml` | manual, push | `scripts/core/generate_repo_map.py` | `OPENROUTER_API_KEY` |

## 4. File Provenance & Evolution Matrix (`git log`)
| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |
| :--- | :---: | :---: | :---: | :--- |
| `.github/workflows/arepo-inventory.yml` | 2026-12-09 | 2026-12-09 21:24 | 1 | Create arepo-inventory.yml |
| `.github/workflows/blogger_pipeline.yml` | 2026-09-19 | 2026-12-11 10:24 | 7 | Update blogger_pipeline.yml |
| `.github/workflows/download_reel.yml` | 2026-11-03 | 2026-11-03 13:02 | 6 | Update download_reel.yml |
| `.github/workflows/intelligence_and_portfolio.yml` | 2026-12-13 | 2026-12-13 13:09 | 1 | Create intelligence_and_portfolio.yml |
| `.github/workflows/openrouter-test.yml` | 2026-12-11 | 2026-12-11 22:38 | 1 | Create openrouter-test.yml |
| `.github/workflows/publishinstagramcarouselengine.yml` | 2026-11-05 | 2026-12-12 11:37 | 13 | Update and rename publishcarouselengine.yml to publishi… |
| `.github/workflows/publishinstagramreelengine.yml` | 2026-11-05 | 2026-12-12 11:37 | 19 | Rename workflow to Instagram Reel Engine |
| `.github/workflows/research_pipeline.yml` | 2026-09-21 | 2026-12-13 13:10 | 7 | Update research_pipeline.yml |
| `.github/workflows/traffic_harvester.yml` | 2026-11-25 | 2026-12-12 10:14 | 7 | Update script paths in traffic_harvester workflow |
| `.github/workflows/update_repo_map.yml` | 2026-12-12 | 2026-12-12 21:17 | 5 | Update update_repo_map.yml |
| `scripts/config.py` | 2026-10-02 | 2026-12-13 12:50 | 10 | Update config.py |
| `scripts/core/generate_repo_map.py` | 2026-12-12 | 2026-12-12 21:38 | 6 | Update generate_repo_map.py |
| `scripts/core/llm_router.py` | 2026-12-13 | 2026-12-13 12:45 | 1 | Create llm_router.py |
| `scripts/intelligence/opportunity_scorer.py` | 2026-12-13 | 2026-12-13 12:58 | 1 | Create opportunity_scorer.py |
| `scripts/intelligence/research_engine.py` | 2026-12-13 | 2026-12-13 12:53 | 2 | Rename intelligence/research_engine.py to scripts/intel… |
| `scripts/media/generate_carousel.py` | 2026-11-05 | 2026-12-11 21:55 | 19 | Update generate_carousel.py |
| `scripts/media/generate_reel.py` | 2026-11-07 | 2026-12-12 21:29 | 35 | Update generate_reel.py |
| `scripts/media/publish_carousel.py` | 2026-11-07 | 2026-12-11 21:58 | 5 | Update publish_carousel.py |
| `scripts/media/publish_reel.py` | 2026-11-09 | 2026-12-12 21:30 | 14 | Update publish_reel.py |
| `scripts/portfolio/sync_portfolio.py` | 2026-12-13 | 2026-12-13 13:05 | 1 | Create sync_portfolio.py |
| `scripts/publishing/publish_to_blogger.py` | 2026-09-19 | 2026-12-11 10:23 | 13 | Update publish_to_blogger.py |
| `scripts/publishing/stage_and_transform.py` | 2026-09-19 | 2026-12-11 10:48 | 39 | Update stage_and_transform.py |
| `scripts/traffic/demand_harvester.py` | 2026-11-25 | 2026-12-12 10:07 | 15 | Rename demand_harvester.py to scripts/traffic/demand_ha… |
| `scripts/traffic/guardrails.py` | 2026-12-05 | 2026-12-12 10:08 | 3 | Rename guardrails.py to scripts/traffic/guardrails.py |
| `scripts/traffic/matrix_compiler.py` | 2026-10-27 | 2026-12-12 10:10 | 18 | Rename matrix_compiler.py to scripts/traffic/matrix_com… |
| `scripts/traffic/syndicator.py` | 2026-12-03 | 2026-12-12 10:11 | 2 | Rename syndicator.py to scripts/traffic/syndicator.py |
| `scripts/traffic/wiki_compiler.py` | 2026-12-02 | 2026-12-12 10:10 | 2 | Rename wiki_compiler.py to scripts/traffic/wiki_compile… |
| `index.html` | 2026-11-22 | 2026-12-08 10:58 | 9 | Update index.html |

## 5. Python Engines & Modules (Full Repo Scan)
### `scripts/config.py` (190 lines)
- **Purpose (docstring):** Backward-compatible Multi-Provider LLM configuration facade.
- **Imports:** `__future__, core.llm_router, google, google.genai.errors, groq, inspect, os, pathlib, random, sys, time, typing`
- **Env / Secrets:** `GEMINI_API_KEY, GROQ_API_KEY`
- **Signatures:** `get_client(), get_groq_client(), _infer_caller_task(), _normalize_tier(tier), call_with_fallback(gemini_api_func_builder, groq_api_func_builder, model_chain, max_retries_per_model, initial_delay, backoff_factor)`

### `scripts/core/generate_repo_map.py` (675 lines)
- **Purpose (docstring):** Zero-Dependency Repository Process, Dependency, Git Provenance & AI Summary Mapper (v3 - Single File).
- **Imports:** `ast, datetime, hashlib, html.parser, json, os, pathlib, re, subprocess, time, urllib.error, urllib.request`
- **Inputs (Reads):** `REPO_MAP.md, index.html`
- **Outputs (Writes):** `REPO_MAP.md`
- **External APIs:** `github.com, openrouter.ai`
- **Env / Secrets:** `OPENROUTER_API_KEY`
- **Signatures:** `sha256_text(text), get_git_provenance(rel_path), _extract_str_literals(node), class PyFileAnalyzer, __init__(rel_path, source), analyze(), _classify_artifact(candidate), visit_Assign(node), visit_Import(node), visit_ImportFrom(node), visit_ClassDef(node), visit_FunctionDef(node)` ...

### `scripts/core/llm_router.py` (458 lines)
- **Purpose (docstring):** Unified 3-tier Multi-LLM Router with AEDT daily telemetry & free-tier safety guards.
- **Imports:** `__future__, datetime, google, google.genai, groq, json, os, pathlib, re, time, typing, urllib.error, urllib.request`
- **External APIs:** `openrouter.ai, samsivaji1297-byte.github.io`
- **Env / Secrets:** `GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY`
- **Signatures:** `now_aedt(), now_aedt_iso(), today_aedt_str(), _empty_provider_stats(), _empty_telemetry(date_str), load_telemetry(path), save_telemetry(data, path), record_telemetry(), openrouter_remaining_today(path), parse_json_response(text), _call_gemini(system_prompt, user_prompt, json_mode, temperature, max_tokens), _call_groq(system_prompt, user_prompt, json_mode, temperature, max_tokens)` ...

### `scripts/intelligence/opportunity_scorer.py` (609 lines)
- **Purpose (docstring):** Division 01 — 11-Factor Opportunity Scoring & Velocity Engine.
- **Imports:** `__future__, core.llm_router, datetime, json, math, pathlib, re, sys, typing, urllib.parse`
- **Inputs (Reads):** `data/ledgers/market_signals.json, data/ledgers/opportunity_ledger.json, data/ledgers/opportunity_seeds.json, validated_demand.json`
- **Outputs (Writes):** `data/ledgers/opportunity_ledger.json`
- **Signatures:** `now_aedt_iso(), _slugify(text), _read_json_safe(path), _clamp_10(value), _extract_slug_from_url(url_or_path), _build_gsc_slug_lookup(vd), _extract_candidates(), _deterministic_demand_score(cand), _heuristic_factor_baseline(cand), _enrich_batch_with_llm(batch), _determine_routing(score, factors, fit), score_opportunities()`

### `scripts/intelligence/research_engine.py` (507 lines)
- **Purpose (docstring):** Division 01 — Live-Query Web Intelligence Collector.
- **Imports:** `__future__, core.llm_router, datetime, ddgs, duckduckgo_search, json, os, pathlib, random, re, sys, typing, urllib.error, urllib.parse, urllib.request`
- **Inputs (Reads):** `data/ledgers/market_signals.json`
- **Outputs (Writes):** `data/ledgers/market_signals.json, latest_research.md`
- **External APIs:** `suggestqueries.google.com`
- **Env / Secrets:** `RESEARCH_BATCH_SIZE, RESEARCH_TOPIC`
- **Signatures:** `now_aedt(), now_aedt_iso(), slugify_topic(topic), hyphen_slug(topic), _resolve_seed_path(seed_file), get_random_seed(seed_file), fetch_autocomplete_suggestions(query, timeout), _extract_price_mentions(items), _infer_desire_heuristic(topic, context_blob), _synthesize_buyer_intelligence(topic, autocomplete, web_results, forum_results, market_results, extracted_prices), _load_signals_ledger(), _update_signals_ledger(signal_record)` ...

### `scripts/media/generate_carousel.py` (228 lines)
- **Purpose (ast):** —
- **Imports:** `config, json, pathlib, playwright.sync_api, random, sys, time`
- **Outputs (Writes):** `template.html`
- **External APIs:** `fonts.googleapis.com, images.unsplash.com`
- **Signatures:** `resolve_project_root(), generate_carousel_deck(), gemini_builder(model_name), execute(), groq_builder(model_name), execute(), render_carousel(slides)`

### `scripts/media/generate_reel.py` (3097 lines)
- **Purpose (ast):** —
- **Imports:** `asyncio, concurrent.futures, config, datetime, edge_tts, inspect, json, math, os, pathlib, playwright.sync_api, random, re, shutil, subprocess, sys`
- **Outputs (Writes):** `reel_metadata.json, template.html`
- **External APIs:** `fonts.googleapis.com`
- **Env / Secrets:** `REEL_DESIGN, REEL_HOOK_STYLE, REEL_TTS_VOICE`
- **Signatures:** `resolve_project_root(), ensure_dependencies(), _choose_design_id(), _enforce_ig_cta(raw_footer, product, theme, cta_mode), generate_modular_reel_content(), gemini_builder(model_name), execute(), groq_builder(model_name), execute(), _normalize_content_payload(content), _prepare_tts_text(text), _probe_audio_duration(audio_path)` ...

### `scripts/media/publish_carousel.py` (145 lines)
- **Purpose (ast):** —
- **Imports:** `os, pathlib, requests, sys, time`
- **External APIs:** `graph.facebook.com, raw.githubusercontent.com`
- **Env / Secrets:** `GITHUB_REPOSITORY, IG_ACCESS_TOKEN, IG_USER_ID`
- **Signatures:** `resolve_project_root(), upload_image_to_hosting(image_path), wait_for_container_ready(creation_id, max_attempts, delay_seconds), publish_carousel_to_ig()`

### `scripts/media/publish_reel.py` (286 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, os, pathlib, re, requests, sys, time`
- **Inputs (Reads):** `reel_metadata.json`
- **Outputs (Writes):** `reel_metadata.json`
- **External APIs:** `graph.facebook.com, raw.githubusercontent.com`
- **Env / Secrets:** `GITHUB_REPOSITORY, GITHUB_STEP_SUMMARY, IG_ACCESS_TOKEN, IG_USER_ID`
- **Signatures:** `resolve_project_root(), get_reel_public_url(video_path), load_reel_metadata(output_dir), _clean_ig_caption_text(raw_text), _limit_hashtags(raw_hashtags, max_tags), _verify_original_non_watermarked_render(video_path, metadata), build_product_caption_and_comment(metadata), write_telemetry_summary(metadata, metadata_path, creation_id, media_id), ensure_url_accessible(url, max_retries, delay), wait_for_reel_ready(creation_id, max_attempts, delay_seconds), publish_reel_to_ig()`

### `scripts/portfolio/sync_portfolio.py` (620 lines)
- **Purpose (docstring):** Division 04 — Asset Ownership Engine.
- **Imports:** `__future__, datetime, google.oauth2, googleapiclient.discovery, html, json, os, pathlib, re, typing, urllib.error, urllib.parse, urllib.request`
- **Inputs (Reads):** `data/ledgers/asset_portfolio.json, index.html, tools/registry.json, validated_demand.json`
- **Outputs (Writes):** `data/ledgers/asset_portfolio.json`
- **External APIs:** `api.gumroad.com, fmframeworks.gumroad.com, samsivaji1297-byte.github.io, www.googleapis.com`
- **Env / Secrets:** `GSC_CREDENTIALS_JSON, GSC_SITE_URL, GUMROAD_ACCESS_TOKEN`
- **Signatures:** `now_aedt_iso(), file_mtime_aedt(path), resolve_base_url(), _read_json_safe(path), _extract_html_title(html_text, fallback), _slug_to_title(slug), _normalize_path_key(url_or_path), fetch_gsc_page_metrics(), _load_tools_metadata_map(), discover_utilities(base_url, gsc_metrics), discover_wiki_pages(base_url, gsc_metrics, utility_slugs), _fetch_live_gumroad_products(token)` ...

### `scripts/publishing/publish_to_blogger.py` (468 lines)
- **Purpose (ast):** —
- **Imports:** `__future__, config, datetime, google.auth.transport.requests, google.genai, google.oauth2.credentials, googleapiclient.discovery, html, json, os, pathlib, random, re, sys, time, urllib.request, yaml`
- **External APIs:** `fmframeworks.gumroad.com, oauth2.googleapis.com, samsivaji1297-byte.github.io, www.googleapis.com`
- **Env / Secrets:** `BLOGGER_BLOG_ID, BLOGGER_CLIENT_ID, BLOGGER_CLIENT_SECRET, BLOGGER_REFRESH_TOKEN`
- **Signatures:** `resolve_project_root(), get_blogger_service(), fetch_canonical_citations(), parse_markdown_file(filepath), strip_existing_json_ld(text), extract_description_from_body(body, title), clean_html_output(raw_html), inject_json_ld_schema(title, html_body, tags, description), transform_markdown_to_html(markdown_text, title, citations), _gemini_func_builder(target_model), _api_call(), _groq_func_builder(target_model)` ...

### `scripts/publishing/stage_and_transform.py` (458 lines)
- **Purpose (ast):** —
- **Imports:** `config, datetime, google.genai, json, pathlib, re, sys`
- **Inputs (Reads):** `posted_history.json`
- **Outputs (Writes):** `latest_blogger.md, posted_history.json`
- **External APIs:** `fmframeworks.gumroad.com`
- **Signatures:** `resolve_project_root(), normalize_title(title), is_duplicate_title(title, history), select_framing_angle(history_count), sync_markdown_title(markdown_text, new_title), get_recent_titles(), record_title(title), extract_section(content, tag_name), parse_blogger_metadata(blogger_markdown), build_json_ld(title, tags, description), inject_blogger_schema(blogger_markdown), generate_recognition_assets(raw_payload, angle, banned_titles)` ...

### `scripts/traffic/demand_harvester.py` (1576 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, google.oauth2, googleapiclient.discovery, json, os, re, time, urllib.error, urllib.parse, urllib.request`
- **Inputs (Reads):** `tools/registry.json`
- **Outputs (Writes):** `validated_demand.json`
- **External APIs:** `api.groq.com, duckduckgo.com, suggestqueries.google.com, www.googleapis.com`
- **Env / Secrets:** `GROQ_API_KEY, GSC_CREDENTIALS_JSON, GSC_SITE_URL`
- **Signatures:** `is_low_intent_or_navigational(text), is_vague_or_generic_slug(slug), is_actionable_query(text), is_niche_relevant(text), fetch_json_with_status(url, headers, timeout), harvest_autocomplete(query), harvest_marketplace_proof(), harvest_google_autocomplete(), harvest_gsc_telemetry(), _parse_json_loose(raw_text), _pick_archetype(text, idx), _sanitize_slug(raw_slug, fallback_text)` ...

### `scripts/traffic/guardrails.py` (246 lines)
- **Purpose (openrouter):** Validates and atomically <!-- sha256:d20e0444be5e6444dcdf17dd1e3a7fe6b1e9d0776fea84d7306f1902149a86c6 -->
- **Imports:** `datetime, json, pathlib, xml.etree.ElementTree`
- **External APIs:** `www.sitemaps.org`
- **Signatures:** `class GuardrailError, _entry_key(entry), load_existing_registry(registry_path), extract_registry_slugs(entries), merge_registry_entries(existing_entries, incoming_entries), guarded_write_registry(candidate_entries, registry_path, min_floor, preserve_container_dict), load_existing_sitemap_urls(sitemap_path), guarded_write_sitemap(candidate_urls, sitemap_path, min_floor)`

### `scripts/traffic/matrix_compiler.py` (1198 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, guardrails, html, json, os, shutil`
- **Inputs (Reads):** `sitemap.xml, validated_demand.json`
- **Outputs (Writes):** `robots.txt`
- **External APIs:** `creativecommons.org, fmframeworks.gumroad.com, samsivaji1297-byte.github.io`
- **Env / Secrets:** `GSC_SITE_URL`
- **Signatures:** `resolve_base_url(), utility_page_url(slug), hub_page_url(), build_triangulated_jsonld(title, slug, description, category, faq_items), compile_llms_txt(tools_manifest, wiki_manifest, output_path), _core_slug_tokens(slug), is_valid_new_slug(slug, active_slugs), load_persistent_registry(), _find_page_metrics(slug, gsc_page_metrics), merge_and_prune_utilities(existing_utils, fresh_utils, gsc_page_metrics), save_persistent_registry(utilities), cleanup_stale_folders(active_slugs)` ...

### `scripts/traffic/syndicator.py` (190 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, os, pathlib, re, urllib.error, urllib.request`
- **External APIs:** `dev.to, samsivaji1297-byte.github.io`
- **Env / Secrets:** `DEVTO_API_KEY`
- **Signatures:** `load_log(), save_log(log_data), parse_llms_txt(), build_article_payload(entry), post_to_devto(api_key, payload), main()`

### `scripts/traffic/wiki_compiler.py` (534 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, os, pathlib, re`
- **Outputs (Writes):** `index.html`
- **External APIs:** `creativecommons.org, samsivaji1297-byte.github.io`
- **Signatures:** `slugify(text), escape_html(text), load_tools_registry(), build_wiki_jsonld(entry, page_url), render_wiki_page(entry, related_tools), render_wiki_index(entries), sync_llms_txt(entries), sync_sitemap(entries), main()`

## 6. Root HTML Hub (`index.html`)
- **Size:** 1073 lines | **Client Storage/Query:** No
- **Internal Routes (8):** `./`, `./llms.txt`, `./partners/`, `./tools/90-minute-block-yield-scorecard/`, `./tools/digital-product-revenue-calculator/`, `./wiki/`, `./wiki/90-minute-execution-compression/`, `/FMMediaEnterprises-Hub/partners/`
- **External Destinations (3):** `https://fmframeworks.gumroad.com/l/90Minute-ProtocolTracker?wanted=true`, `https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/`
- **Interactive Inputs/Controls:** `button#resetDiagBtn`
- **JS Functions / Fetch Calls:** `evaluateAndRender, readSelections, resetDiagnostic`

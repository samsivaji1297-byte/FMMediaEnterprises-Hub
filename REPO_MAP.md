# REPO_MAP.md — Automated System, Flow & Provenance Architecture
> Auto-generated on `2027-01-02 14:21 AEDT` | **14** Workflows | **26** Python Scripts (`20,460` lines) | **4** HTML Hubs | Root HTML: `1,073` lines

## 0. Map Authority & Blind-Spot Boundaries
- **Verified (100% Deterministic):** Workflow cron/manual triggers (UTC + AEDT), `python` CLI targets, direct & transitive module imports, AST-resolved `Path` & `open()` I/O, HTML `fetch()` bindings, Git provenance (`fetch-depth: 0`), and root HTML broken-route checks.
- **Inferred (Verify Before Major Refactors):** AI purpose summaries (`openrouter/free` / fallback `:free`) and helper-wrapped dynamic writes.
- **Static Blind Spots:** Shell-only workflow steps (`curl`, `git`, inline `python - <<`), dynamically interpolated slug folders (`tools/<slug>/`), and live API token/rate-limit health.

## 1. Delta Since Previous Map
- **Modified Scripts (2):** `scripts/media/reels_engine/build_reel.py` (959→958 lines, -1), `scripts/media/reels_engine/generate_payload.py` (409→411 lines, +2)

## 2. Health & Broken-Reference Audit
- [!] **Orphaned Python Script:** `scripts/finance/test_financial_integrity.py` is neither executed by a workflow nor imported by an executed engine
- **Pages Not Linked in Root `index.html` (98):** `/tools/change-mindset-for-success-diagnostic/`, `/tools/chicago-community-wealth-building-initiative-analyzer/`, `/tools/context-switch-cost-analyzer/`, `/tools/context-switching-diagnostic/`, `/tools/cook-self-improvement-system-diagnostic/`, `/tools/creator-income-analyzer/`, `/tools/deep-work-90min-audit/`, `/tools/deep-work-block-audit/`, `/tools/deep-work-flow-analyzer/`, `/tools/deep-work-space-audit/` (+88 more)

## 3. GitHub Actions Workflows (`.github/workflows/`)
| Workflow | Trigger | Executes | Secrets Used |
| :--- | :--- | :--- | :--- |
| `.github/workflows/arepo-inventory.yml` | cron(0 21 * * *), manual | *(shell/inline)* | — |
| `.github/workflows/blogger_pipeline.yml` | cron(15 22 * * *, 15 10 * * *), manual | `scripts/publishing/stage_and_transform.py`, `scripts/publishing/publish_to_blogger.py` | `BLOGGER_BLOG_ID`, `BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`, `GEMINI_API_KEY`, `GROQ_API_KEY` |
| `.github/workflows/build_dispatches.yml` | manual, push | `scripts/traffic/dispatches_compiler.py` | — |
| `.github/workflows/devto_syndicator.yml` | cron(0 3 * * 1), manual | `scripts/publishing/devto_adapter.py` | `DEVTO_API_KEY` |
| `.github/workflows/download_reel.yml` | manual | *(shell/inline)* | — |
| `.github/workflows/intelligence_and_portfolio.yml` | cron(30 15 * * *), manual | `scripts/intelligence/opportunity_scorer.py`, `scripts/portfolio/sync_portfolio.py`, `scripts/finance/reconcile_revenue.py`, `scripts/finance/capital_allocator.py`, `scripts/acquisition/deal_evaluator.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL`, `GUMROAD_ACCESS_TOKEN`, `OPENROUTER_API_KEY` |
| `.github/workflows/openrouter-test.yml` | manual | *(shell/inline)* | `OPENROUTER_API_KEY` |
| `.github/workflows/publishinstagramcarouselengine.yml` | cron(23 */1 * * *), manual | `scripts/media/generate_carousel.py`, `scripts/media/publish_carousel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/publishinstagramreel_aesthetichowto.yml` | cron(11 */1 * * *), manual | `scripts/media/aesthetic_howto/reel_engine.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID`, `OPENROUTER_API_KEY` |
| `.github/workflows/publishinstagramreelengine.yml` | cron(41 * * * *), manual | `scripts/media/generate_reel.py`, `scripts/media/publish_reel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `IG_ACCESS_TOKEN`, `IG_USER_ID` |
| `.github/workflows/render.yml` | manual | `scripts/media/reels_engine/generate_payload.py`, `scripts/media/reels_engine/build_reel.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` |
| `.github/workflows/research_pipeline.yml` | cron(0 9 * * *), manual | `scripts/intelligence/research_engine.py` | `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` |
| `.github/workflows/traffic_harvester.yml` | cron(0 2 * * *), manual | `scripts/traffic/demand_harvester.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py` | `GROQ_API_KEY`, `GSC_CREDENTIALS_JSON`, `GSC_SITE_URL` |
| `.github/workflows/update_repo_map.yml` | manual, push | `scripts/core/generate_repo_map.py` | `OPENROUTER_API_KEY` |

## 4. Operational Status Matrix
| Component | Type | Implemented | Scheduled (UTC / AEDT) | Executed | Verified |
| :--- | :---: | :---: | :--- | :---: | :--- |
| `.github/workflows/arepo-inventory.yml` | Workflow | YES | YES (`0 21 * * *` → 08:00 (+1d) AEDT) | YES | YES |
| `.github/workflows/blogger_pipeline.yml` | Workflow | YES | YES (`15 22 * * *, 15 10 * * *` → 09:15 (+1d) AEDT, 21:15 AEDT) | YES | YES |
| `.github/workflows/build_dispatches.yml` | Workflow | YES | No (manual/push) | YES | YES |
| `.github/workflows/devto_syndicator.yml` | Workflow | YES | YES (`0 3 * * 1` → 14:00 AEDT [* * 1]) | YES | YES |
| `.github/workflows/download_reel.yml` | Workflow | YES | No (manual/push) | YES | YES |
| `.github/workflows/intelligence_and_portfolio.yml` | Workflow | YES | YES (`30 15 * * *` → 02:30 (+1d) AEDT) | YES | YES |
| `.github/workflows/openrouter-test.yml` | Workflow | YES | No (manual/push) | YES | YES |
| `.github/workflows/publishinstagramcarouselengine.yml` | Workflow | YES | YES (`23 */1 * * *` → Every 1h at :23 AEDT) | YES | YES |
| `.github/workflows/publishinstagramreel_aesthetichowto.yml` | Workflow | YES | YES (`11 */1 * * *` → Every 1h at :11 AEDT) | YES | YES |
| `.github/workflows/publishinstagramreelengine.yml` | Workflow | YES | YES (`41 * * * *` → Hourly :41 AEDT) | YES | YES |
| `.github/workflows/render.yml` | Workflow | YES | No (manual/push) | YES | YES |
| `.github/workflows/research_pipeline.yml` | Workflow | YES | YES (`0 9 * * *` → 20:00 AEDT) | YES | YES |
| `.github/workflows/traffic_harvester.yml` | Workflow | YES | YES (`0 2 * * *` → 13:00 AEDT) | YES | YES |
| `.github/workflows/update_repo_map.yml` | Workflow | YES | No (manual/push) | YES | YES |
| `scripts/acquisition/deal_evaluator.py` | Python | YES | 02:30 (+1d) AEDT | YES (CLI: intelligence_and_portfolio.yml) | YES |
| `scripts/config.py` | Python | YES | Hourly :41 AEDT, Every 1h at :23 AEDT, 09:15 (+1d) AEDT, 21:15 AEDT | YES (Imported) | YES |
| `scripts/core/generate_repo_map.py` | Python | YES | No (manual/on-demand) | YES (CLI: update_repo_map.yml) | YES |
| `scripts/core/llm_router.py` | Python | YES | 20:00 AEDT, Every 1h at :11 AEDT, 02:30 (+1d) AEDT | YES (Imported) | YES |
| `scripts/finance/capital_allocator.py` | Python | YES | 02:30 (+1d) AEDT | YES (CLI: intelligence_and_portfolio.yml) | YES |
| `scripts/finance/reconcile_revenue.py` | Python | YES | 02:30 (+1d) AEDT | YES (CLI: intelligence_and_portfolio.yml) | YES |
| `scripts/finance/test_financial_integrity.py` | Python | YES | No (manual/on-demand) | NO (Orphaned) | WARN (unreferenced) |
| `scripts/intelligence/opportunity_scorer.py` | Python | YES | 02:30 (+1d) AEDT | YES (CLI: intelligence_and_portfolio.yml) | YES |
| `scripts/intelligence/research_engine.py` | Python | YES | 20:00 AEDT | YES (CLI: research_pipeline.yml) | YES |
| `scripts/media/aesthetic_howto/reel_engine.py` | Python | YES | Every 1h at :11 AEDT | YES (CLI: publishinstagramreel_aesthetichowto.yml) | YES |
| `scripts/media/generate_carousel.py` | Python | YES | Every 1h at :23 AEDT | YES (CLI: publishinstagramcarouselengine.yml) | YES |
| `scripts/media/generate_reel.py` | Python | YES | Hourly :41 AEDT | YES (CLI: publishinstagramreelengine.yml) | YES |
| `scripts/media/publish_carousel.py` | Python | YES | Every 1h at :23 AEDT | YES (CLI: publishinstagramcarouselengine.yml) | YES |
| `scripts/media/publish_reel.py` | Python | YES | Hourly :41 AEDT | YES (CLI: publishinstagramreelengine.yml) | YES |
| `scripts/media/reels_engine/build_reel.py` | Python | YES | No (manual/on-demand) | YES (CLI: render.yml) | YES |
| `scripts/media/reels_engine/generate_payload.py` | Python | YES | No (manual/on-demand) | YES (CLI: render.yml) | YES |
| `scripts/portfolio/sync_portfolio.py` | Python | YES | 02:30 (+1d) AEDT | YES (CLI: intelligence_and_portfolio.yml) | YES |
| `scripts/publishing/content_extractor.py` | Python | YES | 14:00 AEDT [* * 1] | YES (Imported) | YES |
| `scripts/publishing/devto_adapter.py` | Python | YES | 14:00 AEDT [* * 1] | YES (CLI: devto_syndicator.yml) | YES |
| `scripts/publishing/publish_to_blogger.py` | Python | YES | 09:15 (+1d) AEDT, 21:15 AEDT | YES (CLI: blogger_pipeline.yml) | YES |
| `scripts/publishing/stage_and_transform.py` | Python | YES | 09:15 (+1d) AEDT, 21:15 AEDT | YES (CLI: blogger_pipeline.yml) | YES |
| `scripts/traffic/demand_harvester.py` | Python | YES | 13:00 AEDT | YES (CLI: traffic_harvester.yml) | YES |
| `scripts/traffic/dispatches_compiler.py` | Python | YES | No (manual/on-demand) | YES (CLI: build_dispatches.yml) | YES |
| `scripts/traffic/guardrails.py` | Python | YES | 13:00 AEDT | YES (Imported) | YES |
| `scripts/traffic/matrix_compiler.py` | Python | YES | 13:00 AEDT | YES (CLI: traffic_harvester.yml) | YES |
| `scripts/traffic/wiki_compiler.py` | Python | YES | 13:00 AEDT | YES (CLI: traffic_harvester.yml) | YES |

## 5. End-to-End Execution & Data Flow
```mermaid
flowchart LR
    N0["arepo-inventory.yml<br/>(cron(0 21 * * *), manual)"]
    N1["blogger_pipeline.yml<br/>(cron(15 22 * * *, 15 10 * * *), manual)"]
    N2["scripts/publishing/stage_and_transform.py"]
    N1 --> N2
    N3["scripts/publishing/publish_to_blogger.py"]
    N1 --> N3
    N4["build_dispatches.yml<br/>(manual, push)"]
    N5["scripts/traffic/dispatches_compiler.py"]
    N4 --> N5
    N6["devto_syndicator.yml<br/>(cron(0 3 * * 1), manual)"]
    N7["scripts/publishing/devto_adapter.py"]
    N6 --> N7
    N8["download_reel.yml<br/>(manual)"]
    N9["intelligence_and_portfolio.yml<br/>(cron(30 15 * * *), manual)"]
    N10["scripts/intelligence/opportunity_scorer.py"]
    N9 --> N10
    N11["scripts/portfolio/sync_portfolio.py"]
    N9 --> N11
    N12["scripts/finance/reconcile_revenue.py"]
    N9 --> N12
    N13["scripts/finance/capital_allocator.py"]
    N9 --> N13
    N14["scripts/acquisition/deal_evaluator.py"]
    N9 --> N14
    N15["openrouter-test.yml<br/>(manual)"]
    N16["publishinstagramcarouselengine.yml<br/>(cron(23 */1 * * *), manual)"]
    N17["scripts/media/generate_carousel.py"]
    N16 --> N17
    N18["scripts/media/publish_carousel.py"]
    N16 --> N18
    N19["publishinstagramreel_aesthetichowto.yml<br/>(cron(11 */1 * * *), manual)"]
    N20["scripts/media/aesthetic_howto/reel_engine.py"]
    N19 --> N20
    N21["publishinstagramreelengine.yml<br/>(cron(41 * * * *), manual)"]
    N22["scripts/media/generate_reel.py"]
    N21 --> N22
    N23["scripts/media/publish_reel.py"]
    N21 --> N23
    N24["render.yml<br/>(manual)"]
    N25["scripts/media/reels_engine/generate_payload.py"]
    N24 --> N25
    N26["scripts/media/reels_engine/build_reel.py"]
    N24 --> N26
    N27["research_pipeline.yml<br/>(cron(0 9 * * *), manual)"]
    N28["scripts/intelligence/research_engine.py"]
    N27 --> N28
    N29["traffic_harvester.yml<br/>(cron(0 2 * * *), manual)"]
    N30["scripts/traffic/demand_harvester.py"]
    N29 --> N30
    N31["scripts/traffic/matrix_compiler.py"]
    N29 --> N31
    N32["scripts/traffic/wiki_compiler.py"]
    N29 --> N32
    N33["update_repo_map.yml<br/>(manual, push)"]
    N34["scripts/core/generate_repo_map.py"]
    N33 --> N34
    N35["scripts/core/llm_router.py"]
    N14 -.->|imports| N35
    N36["scripts/config.py"]
    N36 -.->|imports| N35
    N37(["REPO_MAP.md"])
    N37 ==>|reads| N34
    N34 ==>|writes| N37
    N38["scripts/finance/test_financial_integrity.py"]
    N38 -.->|imports| N12
    N10 -.->|imports| N35
    N39(["data/ledgers/market_signals.json"])
    N39 ==>|reads| N10
    N40(["data/ledgers/opportunity_ledger.json"])
    N40 ==>|reads| N10
    N41(["data/ledgers/opportunity_seeds.json"])
    N41 ==>|reads| N10
    N42(["validated_demand.json"])
    N42 ==>|reads| N10
    N10 ==>|writes| N40
    N28 -.->|imports| N35
    N39 ==>|reads| N28
    N43(["ResearchFactory/latest_research.md"])
    N28 ==>|writes| N43
    N28 ==>|writes| N39
    N20 -.->|imports| N35
    N17 -.->|imports| N36
    N22 -.->|imports| N36
    N26 -.->|imports| N36
    N44(["data/ledgers/asset_portfolio.json"])
    N44 ==>|reads| N11
    N45(["tools/registry.json"])
    N45 ==>|reads| N11
    N42 ==>|reads| N11
    N11 ==>|writes| N44
    N46["scripts/publishing/content_extractor.py"]
    N45 ==>|reads| N46
    N7 -.->|imports| N46
    N47(["syndication_log.json"])
    N47 ==>|reads| N7
    N7 ==>|writes| N47
    N3 -.->|imports| N36
    N2 -.->|imports| N36
    N45 ==>|reads| N30
    N30 ==>|writes| N42
    N48(["dispatches_data.json"])
    N48 ==>|reads| N5
    N49(["llms.txt"])
    N49 ==>|reads| N5
    N50(["sitemap.xml"])
    N50 ==>|reads| N5
    N45 ==>|reads| N5
    N51(["dispatches/index.html"])
    N5 ==>|writes| N51
    N5 ==>|writes| N49
    N5 ==>|writes| N50
    N52["scripts/traffic/guardrails.py"]
    N31 -.->|imports| N52
    N50 ==>|reads| N31
    N45 ==>|reads| N31
    N42 ==>|reads| N31
    N53(["robots.txt"])
    N31 ==>|writes| N53
    N54(["tools/index.html"])
    N31 ==>|writes| N54
    N49 ==>|reads| N32
    N50 ==>|reads| N32
    N45 ==>|reads| N32
    N32 ==>|writes| N49
    N32 ==>|writes| N50
    N55(["wiki/index.html"])
    N32 ==>|writes| N55
    N56["sovereign/index.html"]
    N37 ==>|fetches| N56
    N57(["data/ledgers/acquisition_pipeline.json"])
    N57 ==>|fetches| N56
    N44 ==>|fetches| N56
    N58(["data/ledgers/capital_ledger.json"])
    N58 ==>|fetches| N56
    N59(["data/ledgers/cash_ledger.json"])
    N59 ==>|fetches| N56
    N60(["data/ledgers/financial_overview.json"])
    N60 ==>|fetches| N56
    N61(["data/ledgers/llm_telemetry.json"])
    N61 ==>|fetches| N56
    N39 ==>|fetches| N56
    N40 ==>|fetches| N56
```

## 6. Data Lineage & Artifact Inventory
| Artifact | On Disk | Size / Lines | Modified (AEDT) | Writers (Producers) | Readers (Consumers) | Health |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| `REPO_MAP.md` | YES | 53.5 KB / 582L | 2027-01-02 14:21 AEDT | `scripts/core/generate_repo_map.py` | `scripts/core/generate_repo_map.py`, `sovereign/index.html` | OK |
| `ResearchFactory/latest_research.md` | YES | 10.7 KB / 130L | 2027-01-02 14:21 AEDT | `scripts/intelligence/research_engine.py` | — | OK |
| `data/ledgers/acquisition_pipeline.json` | YES | 800 B / 34L | 2027-01-02 14:21 AEDT | — | `sovereign/index.html` | OK |
| `data/ledgers/asset_portfolio.json` | YES | 160.1 KB / 4029L | 2027-01-02 14:21 AEDT | `scripts/portfolio/sync_portfolio.py` | `scripts/portfolio/sync_portfolio.py`, `sovereign/index.html` | OK |
| `data/ledgers/capital_ledger.json` | YES | 8.2 KB / 202L | 2027-01-02 14:21 AEDT | — | `sovereign/index.html` | OK |
| `data/ledgers/cash_ledger.json` | YES | 633 B / 15L | 2027-01-02 14:21 AEDT | — | `sovereign/index.html` | OK |
| `data/ledgers/financial_overview.json` | YES | 1.9 KB / 77L | 2027-01-02 14:21 AEDT | — | `sovereign/index.html` | OK |
| `data/ledgers/llm_telemetry.json` | YES | 62.9 KB / 2229L | 2027-01-02 14:21 AEDT | — | `sovereign/index.html` | OK |
| `data/ledgers/market_signals.json` | YES | 31.9 KB / 777L | 2027-01-02 14:21 AEDT | `scripts/intelligence/research_engine.py` | `scripts/intelligence/opportunity_scorer.py`, `scripts/intelligence/research_engine.py`, `sovereign/index.html` | OK |
| `data/ledgers/opportunity_ledger.json` | YES | 105.6 KB / 3361L | 2027-01-02 14:21 AEDT | `scripts/intelligence/opportunity_scorer.py` | `scripts/intelligence/opportunity_scorer.py`, `sovereign/index.html` | OK |
| `data/ledgers/opportunity_seeds.json` | YES | 76 B / 5L | 2027-01-02 14:21 AEDT | — | `scripts/intelligence/opportunity_scorer.py` | OK |
| `data/ledgers/transactions_ledger.json` | YES | 293 B / 13L | 2027-01-02 14:21 AEDT | — | — | Static / Unreferenced |
| `dispatches/index.html` | YES | 26.7 KB / 693L | 2027-01-02 14:21 AEDT | `scripts/traffic/dispatches_compiler.py` | — | OK |
| `dispatches_data.json` | YES | 38.5 KB / 400L | 2027-01-02 14:21 AEDT | — | `scripts/traffic/dispatches_compiler.py` | OK |
| `llms.txt` | YES | 25.8 KB / 119L | 2027-01-02 14:21 AEDT | `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/wiki_compiler.py` | `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/wiki_compiler.py` | OK |
| `robots.txt` | YES | 105 B / 4L | 2027-01-02 14:21 AEDT | `scripts/traffic/matrix_compiler.py` | — | OK |
| `sitemap.xml` | YES | 25.4 KB / 623L | 2027-01-02 14:21 AEDT | `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/wiki_compiler.py` | `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py` | OK |
| `syndication_log.json` | YES | 1.1 KB / 22L | 2027-01-02 14:21 AEDT | `scripts/publishing/devto_adapter.py` | `scripts/publishing/devto_adapter.py` | OK |
| `tools/index.html` | YES | 48.1 KB / 734L | 2027-01-02 14:21 AEDT | `scripts/traffic/matrix_compiler.py` | — | OK |
| `tools/registry.json` | YES | 211.1 KB / 5668L | 2027-01-02 14:21 AEDT | — | `scripts/portfolio/sync_portfolio.py`, `scripts/publishing/content_extractor.py`, `scripts/traffic/demand_harvester.py`, `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py` | OK |
| `validated_demand.json` | YES | 27.4 KB / 699L | 2027-01-02 14:21 AEDT | `scripts/traffic/demand_harvester.py` | `scripts/intelligence/opportunity_scorer.py`, `scripts/portfolio/sync_portfolio.py`, `scripts/traffic/matrix_compiler.py` | OK |
| `wiki/index.html` | YES | 4.7 KB / 72L | 2027-01-02 14:21 AEDT | `scripts/traffic/wiki_compiler.py` | — | OK |

## 7. Integration & Dependency Health
### LLM Providers & Router Usage
- **Unified Router (`scripts/core/llm_router.py`):** `scripts/acquisition/deal_evaluator.py`, `scripts/config.py`, `scripts/intelligence/opportunity_scorer.py`, `scripts/intelligence/research_engine.py`, `scripts/media/aesthetic_howto/reel_engine.py`
- **Legacy Telemetry Facade (`scripts/config.py`):** `scripts/media/generate_carousel.py`, `scripts/media/generate_reel.py`, `scripts/media/reels_engine/build_reel.py`, `scripts/publishing/publish_to_blogger.py`, `scripts/publishing/stage_and_transform.py`
- **Direct Provider Calls (Bypassing Router):** `scripts/core/generate_repo_map.py`, `scripts/media/reels_engine/generate_payload.py`, `scripts/traffic/demand_harvester.py`

### External Services & API Domains
| Domain | Consuming Scripts |
| :--- | :--- |
| `api.frankfurter.app` | `scripts/finance/reconcile_revenue.py` |
| `api.groq.com` | `scripts/media/reels_engine/generate_payload.py`, `scripts/traffic/demand_harvester.py` |
| `api.gumroad.com` | `scripts/finance/reconcile_revenue.py`, `scripts/portfolio/sync_portfolio.py` |
| `creativecommons.org` | `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py` |
| `dev.to` | `scripts/publishing/devto_adapter.py` |
| `duckduckgo.com` | `scripts/traffic/demand_harvester.py` |
| `fmframeworks.gumroad.com` | `scripts/finance/test_financial_integrity.py`, `scripts/publishing/publish_to_blogger.py`, `scripts/publishing/stage_and_transform.py`, `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/matrix_compiler.py` |
| `fonts.googleapis.com` | `scripts/media/generate_carousel.py`, `scripts/media/generate_reel.py` |
| `generativelanguage.googleapis.com` | `scripts/media/reels_engine/generate_payload.py` |
| `github.com` | `scripts/core/generate_repo_map.py`, `scripts/intelligence/research_engine.py` |
| `graph.facebook.com` | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_carousel.py`, `scripts/media/publish_reel.py` |
| `hn.algolia.com` | `scripts/intelligence/research_engine.py` |
| `news.ycombinator.com` | `scripts/intelligence/research_engine.py` |
| `oauth2.googleapis.com` | `scripts/publishing/publish_to_blogger.py` |
| `openrouter.ai` | `scripts/core/generate_repo_map.py`, `scripts/core/llm_router.py`, `scripts/media/reels_engine/generate_payload.py` |
| `raw.githubusercontent.com` | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_carousel.py`, `scripts/media/publish_reel.py` |
| `samsivaji1297-byte.github.io` | `scripts/core/llm_router.py`, `scripts/media/reels_engine/generate_payload.py`, `scripts/portfolio/sync_portfolio.py`, `scripts/publishing/publish_to_blogger.py`, `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/matrix_compiler.py`, `scripts/traffic/wiki_compiler.py` |
| `suggestqueries.google.com` | `scripts/intelligence/research_engine.py`, `scripts/traffic/demand_harvester.py` |
| `www.googleapis.com` | `scripts/portfolio/sync_portfolio.py`, `scripts/publishing/publish_to_blogger.py`, `scripts/traffic/demand_harvester.py` |
| `www.reddit.com` | `scripts/intelligence/research_engine.py` |
| `www.sitemaps.org` | `scripts/traffic/dispatches_compiler.py`, `scripts/traffic/guardrails.py` |

### Secret & Env Surface Area
| Variable / Secret | Workflow Secrets | Python Consumers (`os.getenv` / `environ`) | Status |
| :--- | :--- | :--- | :--- |
| `BLOGGER_BLOG_ID` | `blogger_pipeline.yml` | `scripts/publishing/publish_to_blogger.py` | Configured & Consumed |
| `BLOGGER_CLIENT_ID` | `blogger_pipeline.yml` | `scripts/publishing/publish_to_blogger.py` | Configured & Consumed |
| `BLOGGER_CLIENT_SECRET` | `blogger_pipeline.yml` | `scripts/publishing/publish_to_blogger.py` | Configured & Consumed |
| `BLOGGER_REFRESH_TOKEN` | `blogger_pipeline.yml` | `scripts/publishing/publish_to_blogger.py` | Configured & Consumed |
| `DEVTO_ALLOWED_SECTIONS` | — | `scripts/publishing/devto_adapter.py` | WARN (Code env missing from workflow secrets) |
| `DEVTO_API_KEY` | `devto_syndicator.yml` | `scripts/publishing/devto_adapter.py` | Configured & Consumed |
| `DEVTO_PUBLISH_MODE` | — | `scripts/publishing/devto_adapter.py` | WARN (Code env missing from workflow secrets) |
| `ESTIMATE` | — | `scripts/finance/reconcile_revenue.py` | WARN (Code env missing from workflow secrets) |
| `GEMINI_API_KEY` | `blogger_pipeline.yml`, `intelligence_and_portfolio.yml`, `publishinstagramcarouselengine.yml`, `publishinstagramreel_aesthetichowto.yml`, `publishinstagramreelengine.yml`, `render.yml`, `research_pipeline.yml` | `scripts/config.py`, `scripts/core/llm_router.py`, `scripts/media/reels_engine/generate_payload.py` | Configured & Consumed |
| `GITHUB_REF_NAME` | — | `scripts/media/publish_carousel.py` | Runtime / Optional Env |
| `GITHUB_REPOSITORY` | — | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_carousel.py`, `scripts/media/publish_reel.py` | Runtime / Optional Env |
| `GITHUB_RUN_NUMBER` | — | `scripts/media/reels_engine/build_reel.py`, `scripts/media/reels_engine/generate_payload.py` | WARN (Code env missing from workflow secrets) |
| `GITHUB_SHA` | — | `scripts/media/publish_carousel.py` | WARN (Code env missing from workflow secrets) |
| `GITHUB_STEP_SUMMARY` | — | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_reel.py` | Runtime / Optional Env |
| `GROQ_API_KEY` | `blogger_pipeline.yml`, `intelligence_and_portfolio.yml`, `publishinstagramcarouselengine.yml`, `publishinstagramreel_aesthetichowto.yml`, `publishinstagramreelengine.yml`, `render.yml`, `research_pipeline.yml`, `traffic_harvester.yml` | `scripts/config.py`, `scripts/core/llm_router.py`, `scripts/media/reels_engine/generate_payload.py`, `scripts/traffic/demand_harvester.py` | Configured & Consumed |
| `GSC_CREDENTIALS_JSON` | `intelligence_and_portfolio.yml`, `traffic_harvester.yml` | `scripts/portfolio/sync_portfolio.py`, `scripts/traffic/demand_harvester.py` | Configured & Consumed |
| `GSC_SITE_URL` | `intelligence_and_portfolio.yml`, `traffic_harvester.yml` | `scripts/portfolio/sync_portfolio.py`, `scripts/traffic/demand_harvester.py`, `scripts/traffic/matrix_compiler.py` | Configured & Consumed |
| `GUMROAD_ACCESS_TOKEN` | `intelligence_and_portfolio.yml` | `scripts/finance/reconcile_revenue.py`, `scripts/portfolio/sync_portfolio.py` | Configured & Consumed |
| `HYPOTHESIS` | — | `scripts/finance/reconcile_revenue.py` | WARN (Code env missing from workflow secrets) |
| `IG_ACCESS_TOKEN` | `publishinstagramcarouselengine.yml`, `publishinstagramreel_aesthetichowto.yml`, `publishinstagramreelengine.yml` | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_carousel.py`, `scripts/media/publish_reel.py` | Configured & Consumed |
| `IG_GRAPH_API_VERSION` | — | `scripts/media/publish_carousel.py` | WARN (Code env missing from workflow secrets) |
| `IG_USER_ID` | `publishinstagramcarouselengine.yml`, `publishinstagramreel_aesthetichowto.yml`, `publishinstagramreelengine.yml` | `scripts/media/aesthetic_howto/reel_engine.py`, `scripts/media/publish_carousel.py`, `scripts/media/publish_reel.py` | Configured & Consumed |
| `MANUAL_VERIFIED` | — | `scripts/finance/reconcile_revenue.py` | WARN (Code env missing from workflow secrets) |
| `OPENROUTER_API_KEY` | `intelligence_and_portfolio.yml`, `openrouter-test.yml`, `publishinstagramreel_aesthetichowto.yml`, `render.yml`, `research_pipeline.yml`, `update_repo_map.yml` | `scripts/core/generate_repo_map.py`, `scripts/core/llm_router.py`, `scripts/media/reels_engine/generate_payload.py` | Configured & Consumed |
| `PIPER_VOICES_DIR` | — | `scripts/media/reels_engine/build_reel.py` | WARN (Code env missing from workflow secrets) |
| `REEL_DESIGN` | — | `scripts/media/generate_reel.py` | Runtime / Optional Env |
| `REEL_HOOK_STYLE` | — | `scripts/media/generate_reel.py` | Runtime / Optional Env |
| `REEL_TTS_VOICE` | — | `scripts/media/generate_reel.py` | Runtime / Optional Env |
| `RESEARCH_BATCH_SIZE` | — | `scripts/intelligence/research_engine.py` | Runtime / Optional Env |
| `RESEARCH_TOPIC` | — | `scripts/intelligence/research_engine.py` | Runtime / Optional Env |
| `VERIFIED_API` | — | `scripts/finance/reconcile_revenue.py` | WARN (Code env missing from workflow secrets) |

## 8. File Provenance & Evolution Matrix (`git log`)
| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |
| :--- | :---: | :---: | :---: | :--- |
| `.github/workflows/arepo-inventory.yml` | 2026-12-09 | 2026-12-09 21:24 | 1 | Create arepo-inventory.yml |
| `.github/workflows/blogger_pipeline.yml` | 2026-09-19 | 2026-12-11 10:24 | 7 | Update blogger_pipeline.yml |
| `.github/workflows/build_dispatches.yml` | 2026-12-14 | 2026-12-14 21:51 | 1 | Create build_dispatches.yml |
| `.github/workflows/devto_syndicator.yml` | 2026-12-15 | 2026-12-15 13:31 | 2 | Update devto_syndicator.yml |
| `.github/workflows/download_reel.yml` | 2026-11-03 | 2026-11-03 13:02 | 6 | Update download_reel.yml |
| `.github/workflows/intelligence_and_portfolio.yml` | 2026-12-13 | 2026-12-14 12:36 | 3 | Update intelligence_and_portfolio.yml |
| `.github/workflows/openrouter-test.yml` | 2026-12-11 | 2026-12-11 22:38 | 1 | Create openrouter-test.yml |
| `.github/workflows/publishinstagramcarouselengine.yml` | 2026-11-05 | 2027-01-01 12:03 | 17 | Update publishinstagramcarouselengine.yml |
| `.github/workflows/publishinstagramreel_aesthetichowto.yml` | 2026-12-31 | 2026-12-31 13:36 | 3 | Update publishinstagramreel_aesthetichowto.yml |
| `.github/workflows/publishinstagramreelengine.yml` | 2026-11-05 | 2026-12-15 20:59 | 20 | Update publishinstagramreelengine.yml |
| `.github/workflows/render.yml` | 2027-01-01 | 2027-01-02 13:08 | 4 | Update render.yml |
| `.github/workflows/research_pipeline.yml` | 2026-09-21 | 2026-12-13 13:10 | 7 | Update research_pipeline.yml |
| `.github/workflows/traffic_harvester.yml` | 2026-11-25 | 2026-12-15 12:58 | 8 | Update traffic_harvester.yml |
| `.github/workflows/update_repo_map.yml` | 2026-12-12 | 2026-12-12 21:17 | 5 | Update update_repo_map.yml |
| `scripts/acquisition/deal_evaluator.py` | 2026-12-14 | 2026-12-14 12:35 | 1 | Create deal_evaluator.py |
| `scripts/config.py` | 2026-10-02 | 2026-12-13 12:50 | 10 | Update config.py |
| `scripts/core/generate_repo_map.py` | 2026-12-12 | 2026-12-13 21:20 | 7 | Update generate_repo_map.py |
| `scripts/core/llm_router.py` | 2026-12-13 | 2026-12-13 12:45 | 1 | Create llm_router.py |
| `scripts/finance/capital_allocator.py` | 2026-12-14 | 2026-12-14 12:31 | 1 | Create capital_allocator.py |
| `scripts/finance/reconcile_revenue.py` | 2026-12-14 | 2026-12-14 10:20 | 1 | Create reconcile_revenue.py |
| `scripts/finance/test_financial_integrity.py` | 2026-12-14 | 2026-12-14 10:23 | 1 | Create test_financial_integrity.py |
| `scripts/intelligence/opportunity_scorer.py` | 2026-12-13 | 2026-12-13 13:32 | 2 | Update opportunity_scorer.py |
| `scripts/intelligence/research_engine.py` | 2026-12-13 | 2026-12-13 13:18 | 3 | Update research_engine.py |
| `scripts/media/aesthetic_howto/reel_engine.py` | 2026-12-31 | 2026-12-31 13:25 | 5 | Update reel_engine.py |
| `scripts/media/generate_carousel.py` | 2026-11-05 | 2027-01-01 13:07 | 29 | Update generate_carousel.py |
| `scripts/media/generate_reel.py` | 2026-11-07 | 2026-12-12 21:29 | 35 | Update generate_reel.py |
| `scripts/media/publish_carousel.py` | 2026-11-07 | 2027-01-01 12:01 | 8 | Update publish_carousel.py |
| `scripts/media/publish_reel.py` | 2026-11-09 | 2026-12-12 21:30 | 14 | Update publish_reel.py |
| `scripts/media/reels_engine/build_reel.py` | 2027-01-01 | 2027-01-02 14:17 | 11 | Update build_reel.py |
| `scripts/media/reels_engine/generate_payload.py` | 2027-01-02 | 2027-01-02 14:19 | 5 | Update hook_setup and hook_payoff default values |
| `scripts/portfolio/sync_portfolio.py` | 2026-12-13 | 2026-12-14 12:56 | 2 | Update sync_portfolio.py |
| `scripts/publishing/content_extractor.py` | 2026-12-15 | 2026-12-15 13:27 | 2 | Update content_extractor.py |
| `scripts/publishing/devto_adapter.py` | 2026-12-15 | 2026-12-15 13:29 | 2 | Update devto_adapter.py |
| `scripts/publishing/publish_to_blogger.py` | 2026-09-19 | 2026-12-11 10:23 | 13 | Update publish_to_blogger.py |
| `scripts/publishing/stage_and_transform.py` | 2026-09-19 | 2026-12-11 10:48 | 39 | Update stage_and_transform.py |
| `scripts/traffic/demand_harvester.py` | 2026-11-25 | 2026-12-12 10:07 | 15 | Rename demand_harvester.py to scripts/traffic/demand_ha… |
| `scripts/traffic/dispatches_compiler.py` | 2026-12-14 | 2026-12-14 21:51 | 1 | Create dispatches_compiler.py |
| `scripts/traffic/guardrails.py` | 2026-12-05 | 2026-12-12 10:08 | 3 | Rename guardrails.py to scripts/traffic/guardrails.py |
| `scripts/traffic/matrix_compiler.py` | 2026-10-27 | 2026-12-12 10:10 | 18 | Rename matrix_compiler.py to scripts/traffic/matrix_com… |
| `scripts/traffic/wiki_compiler.py` | 2026-12-02 | 2026-12-12 10:10 | 2 | Rename wiki_compiler.py to scripts/traffic/wiki_compile… |
| `index.html` | 2026-11-22 | 2026-12-08 10:58 | 9 | Update index.html |
| `sovereign/index.html` | 2026-12-13 | 2026-12-14 12:41 | 2 | Update index.html |
| `wiki/index.html` | 2026-12-02 | 2026-12-02 11:01 | 1 | chore: harvest demand & compile micro-utilities |
| `partners/index.html` | 2026-12-01 | 2026-12-01 12:21 | 3 | Update index.html |

## 9. Python Engines & Modules (Full Repo Scan)
### `scripts/acquisition/deal_evaluator.py` (618 lines)
- **Purpose (docstring):** Division V — Acquisition Due-Diligence & Valuation Engine.
- **Imports:** `__future__, core.llm_router, datetime, decimal, json, os, pathlib, re, sys, typing`
- **Signatures:** `now_aedt_iso(), d_opt(value), q_money(value), q_str(value), read_json_safe(path, default), atomic_write_json(path, payload), _extract_aud_value(target, aud_keys, generic_keys, default_currency), classify_evidence_quality(target, has_any_financials), _deterministic_diligence_and_risks(target, evidence_quality, valuation, missing_inputs, status), _has_any_llm_key(), _enrich_target_with_llm(target, evidence_quality, valuation, missing_inputs, status), evaluate_target(raw_target, deployable_headroom_aud)` ...

### `scripts/config.py` (190 lines)
- **Purpose (docstring):** Backward-compatible Multi-Provider LLM configuration facade.
- **Imports:** `__future__, core.llm_router, google, google.genai.errors, groq, inspect, os, pathlib, random, sys, time, typing`
- **Env / Secrets:** `GEMINI_API_KEY, GROQ_API_KEY`
- **Signatures:** `get_client(), get_groq_client(), _infer_caller_task(), _normalize_tier(tier), call_with_fallback(gemini_api_func_builder, groq_api_func_builder, model_chain, max_retries_per_model, initial_delay, backoff_factor)`

### `scripts/core/generate_repo_map.py` (1315 lines)
- **Purpose (docstring):** Zero-Dependency Repository Process, Dependency, Lineage, Operational & Delta Mapper (v4 - Single File).
- **Imports:** `__future__, ast, datetime, hashlib, html.parser, json, os, pathlib, re, subprocess, time, typing, urllib.error, urllib.request`
- **Inputs (Reads):** `REPO_MAP.md`
- **Outputs (Writes):** `REPO_MAP.md`
- **External APIs:** `github.com, openrouter.ai`
- **Env / Secrets:** `OPENROUTER_API_KEY`
- **Signatures:** `sha256_text(text), format_size(num_bytes), get_git_provenance(rel_path), _cron_utc_to_aedt(cron_expr), _extract_str_literals(node, var_paths), class PyFileAnalyzer, __init__(rel_path, source), analyze(), _normalize_var_literal(raw), _classify_artifact(candidate), visit_Assign(node), visit_AnnAssign(node)` ...

### `scripts/core/llm_router.py` (458 lines)
- **Purpose (docstring):** Unified 3-tier Multi-LLM Router with AEDT daily telemetry & free-tier safety guards.
- **Imports:** `__future__, datetime, google, google.genai, groq, json, os, pathlib, re, time, typing, urllib.error, urllib.request`
- **External APIs:** `openrouter.ai, samsivaji1297-byte.github.io`
- **Env / Secrets:** `GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY`
- **Signatures:** `now_aedt(), now_aedt_iso(), today_aedt_str(), _empty_provider_stats(), _empty_telemetry(date_str), load_telemetry(path), save_telemetry(data, path), record_telemetry(), openrouter_remaining_today(path), parse_json_response(text), _call_gemini(system_prompt, user_prompt, json_mode, temperature, max_tokens), _call_groq(system_prompt, user_prompt, json_mode, temperature, max_tokens)` ...

### `scripts/finance/capital_allocator.py` (698 lines)
- **Purpose (docstring):** Division IV & VI — Deterministic Capital Allocation & Scenario Engine.
- **Imports:** `__future__, datetime, decimal, json, pathlib, re, typing`
- **Signatures:** `now_aedt(), now_aedt_iso(), parse_iso_aedt(timestamp_str), d(value, default), q_money(value), q_str(value), resolve_project_root(), read_json_safe(path, default), atomic_write_json(path, payload), _extract_portfolio_assets(portfolio_raw), _compute_committed_capital(capital_ledger, cash_ledger), _compute_monthly_opex(cash_ledger, portfolio_raw, reference_now)` ...

### `scripts/finance/reconcile_revenue.py` (1415 lines)
- **Purpose (docstring):** Division II & III — Gumroad Ingestion, Financial Reconciliation & Asset Economics.
- **Imports:** `__future__, datetime, decimal, hashlib, json, os, pathlib, re, time, typing, urllib.error, urllib.parse, urllib.request`
- **External APIs:** `api.frankfurter.app, api.gumroad.com`
- **Env / Secrets:** `ESTIMATE, GUMROAD_ACCESS_TOKEN, HYPOTHESIS, MANUAL_VERIFIED, VERIFIED_API`
- **Signatures:** `now_aedt(), now_aedt_iso(), to_aedt_iso(timestamp_str), parse_iso_aedt(timestamp_str), d(value, default), q_money(value), q_rate(value), q_str(value), r_str(value), cents_to_decimal(cents_value), resolve_project_root(), read_json_safe(path, default)` ...

### `scripts/finance/test_financial_integrity.py` (472 lines)
- **Purpose (docstring):** Deterministic unit test suite for Project Sovereign Financial Integrity.
- **Imports:** `__future__, datetime, decimal, json, pathlib, reconcile_revenue, sys, tempfile, unittest`
- **External APIs:** `fmframeworks.gumroad.com`
- **Signatures:** `class FakeGumroadClient, __init__(sales, products, payouts, sales_error, payouts_error), fetch_sales(), fetch_products(), fetch_payouts(), class TestFinancialIntegrity, setUp(), test_decimal_multicurrency_precision(), test_refund_and_fee_deduction_invariant(), test_duplicate_external_tx_id_idempotency_and_failure_preservation(), test_unpaid_gross_revenue_separated_from_available_cash(), test_asset_economic_classification_and_attention_alerts()`

### `scripts/intelligence/opportunity_scorer.py` (668 lines)
- **Purpose (openrouter):** Scores opportunities using 11 weighted factors from demand, market signals, and seeds, outputting routed recommendations with epistemic provenance. Reads validated_demand.json, market_signals.json, opportunity_seeds.json; mutates opportunity_ledger.json; calls LLM router for enrichment. <!-- sha256:edb984da7f18be899d39e68603ca025e92ac69a28e1f9243c3c5409ebb402329 -->
- **Imports:** `__future__, core.llm_router, datetime, json, math, pathlib, re, sys, typing, urllib.parse`
- **Inputs (Reads):** `data/ledgers/market_signals.json, data/ledgers/opportunity_ledger.json, data/ledgers/opportunity_seeds.json, validated_demand.json`
- **Outputs (Writes):** `data/ledgers/opportunity_ledger.json`
- **Signatures:** `now_aedt_iso(), _slugify(text), _read_json_safe(path), _clamp_10(value), _extract_slug_from_url(url_or_path), _build_gsc_slug_lookup(vd), _extract_candidates(), _deterministic_demand_score(cand), _heuristic_factor_baseline(cand), _normalize_llm_evaluations(parsed, batch), _enrich_batch_with_llm(batch), _determine_routing(score, factors, fit)` ...

### `scripts/intelligence/research_engine.py` (635 lines)
- **Purpose (docstring):** Division 01 — Live-Query Web Intelligence Collector.
- **Imports:** `__future__, core.llm_router, datetime, ddgs, duckduckgo_search, json, os, pathlib, random, re, sys, time, typing, urllib.error, urllib.parse, urllib.request`
- **Inputs (Reads):** `data/ledgers/market_signals.json`
- **Outputs (Writes):** `ResearchFactory/latest_research.md, data/ledgers/market_signals.json`
- **External APIs:** `github.com, hn.algolia.com, news.ycombinator.com, suggestqueries.google.com, www.reddit.com`
- **Env / Secrets:** `RESEARCH_BATCH_SIZE, RESEARCH_TOPIC`
- **Signatures:** `now_aedt(), now_aedt_iso(), slugify_topic(topic), hyphen_slug(topic), _clean_str_list(val), _resolve_seed_path(seed_file), get_random_seed(seed_file), fetch_autocomplete_suggestions(query, timeout), _ddgs_text_resilient(query, max_results), _fetch_reddit_json_fallback(query, limit), _fetch_hn_algolia_fallback(query, limit), _extract_price_mentions(items)` ...

### `scripts/media/aesthetic_howto/reel_engine.py` (1580 lines)
- **Purpose (docstring):** Kallaway-Style Voiced Visual Explainer Reels Engine & Publisher
- **Imports:** `__future__, argparse, asyncio, dataclasses, datetime, decimal, edge_tts, hashlib, json, math, os, pathlib, re, scripts.core.llm_router, shutil, struct, subprocess, sys, tempfile, textwrap, time, typing, urllib.error, urllib.parse, urllib.request, zlib`
- **External APIs:** `graph.facebook.com, raw.githubusercontent.com`
- **Env / Secrets:** `GITHUB_REPOSITORY, GITHUB_STEP_SUMMARY, IG_ACCESS_TOKEN, IG_USER_ID`
- **Signatures:** `resolve_project_root(), class BeatSpec, class TopicSpec, class TextLayer, class Sprite, class CursorMove, class TypingLine, class CaptionChunk, class SceneVoice, class RenderedCard, class DirectorPlan, _clean_text(raw, keep_newlines)` ...

### `scripts/media/generate_carousel.py` (605 lines)
- **Purpose (ast):** —
- **Imports:** `argparse, config, datetime, google.genai, html, json, pathlib, playwright.sync_api, random, re, shutil, subprocess, sys, zoneinfo`
- **External APIs:** `fonts.googleapis.com`
- **Signatures:** `resolve_project_root(), load_json_safe(path, default), load_inventory(), load_history(), save_history(entry, history), normalize_text(text), count_words(text), sanitize_html_lines(text), pick_next_door(inventory, history, force_door), extract_json_object(raw_text), build_prompt(door, inventory, slide_count, retry_feedback), format_structured_caption(data, door)` ...

### `scripts/media/generate_reel.py` (3097 lines)
- **Purpose (ast):** —
- **Imports:** `asyncio, concurrent.futures, config, datetime, edge_tts, inspect, json, math, os, pathlib, playwright.sync_api, random, re, shutil, subprocess, sys`
- **External APIs:** `fonts.googleapis.com`
- **Env / Secrets:** `REEL_DESIGN, REEL_HOOK_STYLE, REEL_TTS_VOICE`
- **Signatures:** `resolve_project_root(), ensure_dependencies(), _choose_design_id(), _enforce_ig_cta(raw_footer, product, theme, cta_mode), generate_modular_reel_content(), gemini_builder(model_name), execute(), groq_builder(model_name), execute(), _normalize_content_payload(content), _prepare_tts_text(text), _probe_audio_duration(audio_path)` ...

### `scripts/media/publish_carousel.py` (245 lines)
- **Purpose (ast):** —
- **Imports:** `json, os, pathlib, re, requests, time`
- **External APIs:** `graph.facebook.com, raw.githubusercontent.com`
- **Env / Secrets:** `GITHUB_REF_NAME, GITHUB_REPOSITORY, GITHUB_SHA, IG_ACCESS_TOKEN, IG_GRAPH_API_VERSION, IG_USER_ID`
- **Signatures:** `resolve_project_root(), load_metadata(), collect_slide_files(metadata), pre_publish_gate(slide_files, metadata, caption, first_comment), resolve_public_asset_url(asset_path, cache_buster), wait_for_container_ready(creation_id, max_attempts, delay_seconds), publish_carousel_to_ig()`

### `scripts/media/publish_reel.py` (286 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, os, pathlib, re, requests, sys, time`
- **External APIs:** `graph.facebook.com, raw.githubusercontent.com`
- **Env / Secrets:** `GITHUB_REPOSITORY, GITHUB_STEP_SUMMARY, IG_ACCESS_TOKEN, IG_USER_ID`
- **Signatures:** `resolve_project_root(), get_reel_public_url(video_path), load_reel_metadata(output_dir), _clean_ig_caption_text(raw_text), _limit_hashtags(raw_hashtags, max_tags), _verify_original_non_watermarked_render(video_path, metadata), build_product_caption_and_comment(metadata), write_telemetry_summary(metadata, metadata_path, creation_id, media_id), ensure_url_accessible(url, max_retries, delay), wait_for_reel_ready(creation_id, max_attempts, delay_seconds), publish_reel_to_ig()`

### `scripts/media/reels_engine/build_reel.py` (958 lines)
- **Purpose (docstring):** Standalone Reels Explainer Engine Builder (the_finalmindset) - v7
- **Imports:** `__future__, argparse, asyncio, datetime, edge_tts, hashlib, inspect, json, logging, os, pathlib, piper, piper.config, playwright.sync_api, shutil, subprocess, sys, tempfile, time, typing, wave, zoneinfo`
- **Env / Secrets:** `GITHUB_RUN_NUMBER, PIPER_VOICES_DIR`
- **Signatures:** `require_binary(name), run_cmd(cmd, label), probe_duration(media_path), validate_single_payload(data), resolve_seed_and_variant(raw_json, cli_seed, no_rotate), async _edge_tts_save_with_boundaries(text, voice, rate, out_mp3), async _collect(), _edge_tts_synth_beat(beat_id, vo_line, voice, tts_rate, out_mp3), _synthesize_edge_tts_with_rotation(beats, primary_voice, tts_rate, work_dir), _synthesize_piper_tts(beats, piper_voice, tts_rate, work_dir), build_phrase_cues(vo_line, lead_in_s, spoken_dur_s, word_events), apply_audio_driven_timings(payload, clip_durations_by_id, word_events_by_id)` ...

### `scripts/media/reels_engine/generate_payload.py` (411 lines)
- **Purpose (docstring):** LLM Dynamic Payload Generator for Obsidian Dossier Reels Engine (the_finalmindset) - v7
- **Imports:** `__future__, argparse, hashlib, json, logging, os, pathlib, re, scripts.core, sys, typing, urllib.error, urllib.request`
- **External APIs:** `api.groq.com, generativelanguage.googleapis.com, openrouter.ai, samsivaji1297-byte.github.io`
- **Env / Secrets:** `GEMINI_API_KEY, GITHUB_RUN_NUMBER, GROQ_API_KEY, OPENROUTER_API_KEY`
- **Signatures:** `find_repo_root(start), load_fm_context(repo_root, seed_int), extract_json_object(raw_text), _http_post_json(url, headers, body, timeout), call_llm_providers(repo_root, system_prompt, user_prompt), normalize_and_validate_payload(raw, provider), fallback_from_static_pool(fallback_path, seed_int), main()`

### `scripts/portfolio/sync_portfolio.py` (570 lines)
- **Purpose (docstring):** Division 04 — Asset Ownership Engine.
- **Imports:** `__future__, datetime, google.oauth2, googleapiclient.discovery, html, json, os, pathlib, re, typing, urllib.error, urllib.parse, urllib.request`
- **Inputs (Reads):** `data/ledgers/asset_portfolio.json, tools/registry.json, validated_demand.json`
- **Outputs (Writes):** `data/ledgers/asset_portfolio.json`
- **External APIs:** `api.gumroad.com, samsivaji1297-byte.github.io, www.googleapis.com`
- **Env / Secrets:** `GSC_CREDENTIALS_JSON, GSC_SITE_URL, GUMROAD_ACCESS_TOKEN`
- **Signatures:** `now_aedt_iso(), file_mtime_aedt(path), resolve_base_url(), _read_json_safe(path), _extract_html_title(html_text, fallback), _slug_to_title(slug), _normalize_path_key(url_or_path), fetch_gsc_page_metrics(), _load_tools_metadata_map(), discover_utilities(base_url, gsc_metrics), discover_wiki_pages(base_url, gsc_metrics, utility_slugs), _extract_gumroad_slug(prod)` ...

### `scripts/publishing/content_extractor.py` (483 lines)
- **Purpose (ast):** —
- **Imports:** `__future__, html, html.parser, json, pathlib, re, urllib.parse`
- **Inputs (Reads):** `tools/registry.json`
- **Signatures:** `is_index_or_external_url(url), parse_llms_txt(path), resolve_local_html_path(url), extract_slug(url), is_blocked_url(href), word_count(text), class _HtmlToMarkdownParser, __init__(), _emit(text), _should_skip_attrs(attrs), handle_starttag(tag, attrs), handle_endtag(tag)` ...

### `scripts/publishing/devto_adapter.py` (235 lines)
- **Purpose (ast):** —
- **Imports:** `__future__, argparse, content_extractor, datetime, json, os, pathlib, re, urllib.error, urllib.request`
- **Inputs (Reads):** `syndication_log.json`
- **Outputs (Writes):** `syndication_log.json`
- **External APIs:** `dev.to`
- **Env / Secrets:** `DEVTO_ALLOWED_SECTIONS, DEVTO_API_KEY, DEVTO_PUBLISH_MODE`
- **Signatures:** `_env_bool(name, default), _env_int(name, default), load_log(), save_log(log_data), _sanitize_tags(raw_tags), _latest_activity_timestamp(log_data), build_devto_payload(article), post_to_devto(api_key, payload), main(dry_run_override)`

### `scripts/publishing/publish_to_blogger.py` (468 lines)
- **Purpose (ast):** —
- **Imports:** `__future__, config, datetime, google.auth.transport.requests, google.genai, google.oauth2.credentials, googleapiclient.discovery, html, json, os, pathlib, random, re, sys, time, urllib.request, yaml`
- **External APIs:** `fmframeworks.gumroad.com, oauth2.googleapis.com, samsivaji1297-byte.github.io, www.googleapis.com`
- **Env / Secrets:** `BLOGGER_BLOG_ID, BLOGGER_CLIENT_ID, BLOGGER_CLIENT_SECRET, BLOGGER_REFRESH_TOKEN`
- **Signatures:** `resolve_project_root(), get_blogger_service(), fetch_canonical_citations(), parse_markdown_file(filepath), strip_existing_json_ld(text), extract_description_from_body(body, title), clean_html_output(raw_html), inject_json_ld_schema(title, html_body, tags, description), transform_markdown_to_html(markdown_text, title, citations), _gemini_func_builder(target_model), _api_call(), _groq_func_builder(target_model)` ...

### `scripts/publishing/stage_and_transform.py` (458 lines)
- **Purpose (ast):** —
- **Imports:** `config, datetime, google.genai, json, pathlib, re, sys`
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

### `scripts/traffic/dispatches_compiler.py` (1041 lines)
- **Purpose (docstring):** Standalone Human Attention & Traffic Division Static Site Generator.
- **Imports:** `__future__, datetime, html, json, pathlib, xml.etree.ElementTree`
- **Inputs (Reads):** `dispatches_data.json, llms.txt, sitemap.xml, tools/registry.json`
- **Outputs (Writes):** `dispatches/index.html, llms.txt, sitemap.xml`
- **External APIs:** `fmframeworks.gumroad.com, samsivaji1297-byte.github.io, www.sitemaps.org`
- **Signatures:** `esc(value), safe_jsonld(payload), load_entries(), discover_existing_tools_and_wiki(), split_paragraphs(text), render_topbar(current), render_footer(), render_entry_page(entry, idx, all_entries, existing_mesh, today_iso), render_hub_page(entries, existing_mesh, today_iso), safe_append_sitemap(entries, today_iso), safe_append_llms_txt(entries), main()`

### `scripts/traffic/guardrails.py` (246 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, pathlib, xml.etree.ElementTree`
- **External APIs:** `www.sitemaps.org`
- **Signatures:** `class GuardrailError, _entry_key(entry), load_existing_registry(registry_path), extract_registry_slugs(entries), merge_registry_entries(existing_entries, incoming_entries), guarded_write_registry(candidate_entries, registry_path, min_floor, preserve_container_dict), load_existing_sitemap_urls(sitemap_path), guarded_write_sitemap(candidate_urls, sitemap_path, min_floor)`

### `scripts/traffic/matrix_compiler.py` (1198 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, guardrails, html, json, os, shutil`
- **Inputs (Reads):** `sitemap.xml, tools/registry.json, validated_demand.json`
- **Outputs (Writes):** `robots.txt, tools/index.html`
- **External APIs:** `creativecommons.org, fmframeworks.gumroad.com, samsivaji1297-byte.github.io`
- **Env / Secrets:** `GSC_SITE_URL`
- **Signatures:** `resolve_base_url(), utility_page_url(slug), hub_page_url(), build_triangulated_jsonld(title, slug, description, category, faq_items), compile_llms_txt(tools_manifest, wiki_manifest, output_path), _core_slug_tokens(slug), is_valid_new_slug(slug, active_slugs), load_persistent_registry(), _find_page_metrics(slug, gsc_page_metrics), merge_and_prune_utilities(existing_utils, fresh_utils, gsc_page_metrics), save_persistent_registry(utilities), cleanup_stale_folders(active_slugs)` ...

### `scripts/traffic/wiki_compiler.py` (534 lines)
- **Purpose (ast):** —
- **Imports:** `datetime, json, os, pathlib, re`
- **Inputs (Reads):** `llms.txt, sitemap.xml, tools/registry.json`
- **Outputs (Writes):** `llms.txt, sitemap.xml, wiki/index.html`
- **External APIs:** `creativecommons.org, samsivaji1297-byte.github.io`
- **Signatures:** `slugify(text), escape_html(text), load_tools_registry(), build_wiki_jsonld(entry, page_url), render_wiki_page(entry, related_tools), render_wiki_index(entries), sync_llms_txt(entries), sync_sitemap(entries), main()`

## 10. HTML Hubs & Command Interfaces
### `index.html` (1073 lines)
- **Client Storage/Query:** No
- **Fetched Artifacts (0):** —
- **Internal Routes (8):** `./`, `./llms.txt`, `./partners/`, `./tools/90-minute-block-yield-scorecard/`, `./tools/digital-product-revenue-calculator/`, `./wiki/`, `./wiki/90-minute-execution-compression/`, `/FMMediaEnterprises-Hub/partners/`
- **External Destinations (3):** `https://fmframeworks.gumroad.com/l/90Minute-ProtocolTracker?wanted=true`, `https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/`
- **Interactive Inputs/Controls:** `button#resetDiagBtn`
- **JS Functions:** `evaluateAndRender, readSelections, resetDiagnostic`

### `sovereign/index.html` (1336 lines)
- **Client Storage/Query:** No
- **Fetched Artifacts (9):** `REPO_MAP.md`, `data/ledgers/acquisition_pipeline.json`, `data/ledgers/asset_portfolio.json`, `data/ledgers/capital_ledger.json`, `data/ledgers/cash_ledger.json`, `data/ledgers/financial_overview.json`, `data/ledgers/llm_telemetry.json`, `data/ledgers/market_signals.json`, `data/ledgers/opportunity_ledger.json`
- **Internal Routes (0):** —
- **External Destinations (0):** —
- **Interactive Inputs/Controls:** `input#assetSearch`, `input#oppSearch`, `select#assetClassFilter`, `select#assetTierFilter`, `select#assetTypeFilter`, `select#oppRouteFilter`
- **JS Functions:** `apiStatusBadge, classBadge, esc, fetchJsonSafe, fetchTextSafe, fmtAud, fmtNum, fmtPct, init, parseRepoMapWorkflows, renderAssets, renderCapitalAndAcquisitions, renderExecutive, renderOpportunities, renderSystemHealth, routeBadge, tierBadge, updateAedtClock`

### `wiki/index.html` (72 lines)
- **Client Storage/Query:** No
- **Fetched Artifacts (0):** —
- **Internal Routes (0):** —
- **External Destinations (9):** `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/partners/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/tools/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/90-minute-execution-compression/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/compression-velocity-ratio/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/intent-first-micro-utility/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/sovereign-operator-loop/`, `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/wiki/zero-cac-syndicate-distribution/`
- **Interactive Inputs/Controls:** —
- **JS Functions:** `—`

### `partners/index.html` (79 lines)
- **Client Storage/Query:** Yes
- **Fetched Artifacts (0):** —
- **Internal Routes (0):** —
- **External Destinations (1):** `https://fmframeworks.gumroad.com/affiliates`
- **Interactive Inputs/Controls:** `input#affId`
- **JS Functions:** `copySwipe, renderVault, updateLinks`

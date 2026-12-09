content_hub.html that sits at the base repo, latest code base came from this Gemini Chat: [https://gemini.google.com/app/8e64b06e15613a2c] - [Strategic Upgrades of Automation Engine], with a lot of the upgrades, and latest code base sitting inside of AI Google Studio called: [Further Upgrades for content_hub.html], link: [https://aistudio.google.com/prompts/1G0OUZpshif4U-8qysYrlEn7t845uZADy]



# FMMediaEnterprises-Hub — Repository Documentation

## Pipelines Overview / Breakdown

### IG Reel Pipeline / Workflow
* **Workflow:** `.github/workflows/publishreelengine.yml`
* **Python Engines:** `ContentFactory/reels/generate_reel.py` and `ContentFactory/reels/publish_reel.py`

#### Pipeline File Inventory (For Your Tracking)

| File | Role in IG Reel Pipeline | Status |
| :--- | :--- | :--- |
| `.github/workflows/publishreelengine.yml` | GitHub Actions runner (`cron: 30 */2 * * *` + `workflow_dispatch`) | Updated (`git add` includes `reel_metadata.json`) |
| `config.py` | Shared Groq/Gemini fallback cascade across all engines | Unchanged |
| `ContentFactory/reels/generate_reel.py` | Script generation, AU neural TTS + mastering, HTML/SVG render, MP4 mux, metadata export | Upgraded |
| `ContentFactory/reels/publish_reel.py` | GitHub CDN verification, Meta Reels ingestion, product-matched captions, telemetry summary | Upgraded |
| `ContentFactory/reels/template.html` | Auto-generated HTML/CSS/SVG motion canvas written by `generate_reel.py` | Generated at runtime |
| `ContentFactory/reels/output/output-reel.mp4` | Final 1080×1920 @ 30fps H.264 + AAC Reel committed for Meta CDN | Generated at runtime |
| `ContentFactory/reels/output/reel_metadata.json` | Telemetry tag file (`product`, `angle_id`, `hook_style`, `voice`, `ig_post_id`) | Generated at runtime |

---

# Operator Map: Autonomous IG Reel Engine

## 1. System Snapshot
- **Workflow Name:** Autonomous Video Reel Engine (Every 2 Hours)
- **Workflow File:** `.github/workflows/publishreelengine.yml`
- **Schedule:** Runs 12x/day (`30 */2 * * *` UTC)
  - **Local Time (AEDT / UTC+11):** `1:30, 3:30, 5:30, 7:30, 9:30, 11:30` (AM & PM)
  - **Manual Trigger:** GitHub → **Actions** → *Autonomous Video Reel Engine (Every 2 Hours)* → **Run workflow** (also uploads a 3-day downloadable `rendered-reel-preview` video artifact)
- **Products Promoted (Rotating 50/50):**
  1. **The Compression System** *(90-minute sprint to build and ship a digital product)*
  2. **The 90-Minute Protocol: 30-Day Identity Tracker** *(daily 90-min focus block + 30-day execution proof)*
- **Primary CTA:** Bio / link in bio

---

## 2. How It Runs (End-to-End Flow)
1. **Script & Angle Selection:** Picks 1 of 6 product angles and generates a 7-beat conversational script (`Hook → Lock-In → 3 Steps → Save/Send Takeaway → Bio CTA`) using Groq first, falling back to Gemini if needed.
2. **Voice & Motion Render:** Speaks the script in an Australian neural voice (`en-AU-WilliamMultilingualNeural`), masters the audio via FFmpeg, renders a `1080×1920` @ 30fps dark-mode motion-graphics video in headless Chromium, and tags the run in `reel_metadata.json`.
3. **Free CDN Commit:** Commits `output-reel.mp4` and `reel_metadata.json` back to `main` (`[skip ci]`) so Instagram can ingest the video from GitHub's raw file URL.
4. **Publish & Log:** Uploads the Reel to Instagram with frame `0` as the cover, writes a product-matched caption + hashtags, attempts an optional engagement comment, and prints a **Telemetry Summary Table** on the GitHub Actions run page.

---

## 3. Component & Blast-Radius Map

| Component | Role | Shared? | Change Risk |
|---|---|---|---|
| `.github/workflows/publishreelengine.yml` | Schedule, runner setup, CDN commit, triggers scripts | Reel-only | Low |
| `config.py` | LLM routing (`openai/gpt-oss-20b/120b` → `gemini-3.8/3.6-flash`) | **YES (All engines)** | **High** — edits affect Carousels & other engines |
| `ContentFactory/reels/generate_reel.py` | Angles, script prompt, AU voice, visuals, MP4 export, metadata | Reel-only | Medium |
| `ContentFactory/reels/publish_reel.py` | CDN check, Meta Graph API v19.0 upload, IG captions, telemetry | Reel-only | Medium |
| `ContentFactory/reels/output/output-reel.mp4` | Rendered video asset (overwritten every run) | Overwritten | Safe to ignore |
| `ContentFactory/reels/output/reel_metadata.json` | Run metadata (`product`, `angle_id`, `hook_style`, `ig_post_id`) | Overwritten | Safe to ignore |

*(Sibling system tracked separately: `ContentFactory/carousel/` has its own generator, publisher, and workflow YAML.)*

---

## 4. Secrets & External Dependencies
- **GitHub Repository Secrets Required:**
  - `GROQ_API_KEY` *(Primary LLM script generation)*
  - `GEMINI_API_KEY` *(Fallback LLM script generation)*
  - `IG_ACCESS_TOKEN` *(Meta Graph API v19.0 publishing)*
  - `IG_USER_ID` *(Target Instagram Business/Creator account)*
- **Zero-Cost External Services:**
  - Microsoft Edge TTS (`edge-tts` — no API key; falls back to silent `anullsrc` if unreachable)
  - GitHub Raw CDN (`raw.githubusercontent.com`)
  - Meta Graph API (`v19.0`)

---

## 5. Operator Levers (What You Can Direct Without Coding)
- **Posting Cadence:** Adjust how many times a day it posts (currently every 2 hours) or add quiet hours during Australian night-time.
- **Product Split:** Skew rotation toward *The Compression System* vs. *The 90-Minute Protocol*, or add another product.
- **Voice & Pacing:** Swap voice via `REEL_TTS_VOICE` env var (default `en-AU-WilliamMultilingualNeural`), adjust speed via `REEL_TTS_RATE`, or layer background audio/SFX.
- **Visual Templates:** Add new visual themes/layouts while keeping audio, timing, and publishing unchanged.
- **Conversion Funnel:** Switch `footerLabel` + IG captions between *Link in Bio* and *DM Automation Keyword* (e.g., `"Comment FM"`).

---

## 6. Telemetry & Weekly Review Loop

### Active Angles Currently Rotating
- **The Compression System:**
  - `comp_overresearch_sprint` *(Hook style: `bottleneck_callout`)*
  - `comp_tweak_trap` *(Hook style: `cost_of_inaction`)*
  - `comp_course_myth` *(Hook style: `contrarian_truth`)*
- **The 90-Minute Protocol: 30-Day Identity Tracker:**
  - `proto_motivation_trap` *(Hook style: `bottleneck_callout`)*
  - `proto_streak_break` *(Hook style: `diagnostic_pain`)*
  - `proto_busywork_math` *(Hook style: `contrarian_truth`)*

### How to Iterate Using IG Insights
1. Open the **GitHub Actions** run → scroll to the **Summary** table (`IG Post ID`, `Product Focus`, `Angle ID`, `Hook Style`, `Hook Line`).
2. Match top-performing Reels in **Instagram Insights** (retention, saves, shares, bio clicks) back to their `angle_id` and `hook_style`.
3. Drop a one-line directive into a chat like:
   > *"In `generate_reel.py`, drop `comp_tweak_trap`, make 70% of hooks `bottleneck_callout` style, and add 3 new angles around `proto_streak_break`."*

---

## 7. Watchouts & Maintenance Notes
- **Repo Size Over Time:** Because `output-reel.mp4` is committed to git 12 times a day to serve as a free CDN, the repo's git history will steadily grow over months (can be reset/squashed periodically without affecting the code).
- **Meta Token Expiry / Permissions:**
  - If Reels stop publishing, check `IG_ACCESS_TOKEN` expiration/permissions first.
  - The optional post-publish auto-comment requires `instagram_manage_comments` permission; if missing, Meta skips the comment (`(#10)`) while the Reel still publishes normally.
- **No Push Trigger:** Editing `generate_reel.py` does not auto-run the workflow—trigger **Run workflow** manually in Actions if you want an immediate test after a change.


---

## Python Engines

### `demand_harvester.py`
* **Origin:** [Gemini Chat - Traffic Harvesting Loop (1) - Initial Setup](https://gemini.google.com/app/08d3d27b91c02dac)
* **First Upgrade:** [Gemini Chat - Strategic Upgrades of Automation Engine](https://gemini.google.com/app/8e64b06e15613a2c)
* **Latest Upgrades:** [AI Studio — Upgrades for demand_harvester.py](https://aistudio.google.com/prompts/10lMQ2HqYX3EujAAf11oZ8ZBHHA9BjlLn)

### `matrix_compiler.py`
* **Purpose:** Builds the hub page (`/tools/index.html`), compiles each interactive utility (`/tools/<slug>/index.html`) in a dark charcoal and vibrant blue aesthetic with JSON-LD schema and internal cross-links, and regenerates `sitemap.xml` and `robots.txt`.
* **Origin:** [Gemini Chat - Distribution Monopolisation](https://gemini.google.com/app/39dfa3bbb41e8786)
* **First Upgrade:** [Gemini Chat - Traffic Harvesting Loop (1) - Initial Setup](https://gemini.google.com/app/08d3d27b91c02dac)
* **Second Upgrade:** [AI Studio — Demand Harvestor and Matrix Compiler Work](https://aistudio.google.com/prompts/1acUOwJVY4aF245sKmerA4pmrQDd_Xg8U)
* **Latest Upgrades:** [AI Studio — Latest Matrix Compiler update and New guardrails](https://aistudio.google.com/prompts/1l0Wi4OKx-v1O5zEYH-c75-0-51VHAYyE)


### `wiki_compiler.py`
* **Purpose:** Canonical /wiki/<slug>/index.html pages: Crisp dark-mode specification entries (#121212 / #111114 surfaces with #38bdf8 / #00E5FF accents), structured with a Formal Definition, Core Formula / Operating Rule, Benchmark Table, FAQ section, cross-links to related /tools/ calculators, and your /go/compression/ CTA.
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)

### `syndicator.py`
* **Purpose:** How it works: Reads llms.txt, prioritizes un-syndicated /wiki/ specifications (then /tools/ utilities), publishes 1 article per run to Dev.to with canonical_url pointing back to your GitHub Pages URL (preventing duplicate-content penalties while passing high-authority external link signals), and records syndicated URLs in syndication_log.json so nothing is ever reposted.
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)


### `stage_and_transform.py`
* **Purpose:** Need to get Purpose.
* **Origin:** [Gemini Chat - Blogger Infrastructure Pipeline Project](https://gemini.google.com/app/b65c5780dad636ee)
* **Mark 1 Code Base:** [Gemini Chat - Blogger Pipeline Upgrade](https://gemini.google.com/app/a67e705a5752e3ff)


### `publish_to_blogger.py`
* **Purpose:** Uses python code create pSEO content to push content out to the Google Blogger platform programmatically.
* **Origin:** [Gemini Chat - Blogger Infrastructure Pipeline Project](https://gemini.google.com/app/b65c5780dad636ee)
* **Mark 1 Code Base:** [Gemini Chat - Blogger Pipeline Upgrade](https://gemini.google.com/app/a67e705a5752e3ff)
* **Latest Upgrades:** [AI Studio — publish to blogger py codebase upgrade](https://aistudio.google.com/prompts/18n4Lnm2e6B-MLj0T_GRHvVrZRdpwLVNu)



### `guardrails.py`
* **Purpose:** Minimum floor check (defaults to 15 so your current baseline can't be wiped out). Anti-shrinkage check (refuses to overwrite if the new count is smaller than the existing count). Slug & URL preservation check (refuses to overwrite if any existing tool slug or sitemap <loc> URL would disappear). Additive merge helper (merges new entries by slug without silently dropping older ones).
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)
* **Latest Upgrades:** [AI Studio — Upgrading Reel Generation Engine](https://aistudio.google.com/prompts/1IxAeeoBRJglt1Ru3o24199KrOycRKgNa)

### `ContentFactory/reels/generate_reel.py`
* **Purpose:** Upgraded ContentFactory/reels/generate_reel.py: Preserves all existing contracts (config imports, generate_modular_reel_content(), render_modular_reel(content), template.html, and ContentFactory/reels/output/output-reel.mp4), upgrades audio to neural edge-tts narration with ffprobe-measured segment timings and FFmpeg anullsrc fallback, and renders a deterministic 1080x1920 @ 30 fps dark-mode motion-graphics canvas via window.seekToTime(t).
* **Latest Upgrades:** [AI Studio — Upgrading Reel Generation Engine](https://aistudio.google.com/prompts/1IxAeeoBRJglt1Ru3o24199KrOycRKgNa)

### `ContentFactory/reels/publish_reel.py`
* **Latest Upgrades:** [AI Studio — Upgrading Reel Generation Engine](https://aistudio.google.com/prompts/1IxAeeoBRJglt1Ru3o24199KrOycRKgNa)

---
## General Files

### `index.html` (this sits at base of the repo)
* **Origin:** [Gemini Chat - Digital Assets, SEO, GH Funnel, Google Search Console](https://gemini.google.com/app/a5c0bd228d029ede)
* **Latest Upgrades:** [AI Studio — index.html and relevant files upgrade](https://aistudio.google.com/prompts/1w87qAvmLzRO2P10sjhGBBbt-heHgRL6G)

### `robots.txt` (this sits at base of the repo)
* **Origin:** [Gemini Chat - Digital Assets, SEO, GH Funnel, Google Search Console](https://gemini.google.com/app/a5c0bd228d029ede)

### `sitemap.xml` (this sits at base of the repo)
* **Origin:** [Gemini Chat - Digital Assets, SEO, GH Funnel, Google Search Console](https://gemini.google.com/app/a5c0bd228d029ede)


### `assets/js/trojan-embed.js`
* **Origin:** [Gemini Chat - Digital Assets, SEO, GH Funnel, Google Search Console](https://gemini.google.com/app/a5c0bd228d029ede)

### `partners/index.html`
* **Origin:** [Gemini Chat - Digital Assets, SEO, GH Funnel, Google Search Console](https://gemini.google.com/app/a5c0bd228d029ede)

---

## Workflow & Base Repository UI

### `traffic_harvester.yml`
* **Origin:** [Gemini Chat - Traffic Harvesting Loop (1) - Initial Setup](https://gemini.google.com/app/08d3d27b91c02dac)
* **Origin:** [AI Studio — Demand Harvestor and Matrix Compiler Work](https://aistudio.google.com/prompts/1acUOwJVY4aF245sKmerA4pmrQDd_Xg8U)
* **Latest Codebase:** [Gemini Chat - Growth Strategy for FMMediaEnterprises](https://gemini.google.com/app/59da50cd0d185859)

### `content_hub.html` (Repo Root)
* **Earlier Upgrades:** [Gemini Chat — Strategic Upgrades of Automation Engine](https://gemini.google.com/app/8e64b06e15613a2c)
* **Latest Codebase:** [AI Studio — Further Upgrades for content_hub.html](https://aistudio.google.com/prompts/1G0OUZpshif4U-8qysYrlEn7t845uZADy)

### `publishreelengine.yml`
* **Latest Update:** [Gemini Chat](https://gemini.google.com/app/d4da606a0e1e9f3c)

### `.github/workflows/blogger_pipeline.yml`
* **Origin:** [Gemini Chat - Blogger Infrastructure Pipeline Project](https://gemini.google.com/app/b65c5780dad636ee)

---

## GitHub Actions Secrets

| Secret Name | Value / Source |
| :--- | :--- |
| `GSC_SITE_URL` | `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/` |
| `GSC_CREDENTIALS_JSON` | Full contents of `blogger-pipeline-509101-048f2d8c738a.json` (copy and paste the entire JSON file) |
|DEVTO_API_KEY| Dev.to API Key `https://dev.to/settings/extensions` (sign in using GitHub Account) | 
| INDEXNOW_KEY | The Bing Webmaster Tools Key |  

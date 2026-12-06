matrix_compiler.py file created in Gemini chat: [https://gemini.google.com/app/08d3d27b91c02dac]
What it does for me: [It builds your hub page (/tools/index.html), compiles each interactive utility (/tools/<slug>/index.html) in your dark charcoal & vibrant blue aesthetic with JSON-LD schema and internal cross-links, and regenerates sitemap.xml and robots.txt:], the latest upgrades come from AI Studio chat name: [Demand Harvestor and Matrix Compiler Work], link: [https://aistudio.google.com/prompts/1acUOwJVY4aF245sKmerA4pmrQDd_Xg8U]

traffic_harvester.yml filed created in Gemini chat: [https://gemini.google.com/app/08d3d27b91c02dac]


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


## Python Engines

### `demand_harvester.py`
* **Origin:** [Gemini Chat - Traffic Harvesting Loop (1) - Initial Setup](https://gemini.google.com/app/08d3d27b91c02dac)
* **Latest Upgrades:** [AI Studio — Upgrades for demand_harvester.py](https://aistudio.google.com/prompts/10lMQ2HqYX3EujAAf11oZ8ZBHHA9BjlLn)

### `matrix_compiler.py`
* **Purpose:** Builds the hub page (`/tools/index.html`), compiles each interactive utility (`/tools/<slug>/index.html`) in a dark charcoal and vibrant blue aesthetic with JSON-LD schema and internal cross-links, and regenerates `sitemap.xml` and `robots.txt`.
* **Origin:** [Gemini Chat](https://gemini.google.com/app/08d3d27b91c02dac)
* **First Upgrade:** [AI Studio — Demand Harvestor and Matrix Compiler Work](https://aistudio.google.com/prompts/1acUOwJVY4aF245sKmerA4pmrQDd_Xg8U)
* **Latest Upgrades:** [AI Studio — Latest Matrix Compiler update and New guardrails](https://aistudio.google.com/prompts/1l0Wi4OKx-v1O5zEYH-c75-0-51VHAYyE)


### `wiki_compiler.py`
* **Purpose:** Canonical /wiki/<slug>/index.html pages: Crisp dark-mode specification entries (#121212 / #111114 surfaces with #38bdf8 / #00E5FF accents), structured with a Formal Definition, Core Formula / Operating Rule, Benchmark Table, FAQ section, cross-links to related /tools/ calculators, and your /go/compression/ CTA.
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)

### `syndicator.py`
* **Purpose:** How it works: Reads llms.txt, prioritizes un-syndicated /wiki/ specifications (then /tools/ utilities), publishes 1 article per run to Dev.to with canonical_url pointing back to your GitHub Pages URL (preventing duplicate-content penalties while passing high-authority external link signals), and records syndicated URLs in syndication_log.json so nothing is ever reposted.
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)


### `publish_to_blogger.py`
* **Purpose:** Uses python code create pSEO content to push content out to the Google Blogger platform programmatically.
* **Mark 1 Code Base:** [Gemini Chat](https://gemini.google.com/app/a67e705a5752e3ff)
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
* **Origin:** [Gemini Chat](https://gemini.google.com/app/a5c0bd228d029ede)

### `robots.txt` (this sits at base of the repo)
* **Origin:** [Gemini Chat](https://gemini.google.com/app/a5c0bd228d029ede)

### `sitemap.xml` (this sits at base of the repo)
* **Origin:** [Gemini Chat](https://gemini.google.com/app/a5c0bd228d029ede)


### `assets/js/trojan-embed.js`
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)

### `partners/index.html`
* **Origin:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)

---

## Workflow & Base Repository UI

### `traffic_harvester.yml`
* **Origin:** [Gemini Chat](https://gemini.google.com/app/08d3d27b91c02dac)
* **Origin:** [AI Studio — Demand Harvestor and Matrix Compiler Work] (https://aistudio.google.com/prompts/1acUOwJVY4aF245sKmerA4pmrQDd_Xg8U)
* **Latest Codebase:** [Gemini Chat](https://gemini.google.com/app/59da50cd0d185859)

### `content_hub.html` (Repo Root)
* **Earlier Upgrades:** [Gemini Chat — Strategic Upgrades of Automation Engine](https://gemini.google.com/app/8e64b06e15613a2c)
* **Latest Codebase:** [AI Studio — Further Upgrades for content_hub.html](https://aistudio.google.com/prompts/1G0OUZpshif4U-8qysYrlEn7t845uZADy)

### `publishreelengine.yml`
* **Latest Update:** [Gemini Chat](https://gemini.google.com/app/d4da606a0e1e9f3c)

---

## GitHub Actions Secrets

| Secret Name | Value / Source |
| :--- | :--- |
| `GSC_SITE_URL` | `https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/` |
| `GSC_CREDENTIALS_JSON` | Full contents of `blogger-pipeline-509101-048f2d8c738a.json` (copy and paste the entire JSON file) |
|DEVTO_API_KEY| Dev.to API Key `https://dev.to/settings/extensions` (sign in using GitHub Account) | 
| INDEXNOW_KEY | The Bing Webmaster Tools Key |  

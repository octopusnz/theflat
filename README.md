# theflat.gen.nz

Static site content for **theflat.gen.nz**, hosted on GitHub Pages.

## Credits

Octopus favicons based on icons created by [Freepik - Flaticon](https://www.flaticon.com/free-icons/octopus)

**Dungeons & Dragons** was created by Gary Gygax and Dave Arneson and is published by [Wizards of the Coast](https://wizards.com)

D&D 5e data provided by the [D&D 5e API](https://www.dnd5eapi.co/) ([5e-bits/5e-srd-api](https://github.com/5e-bits/5e-srd-api)), licensed under the [MIT License](https://github.com/5e-bits/5e-srd-api/blob/main/LICENSE.md).

This work includes material from the System Reference Document 5.2 ("SRD 5.2") by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode. (`rpg.html` uses the API's 2024 rules, which are SRD 5.2. Inventory items saved before that switch may include material from SRD 5.1, also CC BY 4.0.)

**Stars Without Number** was created by Kevin Crawford and published by [Sine Nomine Publishing](https://sine-nomine-publishing.myshopify.com/collections/stars-without-number). The `swn/` compendium's markdown is based on files from [Dark Star Adventures](https://dark-star-adventures.itch.io/stars-without-number-markdown-files), modified for this campaign; campaign source notes live at [github.com/octopusnz/swn](https://github.com/octopusnz/swn).

## Pages

- `index.html`: site homepage
- `rpg.html`: D&D 5e RPG Campaign Tracker
- `swn/index.html`: Stars Without Number campaign compendium — dashboard plus rendered campaign/rules notes
- `404.html`: not-found page

## Data

- `github-stats.json`: auto-generated GitHub statistics (updated by GitHub Actions)
- `rpg-data.json`: RPG campaign tracker state
- `darkstone.json`: the character shown on the Characters tab, slimmed from a D&D Beyond export by `scripts/slim-character.py` (~85 KB; `rpg.html` fetches it on first visit to the tab). Never commit a raw export: it contains D&D Beyond usernames and user IDs for you, the DM and the other players
- `inventory.json`: campaign inventory data
- `urls.json`: IndexNow submission payload (key, sitemap and key URLs) — not read by the site. Deploys now notify IndexNow automatically (`scripts/indexnow.py`); this is only for a manual submit
- `0fbac93a9f7f4fe2a6c52e56f75d29c3.txt`: IndexNow key file; IndexNow checks that it's live and holds the key in `scripts/indexnow.py`
- `data/`: cached D&D 5e API data from the API's 2024 rules (SRD 5.2): ability scores, backgrounds, classes, conditions, equipment, feats, magic items, monsters, poisons, species, spells, weapon mastery properties, etc. (24 endpoints). `data/meta.json` records the `api_version`
- `swn/content/`: campaign/compendium markdown synced from [octopusnz/swn](https://github.com/octopusnz/swn), plus `meta.json`. `pages.json` holds page metadata (frontmatter, folder, category, etc.) and a precomputed backlink index, but not body text — each page's body is a separate file under `bodies/` (mirroring the vault's own folder structure, one `.md` per page) fetched only when that page is opened, so the ~380 KB of combined markdown isn't part of the app's boot payload. `Images/` holds the synced images (each full-size image gets a `.webp` sibling that the page prefers via `<picture>`, narrower WebP copies at 560px and 1024px wide under `Images/w/<name>-<width>.webp` (only widths smaller than the original) that pages offer through `srcset`, and a square thumbnail under `Images/thumb/`). The widths are listed as `RESPONSIVE_WIDTHS` in `scripts/build_swn_manifest.py`, `scripts/build_swn_static_pages.py` and `swn/app.js`; keep all three in sync. GM-only "Hooks & Secrets" and "GM Notes" sections are stripped during sync since this page is public. This is a **manual** sync (not part of the automated deploy workflow) — re-run `scripts/fetch-swn-data.sh` and commit the result to publish vault updates.

## Analytics

Every page loads Google Tag Manager (`GTM-W8RGXCTR`), which fires the GA4 Google tag. Two things to keep in step when editing pages:

- **CSP.** Each page's `Content-Security-Policy` meta tag (and `CSP` in `scripts/build_swn_static_pages.py`) must allow GA4's collection hosts in `connect-src`: `*.google-analytics.com`, `analytics.google.com`, `*.analytics.google.com`, `*.g.doubleclick.net`, `www.google.com`. Allowing only `www.google-analytics.com` silently blocks every hit, and `*.analytics.google.com` does not cover the bare `analytics.google.com` host that GA4 also posts to.
- **Rocket Loader.** Every executable `<script>` (GTM snippet, inline scripts and `src` scripts) carries `data-cfasync="false"` so Cloudflare Rocket Loader leaves it alone if it's ever switched on: it otherwise defers the scripts and rewrites their `type`, which makes the served HTML invalid.

The SWN compendium (`swn/app.js`) routes with `#/…` fragments, so after each in-app view renders it pushes a `virtual_page_view` event to `dataLayer` with a path-style `page_location` (`#/page/X` → `/swn/page/X`), `page_referrer` and the rendered `page_title`. In GTM this needs a Custom Event trigger on `virtual_page_view` and a GA4 Event tag sending `page_view` with those three parameters; turn off GA4 enhanced measurement's "page changes based on browser history events" so views aren't double-counted.

## GitHub Actions Workflows

- `.github/workflows/static.yml`: fetches D&D 5e API data, refreshes `github-stats.json` (if either fetch fails, the copy currently live is deployed instead and the run shows a warning annotation, so an API outage or an expired `GH_STATS_TOKEN` never blocks a deploy), builds the static SWN pages, stages the site into `_site/` (leaving out `scripts/`, `.github/`, `README.md` and other non-site files so they aren't served), minifies the staged JavaScript with esbuild (pinned in the workflow; every `.js` except `*.min.js`, each with a source map; the repo keeps the readable source, and if esbuild fails the readable files deploy with a warning), deploys it to GitHub Pages (checking out full history so the sitemap's dates are right), then purges Cloudflare's cache (needs the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ZONE_ID` repo secrets; the step skips itself without them) and notifies IndexNow of changed pages (run it manually with "Submit every URL to IndexNow" ticked to resubmit everything) — triggers on pushes to `main`, daily at 01:00 UTC, and manually via `workflow_dispatch`

## Scripts

- `scripts/slim-character.py`: turn a D&D Beyond character export into `darkstone.json`, keeping only the fields the character sheet reads (an allowlist, so new export fields are dropped by default): `python3 scripts/slim-character.py ~/Downloads/export.json darkstone.json`
- `scripts/fetch-dnd-data.sh`: fetch and cache D&D 5e API data locally. All-or-nothing: data/ is only written once every endpoint has arrived and validated. In the deploy workflow, an API failure falls back to the set currently live on the site (`DND_FALLBACK_URL`), keeping its real sync date
- `scripts/check-structure.sh`: diagnostic script to validate `rpg.html` structure
- `scripts/fetch-swn-data.sh`: clone the `octopusnz/swn` vault and rebuild `swn/content/` (manual — see Data above). Runs with the project venv (`.venv/`) when it exists; first-time setup, or after a Homebrew Python upgrade removes the venv's interpreter: `python3 -m venv --clear .venv && .venv/bin/pip install -r requirements.txt`
- `scripts/indexnow.py`: tells IndexNow engines (Bing, and through it DuckDuckGo and Copilot; Yandex; Seznam; Naver) which pages a deploy changed, by comparing the live sitemap from before the deploy with the new one (a URL counts as changed when it's new or its `<lastmod>` moved). Run by the deploy; only warns on errors. `--all` submits every URL, `--dry-run` sends nothing: `python3 scripts/indexnow.py old-sitemap.xml sitemap.xml --dry-run`
- `scripts/build_swn_static_pages.py`: pre-renders each campaign entry (Sectors/Systems/Worlds/NPCs/Ships/Vehicles/Factions) to a crawlable `swn/<Folder>/<slug>/index.html` with JSON-LD, rewrites the SWN entries in `sitemap.xml` and dates the top-level entries (`/`, `/rpg.html`, `/swn/`) from their files' last commit (`TOP_LEVEL_SOURCES`), writes the crawlable link list between the `campaign-links` markers and the hub's JSON-LD between the `swn-jsonld` markers in `swn/index.html`, and lists every campaign page between the `swn-pages` markers in `llms.txt` — run on every deploy
- `scripts/build_swn_manifest.py`: parses the vault's markdown/frontmatter into `swn/content/pages.json` (metadata + backlink index) and `swn/content/bodies/` (one `.md` per page), called by `fetch-swn-data.sh`

Image generation tooling (drafting/requesting portrait images via the Grok Imagine API and landing them in the vault) lives in `octopusnz/swn` itself, not here — see that repo's `scripts/` and README. This repo only picks up the result on the next `fetch-swn-data.sh` run.

## Python dependencies

`requirements.txt` pins the packages the SWN scripts need (Markdown, Pillow, PyYAML). The deploy workflow installs it too, and Dependabot proposes updates weekly.

## Static Assets

- `site.webmanifest`: installable PWA metadata
- `android-chrome-192x192.png` / `android-chrome-512x512.png`: PWA icons
- `apple-touch-icon.png`: iOS home screen icon
- `favicon-16x16.png` / `favicon-32x32.png` / `favicon-96x96.png` / `favicon.ico` / `favicon.svg`: favicons
- `map.jpg` / `map.webp`: campaign map image. `rpg.html` loads the WebP and falls back to the JPEG if the browser can't decode it, so both must stay in sync. Regenerate the WebP after changing the JPEG:
  `python3 -c "from PIL import Image; Image.open('map.jpg').convert('RGB').save('map.webp', quality=75, method=6)"`
- `fonts/`: the character sheet's fonts, [EB Garamond](https://github.com/octaviopardo/EBGaramond12) and [Courier Prime](https://github.com/quoteunquoteapps/CourierPrime), both under the SIL Open Font License 1.1 (each folder keeps its `OFL.txt`, which the licence requires). They are Latin-only WOFF2 subsets cut from the TTFs in [google/fonts](https://github.com/google/fonts) with fontTools (`pip install fonttools brotli`); EB Garamond keeps its weight axis (400–700) and real small caps. To rebuild one:
  `pyftsubset Font.ttf --unicodes="U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD" --layout-features="kern,liga,clig,calt,smcp,c2sc,onum,lnum,pnum,tnum,case,frac,sups,ccmp,mark,mkmk" --flavor=woff2 --output-file=Font-latin.woff2` (for EB Garamond, first limit the axis with `fonttools varLib.instancer "EBGaramond[wght].ttf" wght=400:700`, or `wght=400` for the italic)
- `robots.txt`: crawler rules
- `sitemap.xml`: sitemap for search engines
- `humans.txt`: human-friendly site attribution/metadata
- `llms.txt`: guidance for LLM tooling
- `.well-known/security.txt`: security contact information
- `.nojekyll`: disables Jekyll processing on GitHub Pages
- `CNAME`: custom domain configuration

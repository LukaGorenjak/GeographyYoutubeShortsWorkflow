# `geo-shorts` — Conversation Handoff & Project Context

Use this file to resume in a fresh conversation with zero lost context.

---

## 1. Repository & Local Paths
- **GitHub Repository:** `https://github.com/LukaGorenjak/GeographyYoutubeShortsWorkflow` (public, branch `main`)
- **Latest Commit (prior to this handoff):** `b4f8821` (*Add whole USA/Canada country border KMLs, lengthen Fort Montgomery border lines to 250km, and color intended (green) vs blunder (red) borders*)
- **Windows PC #2 Workspace (current):** `C:\Users\lukag\OneDrive\Namizje\Ideje in projekti\Yt Shorts\x`
  - First-time setup inside that folder:
    ```powershell
    git clone https://github.com/LukaGorenjak/GeographyYoutubeShortsWorkflow.git .
    python -m pip install -e .
    ```
  - Future updates: `git pull`
- **Windows PC #1 Workspace (previous):** `C:\Users\luka.gorenjak.20621\Desktop\GeographyYoutubeShortsWorkflow`
- **Important Windows CLI Note:** If `geo-shorts` is not on `PATH`, run every command via:
  ```powershell
  python -m geo_shorts.cli <command>
  ```

---

## 2. What Has Been Built (`geo-shorts` v0.1.0)
A 100% deterministic, Windows-friendly Python 3.11+ CLI (zero hidden LLM APIs, zero paid APIs, pure-Python/wheel deps only) for producing **9:16 vertical (`1080x1920` @ `30fps`) geography YouTube Shorts** (*"Strange borders, hidden geography, and forgotten places"*).

### Key Modules
- `geo_shorts/schema.py` — Strict Pydantic v2 `EpisodeManifest` (`episode.json`) schema (including `country_border`, `as_outline`, `refine_bbox`/`refine_osm_id`, `fallback_lines`).
- `geo_shorts/esp/` — Modular Google Earth Studio `.esp` / `.esb` compiler (`camera_modules.py` with 8 modules: `globe_dive`, `fly_to`, `orbit_poi`, `border_trace`, `top_down_reveal`, `low_altitude_tilt`, `pullback_reveal`, `hold_drift`), `retime.py`, `calibrate.py`, `validator.py`.
- `geo_shorts/kml/` — Free GIS fetcher (`gis_fetch.py`: Nominatim, OSM v0.6, Overpass, Natural Earth 50m/10m + `.cache/gis/` + offline fallbacks), procedural geometry (`procedural.py`), dual-stroke geometry-only KML builder (`builder.py`), and self-contained Leaflet 2D map (`preview_map.html`).
- `geo_shorts/media/wikimedia.py` — Commercial-safe Wikimedia Commons downloader (PD/CC0/CC-BY/CC-BY-SA) + `ATTRIBUTION.md`.
- `geo_shorts/resolve/` — DaVinci Resolve Free `edit_sheet.md` generator + GES 3D Tracking JSON -> Fusion `.setting` / `.lua` / `.csv` converter (`fusion_tracker.py`).
- **Tests:** `pytest -v` (`33 passed`), `geo-shorts validate episodes/fort_montgomery/` (`25/25 PASS`).

### Key Docs & Prompts
- `prompts/story_director.md` — Schema-locked Story & Scene Director prompt (Mode A: `PITCH` 5 ideas; Mode B: full fact dossier + TTS script + `episode.json`).
- `docs/geo-shorts_quickstart_guide.pdf` — 4-page printable quickstart guide.
- `docs/GES_GUIDE.md` — Beginner click-by-click guide for Google Earth Studio & DaVinci Resolve Free.
- `docs/ESP_SCHEMA.md` — Verified `.esp` / `.esb` JSON schema & calibration notes.
- `docs/workflow_infographic.jpg` — 1-page visual pipeline overview (embedded in `README.md`).

---

## 3. Pilot Episode Status (`episodes/fort_montgomery/`)
**Title:** *Fort Blunder: The U.S. Fort Built Inside Canada* (`51.0s` default manifest; 6 scenes; 10 downloaded Wikimedia archival photos).

### Customizations Applied
1. **Scene 1 (`hook_dive`):** Converted from `globe_dive` to `fly_to` starting high over the continental USA (`39.8°N, -96.5°W`, `5,800 km`, `ease_in_out`) and sweeping northeast to Island Point (`2.8 km`, `32°` tilt).
2. **8 KML Layers (Updated at `b4f8821`):**
   - `usa_whole_border` (`#2979FF` **blue** line outline — all US states coastlines & borders, OSM-refined at `45°N`)
   - `canada_whole_border` (`#FF3B30` **red** line outline — Canada coastlines & borders, OSM-refined at `45°N`)
   - `us_canada_border_real` (`#FF3B30` **red** — extended ~250 km shifted blunder line)
   - `true_45th_parallel` (`#22C55E` **green** — extended ~250 km original intended `45.0000°N` border)
   - `blunder_gap_zone` (extended shaded strip between green & red lines)
   - `fort_montgomery_footprint`, `fort_focus_ring`, `offset_distance_callout`
   - Scene 3 (`border_trace_blunder`) uses explicit local Rouses Point `waypoints` so the camera stays at Island Point.

### Production State & Preferences
- **Voiceover (ElevenLabs):** User generated `.mp3` and `.srt` via ElevenLabs Speech-to-Text (`16` max chars/line, `1` max line/cue, `2` max sec/cue). On PC #1, retiming produced `60.56s` total (`hook_dive` `8.65s`, `parallel_mismatch` `11.26s`, `border_trace_blunder` `12.23s`, `fort_ruins_orbit` `8.04s`, `treaty_fix_tilt` `12.12s`, `modern_ruins_pullback` `8.26s`).
  - *If `voiceover.srt` is brought over to PC #2*, re-sync onto the updated KMLs with:
    ```powershell
    python -m geo_shorts.cli retime episodes\fort_montgomery\episode.json --srt episodes\fort_montgomery\voiceover.srt --in-place --rebuild
    ```
- **Google Earth Studio Export:** Export **Image Sequence (JPEG)** at `1080x1920`, `30fps`, with **Attribution** set to **Top Left** (keeps watermark legal and clear of YouTube Shorts bottom/right UI). Unzip the `.zip` -> import `footage\` into DaVinci Resolve Free (`Frame Display Mode -> Sequence`).
- **3D Tracking JSON:** Optional for first test Short (skip if not exported, or use `File -> Export -> 3D Tracking Data... -> JSON` in GES without re-rendering, then run `python -m geo_shorts.cli resolve-track <file>.json --out-dir episodes\fort_montgomery\06_resolve_handoff\`).
- **KML Visual Preference:** User prefers minimal/clean KMLs (can toggle noisy layers like rings/fills off in Earth Studio's Overlays panel or restyle in `episode.json`).

---

## 4. Essential CLI Cheat Sheet
```powershell
# Build an episode
python -m geo_shorts.cli build episodes\<slug>\episode.json

# Validate manifest, .esp, and .kml files
python -m geo_shorts.cli validate episodes\<slug>\

# Re-time cameras to ElevenLabs .srt and rebuild
python -m geo_shorts.cli retime episodes\<slug>\episode.json --srt voiceover.srt --in-place --rebuild

# Convert GES 3D Tracking JSON -> DaVinci Resolve Fusion .setting
python -m geo_shorts.cli resolve-track path\to\tracking.json --out-dir episodes\<slug>\06_resolve_handoff\

# Calibrate if GES schema ever changes
python -m geo_shorts.cli calibrate reference.esp
```

---

## 5. Suggested First Prompt in Your New Conversation
Paste this to pick up immediately:
> Read `docs/HANDOFF.md` and `prompts/story_director.md`. I'm continuing my `geo-shorts` YouTube Shorts workflow (repo: `https://github.com/LukaGorenjak/GeographyYoutubeShortsWorkflow`). Today I want to: **[finish editing Fort Montgomery in DaVinci Resolve / pitch 5 new geography Short ideas / tweak ...]**.

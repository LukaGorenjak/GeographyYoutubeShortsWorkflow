# `geo-shorts` — Modular Google Earth Studio + KML + DaVinci Resolve Builder

A lightweight, deterministic, Windows-friendly Python CLI for producing 9:16 vertical geography documentary YouTube Shorts (*"Strange borders, hidden geography, and forgotten places"*).

![How geo-shorts Works](docs/workflow_infographic.jpg)

- **Zero hidden LLM API calls or AI keys:** You author stories and `episode.json` directly with your top frontier model using [`prompts/story_director.md`](prompts/story_director.md); `geo-shorts` deterministically compiles the geospatial & motion-design production package.
- **Zero paid APIs & zero native GIS compilation:** Pure-Python + prebuilt wheels (`pydantic`, `requests`, `shapely`, `typer`, `rich`, `pyyaml`) querying only free OpenStreetMap, Natural Earth, and Wikimedia Commons endpoints with disk caching and offline fallbacks.
- **Built for DaVinci Resolve Free + Google Earth Studio beginners:** Outputs modular per-scene `.esp` + `.esb` bundles, clean-plate border reveal pairs, stitched `master.esp`, geometry-only dual-stroke glowing `.kml` layers, a self-contained Leaflet `preview_map.html`, commercial-safe Wikimedia Commons archival images (`ATTRIBUTION.md`), beat-by-beat `edit_sheet.md`, and a Fusion 3D Track Point converter (`resolve-track`).

---

## Quickstart (Windows / macOS / Linux)

Requires **Python 3.11+**.

```bash
pip install -e .
```

### 1. Build the Fort Montgomery ("Fort Blunder") Pilot Episode
```bash
geo-shorts build episodes/fort_montgomery/episode.json
```

### 2. Validate All Generated `.esp`, `.kml`, and `episode.json` Files
```bash
geo-shorts validate episodes/fort_montgomery/
```

### 3. Preview Before Opening Google Earth Studio
Double-click `episodes/fort_montgomery/04_preview/preview_map.html` in any browser to visually verify real border alignment, camera flight vectors, and 3D Track Points.

### 4. Re-Time After Recording Voiceover
```bash
geo-shorts retime episodes/fort_montgomery/episode.json --srt voiceover.srt --in-place --rebuild
# or with explicit per-scene seconds:
geo-shorts retime episodes/fort_montgomery/episode.json --timings timings.json --in-place --rebuild
```

### 5. Convert Google Earth Studio 3D Tracking Data -> DaVinci Resolve Free Fusion
```bash
geo-shorts resolve-track path/to/ges_tracking.json --out-dir episodes/fort_montgomery/06_resolve_handoff/
```
Copy-paste the resulting `*_fusion_tracks.setting` straight into DaVinci Resolve Free's Fusion node graph (`Ctrl+V`).

### 6. Autonomous Earth Studio Calibration (If GES Schema Ever Changes)
Export a blank 3-second reference `.esp` (with 1 camera move, 1 track point, 1 KML) from Google Earth Studio and run:
```bash
geo-shorts calibrate reference.esp
```

---

## Episode Output Folder Structure

```text
episodes/<slug>/
├── 01_script_and_manifest/   # episode.json, script.md (TTS-ready), fact_dossier.md
├── 02_earth_studio_esp/      # 01..NN per-scene .esp, *_clean_plate.esp, *.esb bundles, master.esp
├── 03_kml_layers/            # layers/<id>.kml + scenes/<nn>_<id>.kml (geometry-only dual-stroke glow)
├── 04_preview/               # preview_map.html (self-contained Leaflet.js verification map)
├── 05_archival_media/        # downloaded PD/CC Wikimedia Commons photos + ATTRIBUTION.md
└── 06_resolve_handoff/       # edit_sheet.md + Fusion .setting/.lua tracking files
```

---

## Documentation
- [`docs/workflow_infographic.jpg`](docs/workflow_infographic.jpg) — One-page visual overview of the 5-step `geo-shorts` workflow
- [`docs/geo-shorts_quickstart_guide.pdf`](docs/geo-shorts_quickstart_guide.pdf) — Printable 4-page visual quickstart guide & CLI cheat sheet
- [`docs/GES_GUIDE.md`](docs/GES_GUIDE.md) — Click-by-click beginner guide for Google Earth Studio & DaVinci Resolve Free
- [`docs/ESP_SCHEMA.md`](docs/ESP_SCHEMA.md) — Verified `.esp` / `.esb` JSON schema, coordinate math, and calibration details
- [`prompts/story_director.md`](prompts/story_director.md) — Schema-locked reusable Story & Scene Director prompt for every future episode

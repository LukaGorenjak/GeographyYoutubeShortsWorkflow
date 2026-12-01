# Beginner's Guide: Google Earth Studio + DaVinci Resolve Free (`geo-shorts`)

This click-by-click guide assumes **zero prior experience** with Google Earth Studio (GES) or Fusion tracking. Follow these steps from start to finish to turn a compiled `geo-shorts` episode folder into a finished 9:16 YouTube Short.

---

## Step 1: Verify Your Geography in 10 Seconds (Before Opening Earth Studio)

1. Open your compiled episode folder (for example, `episodes/fort_montgomery/`).
2. Double-click **`04_preview/preview_map.html`** — it opens straight in Chrome/Edge with no web server required.
3. Check three things:
   - Toggle the **KML Overlays** checkboxes on the left to confirm borders, parallels, and fort footprints line up cleanly over satellite imagery.
   - Click each numbered **Scene** button on the left to preview its start-to-end camera vector.
   - Click the blue **3D Track Point** crosshairs (`⌖`) to confirm labels sit on the exact landmarks.

---

## Step 2: Open a Scene in Google Earth Studio

1. Open **Google Chrome** and sign in at **https://earth.google.com/studio**.
2. Choose **one** of two import methods:
   - **Fastest (Recommended — `.esb` Bundle):** Click **File -> Import...** (or drag and drop directly onto the browser window) and pick **`02_earth_studio_esp/01_<scene>.esb`**. This loads the camera animation **and** all active `.kml` overlays together automatically!
   - **Manual (Standalone `.esp` + `.kml`):** Drag **`02_earth_studio_esp/01_<scene>.esp`** into Earth Studio. Then open the top menu **Overlays -> Import KML -> From Local File** and select either the combined scene file **`03_kml_layers/scenes/01_<scene>.kml`** or individual layer files from **`03_kml_layers/layers/`**.
3. Press **Spacebar** to preview the motion. *(Preview playback in Chrome can stutter slightly while 3D tiles stream — the final render will be completely smooth.)*

> **Tip for Clean-Plate Border Reveals (`clean_plate_reveal: true`):**
> Scenes marked `clean_plate_reveal: true` in `06_resolve_handoff/edit_sheet.md` have TWO files:
> - `02_<scene>.esb` (or `.esp` + `.kml`) — **with** glowing border lines
> - `02_<scene>_clean_plate.esp` — identical camera move, **zero** overlays
> Render both with the exact same resolution and frame range so you can smoothly fade the glowing border in inside DaVinci Resolve!

---

## Step 3: Check Track Points & Render Settings (`1080x1920 @ 30fps`)

1. Look in the top-left viewport or Timeline for your **Track Points** (small crosshair pins such as `Fort Montgomery`, `US–Canada Border`, `True 45th Parallel`).
   - *Note:* If a Track Point doesn't appear automatically due to a Google Earth Studio version quirk, see **Step 6 (Calibration)** below — or right-click directly on the landmark in the viewport and choose **Set Track Point**.
2. Click the red **Render** button (top right of Google Earth Studio):
   - **Destination:** Local (Image Sequence) or Cloud Render (MP4 — faster if enabled on your account).
   - **Dimensions:** Confirm **`1080 x 1920`** (9:16 Vertical).
   - **Frame Range:** Full range (`0` to end frame — includes the 15-frame head & tail handles!).
   - **Attribution:** Leave Google's attribution **visible** (required by Google Geo Guidelines for monetized YouTube videos). Choose bottom-left or bottom-center; in DaVinci Resolve we place the map clip inside an upper-middle viewport or keep the watermark cleanly above YouTube's bottom UI bar.
   - **Advanced -> 3D Tracking Data:** Check **Include 3D Tracking Data** and set **Coordinate Space** to **Local** and format to **JSON** (`.json`).
3. Click **Start** and unzip the downloaded render folder (it contains `footage/*.jpeg` + `<project>.json`).

---

## Step 4: Convert Earth Studio Tracking Data for DaVinci Resolve Free

For any scene where you want crisp labels, country flags, or archival cards pinned onto the moving 3D Earth:

1. Run one command on the `.json` file Earth Studio exported alongside your rendered frames:
   ```bash
   geo-shorts resolve-track path/to/02_parallel_error_render/fort_montgomery_02_parallel_error.json --out-dir episodes/fort_montgomery/06_resolve_handoff/
   ```
2. This creates three files in `06_resolve_handoff/`:
   - **`*_fusion_tracks.setting`** — Ready to copy-paste straight into DaVinci Resolve Free's Fusion page!
   - **`*_import_tracks.lua`** — Alternative Lua script runnable from Fusion's Console.
   - **`*_tracks_2d.csv`** — Per-frame normalized coordinates for quick verification.

---

## Step 5: Assemble in DaVinci Resolve (Free)

1. Create or open your **9:16 Vertical Project** (`File -> Project Settings -> Timeline Resolution: 1080 x 1920`, `Timeline Frame Rate: 30 fps`).
2. Follow **`06_resolve_handoff/edit_sheet.md`** beat by beat:
   - **Import Earth Studio renders:** In the Media Pool, drag each rendered image sequence folder (Resolve automatically groups `frame_0000.jpeg..` into a single 30fps video clip!) or cloud-rendered `.mp4`.
   - **Import Voiceover (`A1`) & Archival Photos (`05_archival_media/`):** Drop your voiceover onto Track `A1` and trim pauses. Use the 15-frame head/tail handles on each Earth Studio clip to land cuts right on voiceover beats.
   - **Clean-Plate Border Fade:** Stack `<scene>_clean_plate` on `V2` and `<scene>` (with KML) directly above it on `V3`, frame-aligned. Keyframe `V3` **Opacity** from `0% -> 100%` over `12–15` frames when narration introduces the border!
   - **Pin Labels / Flags in Fusion (Free):**
     1. Right-click a map clip on `V2` -> **Open in Fusion Page**.
     2. Open `*_fusion_tracks.setting` in Notepad/VS Code, press `Ctrl+A`, `Ctrl+C`.
     3. Click empty space in the Fusion Node Grid and press `Ctrl+V`. All your `Track_<Name>` Transform nodes appear instantly, pre-animated frame-by-frame!
     4. Create a `Text+` node (or drag in a country flag PNG / archival cutout), connect its output to `Track_<Name>`'s yellow input, and Merge `Track_<Name>` over `MediaIn1` (into `MediaOut1`).
   - **Archival Credits:** Check `05_archival_media/ATTRIBUTION.md` — add a tiny corner credit only for images marked `CC-BY` / `CC-BY-SA` (Public Domain / CC0 need no on-screen credit).
   - **Captions (`ST1`):** Run **AutoSubs (Whisper)** locally in 2–4 word chunks positioned above the bottom 25% Shorts UI bar.
   - **Audio (`A2`–`A4`):** Use only YouTube Audio Library + CC0 SFX (zero commercial Shorts Audio Picker music -> keeps 100% of Shorts Creator Pool share!).

---

## Step 6: Re-Timing After Voiceover Recording

If your recorded voiceover runs slightly shorter or longer than estimated (for example, Scene 2 is `9.4s` instead of `8.0s`):

1. Export a `.srt` from AutoSubs/Whisper **or** create a quick `timings.json`:
   ```json
   {
     "hook_dive": 4.2,
     "parallel_mismatch": 9.4,
     "border_trace_blunder": 8.0,
     "fort_ruins_orbit": 10.5,
     "treaty_fix_tilt": 11.2,
     "modern_ruins_pullback": 8.7
   }
   ```
2. Run:
   ```bash
   geo-shorts retime episodes/fort_montgomery/episode.json --timings timings.json --in-place --rebuild
   ```
   *(Or `--srt voiceover.srt` instead of `--timings`.)*
3. All `.esp` / `.esb` files and `edit_sheet.md` recompile cleanly with identical camera paths, smooth easing, and 15-frame handles!

---

## Step 7: Autonomous Troubleshooting (`geo-shorts calibrate`)

If Google Earth Studio ever updates its internal `.esp` format and gives an import error or misplaced altitude/rotation:

1. In Google Earth Studio, click **Blank Project** (`1080x1920`, `30fps`, `90` frames).
2. Add **2 camera keyframes** (a tiny zoom), right-click the globe to add **1 Track Point**, and import **1 KML file**.
3. Choose **File -> Export -> Project (.esp)** and save it as `reference.esp`.
4. Run:
   ```bash
   geo-shorts calibrate reference.esp
   ```
5. Re-run `geo-shorts build episodes/<slug>/episode.json`. Your calibrated `.geo_shorts_profile.json` automatically adapts every future build to your exact live Earth Studio version.

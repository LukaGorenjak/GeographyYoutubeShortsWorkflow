# DaVinci Resolve (Free) Edit Sheet — Fort Blunder: The U.S. Fort Built Inside Canada

## Project & Timeline Setup
- **Resolution / FPS:** `1080x1920` (9:16 Vertical) @ `30 fps`
- **Per-Scene Handle Frames:** `15` frames head & `15` frames tail (`0.50s` each side for smooth trimming & voiceover sync)
- **Audio Rule (Pure YPP Zero-Split):** Keep `0` commercial Shorts Audio Picker songs. Use YouTube Audio Library ambient bed on `A4` (`-26 dB`) + CC0 foley SFX on `A2`/`A3` (`-14 dB`) + VO on `A1` (`-14 LUFS`).
- **Google Attribution Safe-Zone Rule:** Never crop out Google Earth Studio's bottom attribution watermark. Frame GES footage inside a stylized upper-middle Dossier Viewport (above YouTube's bottom 22% UI bar) or keep the watermark clearly visible.
- **Re-timing After Voiceover:** If final voiceover durations differ from estimates, run `geo-shorts retime 01_script_and_manifest/episode.json --srt voiceover.srt --rebuild` to recompile `.esp` scenes cleanly.

## Recommended Track Stack (`1080x1920` @ `30fps`)
- `ST1`: AutoSubs Whisper captions (2–4 word chunks, safe lower-middle band)
- `V5`: Subtle film grain + vignette Adjustment Clip (`12–15%` opacity)
- `V4`: Fusion Track-Point Callouts (Text+, flags, pulsing pins driven by `geo-shorts resolve-track`)
- `V3`: Foreground Archival Cutouts (`05_archival_media/`, 2.5D DVE zoom + drop shadow) OR KML overlay plate for Clean-Plate fades
- `V2`: Primary Google Earth Studio Renders (`02_earth_studio_esp/`)
- `V1`: Subtle dark blueprint / parchment backdrop

---

## Beat-by-Beat Edit Plan

### Beat 1: USA Hover to Island Point Dive (`0:00.0 – 0:05.0` | `5.0s`)

- **Voiceover (`A1`):** In 1816, America built a massive stone fortress to guard against Canada—accidentally on the Canadian side of the border.
- **Camera Module & Mood:** `fly_to` · `crisp_documentary` (Total `.esp` frames: `180` incl. `15f` head/tail handles; active beat frames `15–165`)
- **Earth Studio Project:** `02_earth_studio_esp/01_hook_dive.esp` *(or drag-and-drop `02_earth_studio_esp/01_hook_dive.esb`)*
- **Active KML Layers:** `canada_whole_border`, `usa_whole_border`, `us_canada_border_real`, `fort_focus_ring` (combined: `03_kml_layers/scenes/01_hook_dive.kml`)
- **3D Track Points (`V4` Fusion):** `Fort Montgomery` (45.00606, -73.34880) -> *FORT BLUNDER (1816)*; `Canada Label` (45.01750, -73.34880) -> *CANADA (QUEBEC) + Flag*; `USA Label` (44.99200, -73.34880) -> *UNITED STATES (NEW YORK) + Flag*
- **Matched Archival Media (`V3`):** `05_archival_media/Fort_Montgomery_Rouses_Point_NY.jpg` (CC BY-SA 3.0)
- **On-Screen Callouts:** `BUILT IN THE WRONG COUNTRY`, `ROUSES POINT, NY`
- **Country Flags / Icons:** US, CA
- **Fusion / Resolve Effects:** Pulsing cyan target ring on Fort Montgomery Track Point, Bold hook card on frame 1
- **Archival Framing:** Keep full map unobstructed during hook plunge
- **Transition:** Direct frame-1 cold open
- **SFX Cues (`A2`/`A3`):** Deep satellite plunge whoosh (-12 dB), Crisp impact hit on 'Canadian side' (-14 dB)

### Beat 2: True 45th Parallel vs. Real Border Reveal (`0:05.0 – 0:14.0` | `9.0s`)

- **Voiceover (`A1`):** Here at the northern tip of Lake Champlain, the border was supposed to run straight along the 45th parallel—until 1770s surveyors drifted three-quarters of a mile north.
- **Camera Module & Mood:** `top_down_reveal` · `clean_cartographic` (Total `.esp` frames: `300` incl. `15f` head/tail handles; active beat frames `15–285`)
- **Earth Studio Project:** `02_earth_studio_esp/02_parallel_mismatch.esp` *(or drag-and-drop `02_earth_studio_esp/02_parallel_mismatch.esb`)*
- **Active KML Layers:** `true_45th_parallel`, `us_canada_border_real`, `blunder_gap_zone`, `offset_distance_callout`, `fort_montgomery_footprint` (combined: `03_kml_layers/scenes/02_parallel_mismatch.kml`)
- **Clean-Plate Border Reveal:** Render BOTH `02_parallel_mismatch_clean_plate.esp` (`V2`) and `02_parallel_mismatch.esp` (`V3`, with KML). Align frame 0 on both tracks, then keyframe `V3` Opacity `0% -> 100%` over `12–15` frames right on the border reveal word!
- **3D Track Points (`V4` Fusion):** `True 45th Parallel` (45.00000, -73.34500) -> *TRUE 45.0000° N (INTENDED BORDER)*; `Offset Distance` (45.00530, -73.35600) -> *~0.75 MILES OFF (1.2 KM)*; `Fort Montgomery` (45.00606, -73.34880) -> *ISLAND POINT FORT SITE*
- **Matched Archival Media (`V3`):** `05_archival_media/MacDonough_s_victory_on_Lake_Champlain_and_defeat_of_the_British_Army.jpg` (No restrictions), `05_archival_media/Webster_Ashburton_Treaty_--_Monument_in_Ottawa_ON.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `TRUE 45° N PARALLEL`, `1771–1773 COLLINS–VALENTINE ERROR`, `+0.75 MILES NORTH`
- **Country Flags / Icons:** US, CA
- **Fusion / Resolve Effects:** Clean-plate fade: V2 clean_plate -> V3 KML overlay 0% to 100% over 14 frames on '45th parallel'
- **Archival Framing:** Brief translucent historical map corner card at 0:09-0:12
- **Transition:** Clean hard cut from orbital plunge
- **SFX Cues (`A2`/`A3`):** Chalk/pen line-draw SFX on parallel reveal (-14 dB), Soft ruler tick on 'three-quarters of a mile'

### Beat 3: Oblique Glide Along the Shifted Border (`0:14.0 – 0:22.5` | `8.5s`)

- **Voiceover (`A1`):** Trusting those crooked stone markers, U.S. engineers raised thirty-foot walls right on the water—until an 1818 resurvey proved their fort stood on British soil.
- **Camera Module & Mood:** `border_trace` · `dramatic_overcast` (Total `.esp` frames: `285` incl. `15f` head/tail handles; active beat frames `15–270`)
- **Earth Studio Project:** `02_earth_studio_esp/03_border_trace_blunder.esp` *(or drag-and-drop `02_earth_studio_esp/03_border_trace_blunder.esb`)*
- **Active KML Layers:** `us_canada_border_real`, `true_45th_parallel`, `fort_montgomery_footprint` (combined: `03_kml_layers/scenes/03_border_trace_blunder.kml`)
- **3D Track Points (`V4` Fusion):** `Fort Montgomery` (45.00606, -73.34880) -> *30-FT WALLS — NORTH OF 45° N!*; `Border Crossing Point` (45.01062, -73.34880) -> *1773 COLLINS-VALENTINE MARKERS*
- **Matched Archival Media (`V3`):** `05_archival_media/Fort_Montgomery_Rouses_Point_NY.jpg` (CC BY-SA 3.0), `05_archival_media/James_Monroe_-_by_Gilbert_Stuart_-_c_1817_-_Natl_Portrait_Gallery_Washington_DC.jpg` (Public domain), `05_archival_media/Gilbert_Stuart_James_Monroe_c._1817_NGA_56915.jpg` (CC0)
- **On-Screen Callouts:** `1818 RESURVEY`, `BRITISH TERRITORY`
- **Country Flags / Icons:** UK/British Canada historical ensign, US
- **Fusion / Resolve Effects:** Yellow Fusion highlighter bar over '1818 RESURVEY' archival clipping
- **Archival Framing:** 2.5D floating vintage engraving / Monroe card on upper-left quadrant (V3) for 2.5s
- **Transition:** Hard cut on 'Trusting'
- **SFX Cues (`A2`/`A3`):** Low documentary tension boom on 'British soil' (-13 dB), Paper slide SFX on archival cutout

### Beat 4: Golden-Hour Orbit Around Fort Montgomery Ruins (`0:22.5 – 0:31.0` | `8.5s`)

- **Voiceover (`A1`):** Embarrassed, the Army walked away from 'Fort Blunder,' leaving locals to scavenge its stones for homes while Britain technically owned it.
- **Camera Module & Mood:** `orbit_poi` · `golden_hour` (Total `.esp` frames: `285` incl. `15f` head/tail handles; active beat frames `15–270`)
- **Earth Studio Project:** `02_earth_studio_esp/04_fort_ruins_orbit.esp` *(or drag-and-drop `02_earth_studio_esp/04_fort_ruins_orbit.esb`)*
- **Active KML Layers:** `fort_montgomery_footprint`, `fort_focus_ring` (combined: `03_kml_layers/scenes/04_fort_ruins_orbit.kml`)
- **3D Track Points (`V4` Fusion):** `Fort Montgomery` (45.00606, -73.34880) -> *NICKNAMED 'FORT BLUNDER' (1818–1842)*
- **Matched Archival Media (`V3`):** `05_archival_media/Fort_Montgomery_Rouses_Point_NY.jpg` (CC BY-SA 3.0), `05_archival_media/Fort_Montgomery_July_9_2002.jpg` (Public domain)
- **On-Screen Callouts:** `'FORT BLUNDER'`, `ABANDONED FOR 24 YEARS`
- **Fusion / Resolve Effects:** Subtle film grain + archival Polaroid cutout sliding in from left with 2.5D DVE zoom
- **Archival Framing:** Show Wikimedia Fort Montgomery masonry ruins photo as framed 2.5D card for 3s
- **Transition:** Hard cut on 'Embarrassed'
- **SFX Cues (`A2`/`A3`):** Stone/shutter click (-15 dB), Subtle ambient swell

### Beat 5: Low-Altitude Tilt Up Across the 1842 Border Fix (`0:31.0 – 0:41.5` | `10.5s`)

- **Voiceover (`A1`):** Then in 1842, the Webster–Ashburton Treaty permanently bent the border north along the flawed line—letting America keep the point and build a second giant fortress: Fort Montgomery.
- **Camera Module & Mood:** `low_altitude_tilt` · `golden_hour` (Total `.esp` frames: `345` incl. `15f` head/tail handles; active beat frames `15–330`)
- **Earth Studio Project:** `02_earth_studio_esp/05_treaty_fix_tilt.esp` *(or drag-and-drop `02_earth_studio_esp/05_treaty_fix_tilt.esb`)*
- **Active KML Layers:** `us_canada_border_real`, `true_45th_parallel`, `blunder_gap_zone`, `fort_montgomery_footprint` (combined: `03_kml_layers/scenes/05_treaty_fix_tilt.kml`)
- **Clean-Plate Border Reveal:** Render BOTH `05_treaty_fix_tilt_clean_plate.esp` (`V2`) and `05_treaty_fix_tilt.esp` (`V3`, with KML). Align frame 0 on both tracks, then keyframe `V3` Opacity `0% -> 100%` over `12–15` frames right on the border reveal word!
- **3D Track Points (`V4` Fusion):** `Fort Montgomery` (45.00606, -73.34880) -> *FORT MONTGOMERY (BUILT 1844–1871 · 125 CANNON)*; `Webster-Ashburton Line` (45.01062, -73.34880) -> *1842 WEBSTER–ASHBURTON TREATY LINE*
- **Matched Archival Media (`V3`):** `05_archival_media/Webster-Ashburton_Treaty_ratification.jpg` (Public domain), `05_archival_media/Webster-Ashburton_Treaty.jpg` (CC BY 2.0), `05_archival_media/Chester_Harding_-_Portrait_of_Daniel_Webster_-_06.010_-_Rhode_Island_School_of_Design_Museum.jpg` (Public domain), `05_archival_media/Portrait_of_Hon._Daniel_Webster_1851_.jpg` (Public domain)
- **On-Screen Callouts:** `1842 WEBSTER–ASHBURTON TREATY`, `125-CANNON FORTRESS (1844)`
- **Country Flags / Icons:** US, UK
- **Fusion / Resolve Effects:** Clean-plate fade revealing glowing red 1842 treaty line right above the fort, Yellow highlighter swipe over Webster-Ashburton treaty scan
- **Archival Framing:** Brief treaty document card top-center with yellow Multiply highlighter bar
- **Transition:** Smooth glide from Scene 4 orbit
- **SFX Cues (`A2`/`A3`):** Quill/wax-stamp thump on '1842' (-14 dB), Rising tension chord on 'Fort Montgomery'

### Beat 6: Twilight Pullback Over Rouses Point Bridge & Bent Border (`0:41.5 – 0:51.0` | `9.5s`)

- **Voiceover (`A1`):** Half-demolished to build the bridge beside it in 1937, its ruins still guard that crooked bend in Lake Champlain today—all because...
- **Camera Module & Mood:** `pullback_reveal` · `twilight_mystery` (Total `.esp` frames: `315` incl. `15f` head/tail handles; active beat frames `15–300`)
- **Earth Studio Project:** `02_earth_studio_esp/06_modern_ruins_pullback.esp` *(or drag-and-drop `02_earth_studio_esp/06_modern_ruins_pullback.esb`)*
- **Active KML Layers:** `us_canada_border_real`, `true_45th_parallel`, `fort_montgomery_footprint` (combined: `03_kml_layers/scenes/06_modern_ruins_pullback.kml`)
- **3D Track Points (`V4` Fusion):** `Rouses Point Bridge` (44.99680, -73.34550) -> *ROUSES POINT BRIDGE (1937 STONE FILL)*; `Fort Montgomery` (45.00606, -73.34880) -> *RUINS STILL STANDING TODAY*
- **Archival Search Queries:** 'Rouses Point Bridge Lake Champlain'
- **On-Screen Callouts:** `1937: CRUSHED FOR BRIDGE FILL`, `STILL BENT TODAY`
- **Fusion / Resolve Effects:** Maintain full vocal energy into final word 'because...' with 0.1s micro-cut directly back to Scene 1 frame 0 for >100% loop APV
- **Archival Framing:** Keep wide map clean so viewer absorbs the bent border + bridge + ruins together
- **Transition:** Seamless audio-visual loop back to Scene 1 ('In 1816, America built...')
- **SFX Cues (`A2`/`A3`):** Reverse riser whoosh bridging cleanly into Scene 1 dive whoosh (-14 dB)

---

## Importing 3D Track Points into DaVinci Resolve Free

1. When rendering a scene in Google Earth Studio, enable **3D Tracking Data -> JSON**.
2. Run:
   ```bash
   geo-shorts resolve-track path/to/scene_tracking.json --out-dir 06_resolve_handoff/
   ```
3. Open the generated `*_fusion_tracks.setting` file in any text editor, select all (`Ctrl+A`), copy (`Ctrl+C`), click inside Resolve Free's **Fusion** node graph, and paste (`Ctrl+V`).
4. Pipe any `Text+`, country flag PNG, or glowing circle into the matching `Track_<Name>` Transform node, then merge over `MediaIn1`.


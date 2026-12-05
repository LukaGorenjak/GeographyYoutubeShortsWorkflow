# DaVinci Resolve (Free) Edit Sheet — The Town Split by 30 Invisible Borders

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

### Beat 1: Benelux Hover to Baarle Plunge (`0:00.0 – 0:05.5` | `5.5s`)

- **Voiceover (`A1`):** In this European town, your living room can sit in Belgium while your kitchen sits in the Netherlands.
- **Camera Module & Mood:** `fly_to` · `crisp_documentary` (Total `.esp` frames: `195` incl. `15f` head/tail handles; active beat frames `15–180`)
- **Earth Studio Project:** `02_earth_studio_esp/01_hook_benelux_dive.esp` *(or drag-and-drop `02_earth_studio_esp/01_hook_benelux_dive.esb`)*
- **Active KML Layers:** `belgium_whole_border`, `netherlands_whole_border`, `baarle_macro_ring` (combined: `03_kml_layers/scenes/01_hook_benelux_dive.kml`)
- **3D Track Points (`V4` Fusion):** `Baarle Cluster` (51.44100, 4.93000) -> *BAARLE (BE + NL ENCLAVE MAZE)*; `Netherlands Label` (51.92000, 5.15000) -> *NETHERLANDS + Flag*; `Belgium Label` (50.85000, 4.65000) -> *BELGIUM + Flag*
- **Matched Archival Media (`V3`):** `05_archival_media/Flag_Map_of_Baarle-Hertog_Baarle-Nassau.png` (CC BY-SA 4.0), `05_archival_media/Baarle_flags_111732.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `LIVING ROOM: BELGIUM`, `KITCHEN: NETHERLANDS`
- **Country Flags / Icons:** BE, NL
- **Fusion / Resolve Effects:** Bold hook text card on frame 1, Pulse Belgium/NL country labels during dive, If rendering master.esb instead of modular 01..06.esb, uncheck or keyframe baarle_hertog_enclaves & baarle_nassau_counter_enclaves to 0% opacity in GES Overlays panel during Scene 1
- **Archival Framing:** Keep map 100% unobstructed during the Benelux plunge
- **Transition:** Direct frame-1 cold open
- **SFX Cues (`A2`/`A3`):** Sharp satellite dive whoosh (-12 dB), Crisp tick on 'Netherlands' (-14 dB)

### Beat 2: 30-Enclave Town Center Mosaic Reveal (`0:05.5 – 0:14.0` | `8.5s`)

- **Voiceover (`A1`):** Welcome to Baarle—where twenty-two Belgian enclaves sit inside the Netherlands, with seven Dutch counter-enclaves nested right back inside Belgium.
- **Camera Module & Mood:** `top_down_reveal` · `clean_cartographic` (Total `.esp` frames: `285` incl. `15f` head/tail handles; active beat frames `15–270`)
- **Earth Studio Project:** `02_earth_studio_esp/02_enclave_mosaic_reveal.esp` *(or drag-and-drop `02_earth_studio_esp/02_enclave_mosaic_reveal.esb`)*
- **Active KML Layers:** `baarle_hertog_enclaves`, `baarle_nassau_counter_enclaves` (combined: `03_kml_layers/scenes/02_enclave_mosaic_reveal.kml`)
- **Clean-Plate Border Reveal:** Render BOTH `02_enclave_mosaic_reveal_clean_plate.esp` (`V2`) and `02_enclave_mosaic_reveal.esp` (`V3`, with KML). Align frame 0 on both tracks, then keyframe `V3` Opacity `0% -> 100%` over `12–15` frames right on the border reveal word!
- **3D Track Points (`V4` Fusion):** `Enclave H1` (51.43850, 4.92950) -> *22 BELGIAN ENCLAVES (RED)*; `Dutch Counter-Enclave` (51.43950, 4.92340) -> *7 DUTCH COUNTER-ENCLAVES (BLUE)*
- **Matched Archival Media (`V3`):** `05_archival_media/Flag_Map_of_Baarle-Hertog_Baarle-Nassau.png` (CC BY-SA 4.0), `05_archival_media/Baarle-Hertog_and_Baarle-Nassau_border.jpg` (CC BY 4.0)
- **On-Screen Callouts:** `22 BELGIAN ENCLAVES`, `7 DUTCH COUNTER-ENCLAVES`, `30 TOTAL FRAGMENTS`
- **Country Flags / Icons:** BE, NL
- **Fusion / Resolve Effects:** Clean-plate opacity fade: V2 clean_plate -> V3 enclave KML overlay 0% to 100% over 14 frames right on 'twenty-two'
- **Archival Framing:** Keep full overhead jigsaw mosaic readable; optional tiny corner legend
- **Transition:** Hard cut from Benelux dive
- **SFX Cues (`A2`/`A3`):** Glass-shatter / map-snap SFX when red/blue enclaves illuminate (-14 dB)

### Beat 3: Low Oblique Glide Across Split Streets (`0:14.0 – 0:22.5` | `8.5s`)

- **Voiceover (`A1`):** It began as scattered medieval fields traded in 1198. When nineteenth-century treaty mapmakers couldn't untangle the patchwork, they simply locked every crooked property line in place.
- **Camera Module & Mood:** `border_trace` · `golden_hour` (Total `.esp` frames: `285` incl. `15f` head/tail handles; active beat frames `15–270`)
- **Earth Studio Project:** `02_earth_studio_esp/03_medieval_street_glide.esp` *(or drag-and-drop `02_earth_studio_esp/03_medieval_street_glide.esb`)*
- **Active KML Layers:** `baarle_hertog_enclaves`, `baarle_nassau_counter_enclaves` (combined: `03_kml_layers/scenes/03_medieval_street_glide.kml`)
- **3D Track Points (`V4` Fusion):** `Molenstraat Crossings` (51.43850, 4.93240) -> *9+ BORDER CROSSINGS ON ONE ROAD*; `Treaty Marker 214-215` (51.44300, 4.93080) -> *1843 TREATY OF MAASTRICHT*
- **Matched Archival Media (`V3`):** `05_archival_media/Grenspaal_Baarle.jpg` (Public domain), `05_archival_media/Exterieur_GIETIJZEREN_GRENSPAAL_ANNO_1198_-_Baarle-Nassau_-_20295727_-_RCE.jpg` (CC BY-SA 4.0), `05_archival_media/Baarle_border_110330.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `1198 FEUDAL LAND DEAL`, `1843 TREATY OF MAASTRICHT (5,732 PARCELS)`
- **Fusion / Resolve Effects:** 2.5D archival Polaroid card of historic Baarle border post sliding in upper-right for 2.5s
- **Archival Framing:** Upper-right tilted archival cutout over V2 golden-hour town fly-over
- **Transition:** Hard cut on 'It began'
- **SFX Cues (`A2`/`A3`):** Paper flip + wax-seal thump on '1198' (-14 dB)

### Beat 4: Front Door Rule Orbit at Loveren 2 / 19 (`0:22.5 – 0:31.5` | `9.0s`)

- **Voiceover (`A1`):** To stop neighborly chaos, Baarle invented the Front Door Rule: your house belongs to whichever country your door faces—so this doorway splits down the middle with two flags.
- **Camera Module & Mood:** `orbit_poi` · `crisp_documentary` (Total `.esp` frames: `300` incl. `15f` head/tail handles; active beat frames `15–285`)
- **Earth Studio Project:** `02_earth_studio_esp/04_front_door_orbit.esp` *(or drag-and-drop `02_earth_studio_esp/04_front_door_orbit.esb`)*
- **Active KML Layers:** `baarle_hertog_enclaves`, `loveren_house_footprint` (combined: `03_kml_layers/scenes/04_front_door_orbit.kml`)
- **Clean-Plate Border Reveal:** Render BOTH `04_front_door_orbit_clean_plate.esp` (`V2`) and `04_front_door_orbit.esp` (`V3`, with KML). Align frame 0 on both tracks, then keyframe `V3` Opacity `0% -> 100%` over `12–15` frames right on the border reveal word!
- **3D Track Points (`V4` Fusion):** `Loveren 2-19 Doorway` (51.44400, 4.91820) -> *LOVEREN 2 (BE) · LOVEREN 19 (NL)*
- **Matched Archival Media (`V3`):** `05_archival_media/Baarle-Hertog_Loveren_2_-_150095_-_onroerenderfgoed.jpg` (CC BY 4.0), `05_archival_media/Baarle-Hertog_Baarle-Nassau_08.jpg` (CC BY-SA 4.0), `05_archival_media/Baarle-Hertog_of_Baarle-Nassau_08.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `THE FRONT DOOR RULE`, `LOVEREN 2 (BE) / LOVEREN 19 (NL)`
- **Country Flags / Icons:** BE, NL
- **Fusion / Resolve Effects:** Clean-plate fade revealing cyan house outline & red H7 border slicing through the doorway, Slide in real Wikimedia split-door photo on upper-left card
- **Archival Framing:** Upper-left 2.5D card showing real Loveren 2/19 split door with two flags (3.2s)
- **Transition:** Hard cut onto Loveren 2/19 rooftop orbit
- **SFX Cues (`A2`/`A3`):** Doorbell / wooden knock foley (-14 dB), Camera shutter click on split-door photo

### Beat 5: Low-Altitude Tilt Over Zeeman Split Store (2020) (`0:31.5 – 0:41.5` | `10.0s`)

- **Voiceover (`A1`):** Usually no one notices—until 2020 lockdowns forced Belgium to shut non-essential stores while the Netherlands stayed open. One clothing shop literally taped off its Belgian half inside.
- **Camera Module & Mood:** `low_altitude_tilt` · `dramatic_overcast` (Total `.esp` frames: `330` incl. `15f` head/tail handles; active beat frames `15–315`)
- **Earth Studio Project:** `02_earth_studio_esp/05_zeeman_covid_tilt.esp` *(or drag-and-drop `02_earth_studio_esp/05_zeeman_covid_tilt.esb`)*
- **Active KML Layers:** `baarle_hertog_enclaves`, `baarle_nassau_counter_enclaves`, `zeeman_store_footprint` (combined: `03_kml_layers/scenes/05_zeeman_covid_tilt.kml`)
- **3D Track Points (`V4` Fusion):** `Zeeman NL Entrance` (51.44345, 4.92768) -> *NL ENTRANCE: OPEN (STATIONSSTRAAT 1A)*; `Zeeman BE Interior` (51.44362, 4.92770) -> *BE SIDE (~70% FLOOR): CLOSED*
- **Matched Archival Media (`V3`):** `05_archival_media/Baarle_border_114852.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `MARCH 2020 LOCKDOWN`, `NL HALF: OPEN | BE HALF: TAPED SHUT`
- **Country Flags / Icons:** NL, BE
- **Fusion / Resolve Effects:** Fusion animated yellow/black caution-tape bar across Zeeman Track Points, Red 'CLOSED (BE)' vs Green 'OPEN (NL)' floor-split tags pinned to roof
- **Archival Framing:** Keep 3D Zeeman retail building roof centered so Fusion split-store labels do the storytelling (zero copyrighted press photos needed)
- **Transition:** Hard cut on 'Usually'
- **SFX Cues (`A2`/`A3`):** Deep documentary sub-boom on '2020 lockdowns' (-13 dB), Crisp tape-rip foley on 'taped off'

### Beat 6: Twilight Pullback Over Crosses & Twin Town Halls (`0:41.5 – 0:49.0` | `7.5s`)

- **Voiceover (`A1`):** Today, thirty international border fragments weave through white sidewalk crosses across one peaceful village—and that’s why...
- **Camera Module & Mood:** `pullback_reveal` · `twilight_mystery` (Total `.esp` frames: `255` incl. `15f` head/tail handles; active beat frames `15–240`)
- **Earth Studio Project:** `02_earth_studio_esp/06_town_pullback_loop.esp` *(or drag-and-drop `02_earth_studio_esp/06_town_pullback_loop.esb`)*
- **Active KML Layers:** `baarle_hertog_enclaves`, `baarle_nassau_counter_enclaves` (combined: `03_kml_layers/scenes/06_town_pullback_loop.kml`)
- **3D Track Points (`V4` Fusion):** `Baarle-Hertog Town Hall` (51.44009, 4.92708) -> *BELGIAN TOWN HALL*; `Baarle-Nassau Town Hall` (51.44346, 4.93109) -> *DUTCH TOWN HALL (470m AWAY)*
- **Matched Archival Media (`V3`):** `05_archival_media/Baarle-Hertog_Rathaus.jpg` (CC BY-SA 4.0), `05_archival_media/Baarle-Hertog_Kerkstraat_4_-_150090_-_onroerenderfgoed.jpg` (CC BY 4.0), `05_archival_media/Gemeentehuis_Baarle-Nassau_in_kerstsfeer.jpg` (CC BY-SA 4.0), `05_archival_media/Gemeentehuis_Baarle-Nassau_kerst_2014.jpg` (CC BY-SA 4.0)
- **On-Screen Callouts:** `2 TOWN HALLS · 2 MAYORS · 1 VILLAGE`, `30 ENCLAVES`
- **Country Flags / Icons:** BE, NL
- **Fusion / Resolve Effects:** Brief 2.5D white-cross pavement photo card (0:42–0:44), then clean pullback, Hold full vocal energy into 'and that's why...' with 0.1s micro-cut straight back to Scene 1 frame 0
- **Archival Framing:** Show white +++ sidewalk cross photo early in the beat, then pull out clean to glowing mosaic
- **Transition:** Seamless audio-visual loop back to Scene 1 ('In this European town...')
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


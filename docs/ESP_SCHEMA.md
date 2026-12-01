# Google Earth Studio `.esp` & `.esb` Schema Specification

This document records the exact JSON structure, coordinate normalization formulas, assumptions, and calibration hooks implemented by `geo-shorts` (verified against real Google Earth Studio `modelVersion` 16, 17, and 18 project exports).

---

## 1. Top-Level `.esp` Structure

A Google Earth Studio project (`.esp`) is a plain UTF-8 JSON document with four top-level keys:

```json
{
  "modelVersion": 18,
  "settings": {
    "name": "fort_montgomery_01_hook_dive",
    "frameRate": 30,
    "dimensions": { "width": 1080, "height": 1920 },
    "duration": 180,
    "timeFormat": "frames"
  },
  "scenes": [
    {
      "animationModel": { "roving": false, "logarithmic": false, "groupedPosition": true },
      "duration": 180,
      "world": { "kmls": [ ... ] },
      "attributes": [ ... ],
      "cameraExport": { "logarithmic": false, "modelVersion": 2 },
      "trackPoints": [ ... ]
    }
  ],
  "playbackManager": {
    "range": { "start": 0, "end": 180 }
  }
}
```

### Timeline & Keyframe Time Convention
- `duration` is the **last 0-based frame index** (`total_frames`, e.g., `180` for frames `0..180`).
- Every keyframe stores `time` as a **normalized fraction in `[0.0, 1.0]`**:
  $$\text{time} = \frac{\text{frame}}{\text{duration}}$$
- Keyframes are strictly monotonically non-decreasing in `time`.

---

## 2. Normalized Value Encodings

Google Earth Studio stores numeric attribute values as normalized `relative` scalars in `[0.0, 1.0]` mapped against explicit `(minValueRange, maxValueRange)` bounds:

$$\text{relative} = \frac{v - v_{\min}}{v_{\max} - v_{\min}}, \qquad v = v_{\min} + \text{relative} \cdot (v_{\max} - v_{\min})$$

| Attribute (`type`) | Group Path (Default v18 Profile) | `minValueRange` | `maxValueRange` | Notes |
| :--- | :--- | :---: | :---: | :--- |
| `longitude` | `cameraGroup -> cameraPositionGroup -> position` | `-180.0` | `180.0` | Degrees East (`-180..+180`) |
| `latitude` | `cameraGroup -> cameraPositionGroup -> position` | `-90.0` | `90.0` | Degrees North (clamped to `[-89.9999, 89.9999]`) |
| `altitude` | `cameraGroup -> cameraPositionGroup -> position` | `-500.0` | `65117481.0` | Meters ASL, linear (`logarithmic: false`) by default |
| `rotationX` | `cameraGroup -> cameraRotationGroup` | `0.0` | `360.0` | Camera Pan / Heading (`0° = North`, `90° = East`) |
| `rotationY` | `cameraGroup -> cameraRotationGroup` | `0.0` | `180.0` | Camera Tilt (`0° = straight down nadir`, `90° = horizon`) |
| `rotationZ` | `cameraGroup -> cameraRotationGroup` | `0.0` | `360.0` | Camera Roll / Dutch angle (`0° = level`) |
| `fov` | `cameraGroup -> cameraLensGroup` | `1.0` | `179.0` | **Vertical** Field of View in degrees (GES default `20°` -> `0.106741573`) |

### Optical Constant-Speed Zoom vs. Linear Altitude Storage
Even though `.esp` stores `altitude` with `"logarithmic": false` for maximum cross-version predictability, `geo-shorts` computes dive and pullback keyframes using **exponential altitude sampling** ($h(u) = \exp(\ln h_0 + u (\ln h_1 - \ln h_0))$) every 3 frames. This prevents the "slow in space, sudden slam into the ground" artifact of linear interpolation while keeping Earth Studio's raw linear spline stable and predictable.

---

## 3. Easing, Handles & Hard Cuts (`master.esp`)

- **Cubic Bezier Handles:** On sparse keyframe tracks, GES accepts `transitionIn: {"x": -0.33, "y": 0.0}` and `transitionOut: {"x": 0.33, "y": 0.0}` offsets.
- **Dense Sampled Curves:** For coupled nonlinear 3D trajectories (`orbit_poi`, `fly_to`, `border_trace`, `globe_dive`, `low_altitude_tilt`, `pullback_reveal`), `geo-shorts` writes eased keyframes every `keyframe_step_frames` (default `3` frames = 10 Hz at 30fps) so the camera hugs circular orbits and curved borders without spline overshoot.
- **Hard Cuts in `master.esp`:** When a scene sets `"transition_in": "cut"`, the previous scene's final keyframe writes `"transitionOut": {"type": "step"}, "transitionLinked": false`, advancing cleanly by 1 frame to the next scene's exact starting camera state.
- **Head/Tail Handle Frames:** Per-scene `.esp` files pad `handle_frames` (default `15` frames = `0.5s`) before and after the active narration beat, using damped continuous velocity extrapolation (`±5.5%` eased progress) so editors in DaVinci Resolve never hit a frozen frame when trimming cuts.

---

## 4. Atmosphere & Lighting (`environmentGroup`)

Each scene's `mood` preset maps to `environmentGroup`:
- **Grouped Style (GES v17/v18 default):**
  - `sunGroup`: `sunVisibility` (`0` or `1`) + `worldTime` (`minValueRange` / `maxValueRange` UTC epoch milliseconds spanning June 21 00:00–24:00 UTC, with `relative` adjusted by `target_lon / 15.0` so e.g. `golden_hour` is always late afternoon local solar time anywhere on Earth!).
  - `cloudGroup`: `cloudVisibility`, `cloudopacity`, `cloudheight`, `clouddate`.
  - `starsPlanetsGroup`: `starsEnabled`.
  - `buildingsEnabled`: `1` (3D buildings enabled).
- **Flat Style (GES v16 legacy):** Automatically emitted if `geo-shorts calibrate` detects a flat `environmentGroup` (`planet`, `worldTime`, `cloud`, `buildingsEnabled`).

---

## 5. 3D Track Points (`trackPoints`) & KML Overlays (`.esb` Bundles)

### Track Points
Each `TrackPointSpec` is embedded using GES's canonical `coordinate.position.attributes` structure (`longitude`, `latitude`, `altitude` normalized identically to camera position):

```json
{
  "name": "Fort Montgomery",
  "coordinate": {
    "position": {
      "attributes": [
        { "type": "longitude", "value": { "minValueRange": -180.0, "maxValueRange": 180.0, "relative": 0.2962533 } },
        { "type": "latitude", "value": { "minValueRange": -90.0, "maxValueRange": 90.0, "relative": 0.7500337 } },
        { "type": "altitude", "value": { "minValueRange": -500.0, "maxValueRange": 65117481.0, "relative": 0.00000814, "logarithmic": false } }
      ]
    }
  }
}
```

When you render a scene in Google Earth Studio with **3D Tracking Data -> JSON** enabled, Earth Studio exports `cameraFrames[]` and `trackPoints[]` (with 3D ECEF/local coordinates and `fovVertical`), which `geo-shorts resolve-track` projects directly into DaVinci Resolve Free Fusion normalized coordinates (`X ∈ [0, 1]`, `Y = 1 - y_px / height`).

### `.esp` vs. `.esb` (Earth Studio Bundle)
Google Earth Studio stores external KML files on Google Drive when saving cloud projects, so a standalone `.esp` cannot embed raw KML XML inside its JSON. However, Google Earth Studio natively supports importing **`.esb` bundles** — standard ZIP archives containing:
- `<scene>.esp` (with `scenes[0].world.kmls[].url = null` and `"name": "<layer>.kml"`)
- `kml/<layer>.kml` for each active overlay

`geo-shorts build` writes **both**:
1. Standalone `.esp` files + separate `.kml` files (for manual KML attachment or clean-plate renders), AND
2. Ready-to-drag-and-drop `.esb` bundles (`export_esb_bundles: true`).

---

## 6. Known Schema Assumptions & Autonomous Calibration (`geo-shorts calibrate`)

Google does not publish an official open specification for `.esp`, and minor schema shifts have occurred across Earth Studio versions (for example `modelVersion` 16 vs. 17 vs. 18, `inTimeline` vs. `intimeline`, flat vs. grouped `environmentGroup`, `altitude.minValueRange` `-500` vs. `1`, or where `trackPoints` are serialized).

If Google Earth Studio ever updates its `.esp` schema, rejects a project file, or shifts altitude/rotation alignment:
1. Open Google Earth Studio, create a 3-second blank project with **1 camera move**, **1 Track Point**, and **1 KML overlay**, and save/download it as `reference.esp`.
2. Run:
   ```bash
   geo-shorts calibrate reference.esp
   ```
3. `geo-shorts` automatically extracts the exact `modelVersion`, value ranges, attribute tree nesting, `logarithmic` flag, `inTimeline` casing, and `trackPoints` location into `.geo_shorts_profile.json`, which every future `geo-shorts build` picks up automatically.

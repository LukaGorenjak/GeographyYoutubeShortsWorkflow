"""Google Earth Studio `.esp` and `.esb` (bundle) compiler."""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from typing import Any

from geo_shorts.esp.camera_modules import CameraKeyframe, CameraTrack, compile_camera_track
from geo_shorts.esp.easing import ges_transition_handles, step_transition
from geo_shorts.esp.moods import MOOD_PRESETS, MoodConfig, compute_world_time_ms
from geo_shorts.esp.profile import EspProfile
from geo_shorts.schema import EpisodeManifest, KmlLayerSpec, SceneSpec, TrackPointSpec


def _build_track_points_payload(
    track_points: list[TrackPointSpec],
    profile: EspProfile,
) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for tp in track_points:
        payload.append(
            {
                "name": tp.name,
                "coordinate": {
                    "position": {
                        "attributes": [
                            {
                                "type": "longitude",
                                "value": {
                                    "minValueRange": profile.lon_min,
                                    "maxValueRange": profile.lon_max,
                                    "relative": profile.encode_lon(tp.lon),
                                },
                            },
                            {
                                "type": "latitude",
                                "value": {
                                    "minValueRange": profile.lat_min,
                                    "maxValueRange": profile.lat_max,
                                    "relative": profile.encode_lat(tp.lat),
                                },
                            },
                            {
                                "type": "altitude",
                                "value": {
                                    "minValueRange": profile.alt_min,
                                    "maxValueRange": profile.alt_max,
                                    "relative": profile.encode_alt(tp.altitude_m),
                                    "logarithmic": profile.alt_logarithmic,
                                },
                            },
                        ]
                    }
                },
            }
        )
    return payload


def _build_kml_world_entries(
    kml_filenames: list[str],
    layer_styles: dict[str, KmlLayerSpec] | None = None,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for idx, fname in enumerate(kml_filenames):
        stem = Path(fname).stem
        line_hex = "FF3B30"
        fill_hex = "000000"
        fill_op = "00"
        line_w = 3
        if layer_styles and stem in layer_styles:
            st = layer_styles[stem].style
            line_hex = st.line_color.lstrip("#").lower()
            if st.fill_color:
                fill_hex = st.fill_color.lstrip("#").lower()
                fill_op = f"{int(round(st.fill_opacity * 255)):02x}"
            line_w = max(1, int(round(st.line_width)))
        entries.append(
            {
                "url": None,
                "name": fname,
                "style": {
                    "fillColor": fill_hex,
                    "fillOpacity": fill_op,
                    "fillVisible": "",
                    "outlineVisible": "",
                    "lineColor": line_hex,
                    "lineOpacity": "ff",
                    "lineWidth": line_w,
                },
                "refId": 2000 + idx,
                "idPrefix": f"kml176000000{1000 + idx}",
                "ignoredMissingLocalFiles": False,
            }
        )
    return entries


def _build_environment_group(
    mood: MoodConfig,
    target_lon: float,
    profile: EspProfile,
) -> dict[str, Any]:
    wt_min, wt_max, wt_rel = compute_world_time_ms(mood, target_lon)
    if profile.environment_style == "flat":
        return {
            "type": "environmentGroup",
            "attributes": [
                {"type": "planet", "value": {"world": "earth"}, "visible": True},
                {
                    "type": "worldTime",
                    "value": {
                        "minValueRange": wt_min,
                        "maxValueRange": wt_max,
                        "relative": wt_rel,
                    },
                    "visible": True,
                },
                {
                    "type": "cloud",
                    "value": {
                        "minValueRange": 0,
                        "maxValueRange": 1,
                        "relative": 1.0 if mood.clouds_enabled else 0.0,
                    },
                    "visible": True,
                },
                {
                    "type": "buildingsEnabled",
                    "value": {
                        "minValueRange": 0,
                        "maxValueRange": 1,
                        "relative": 1.0 if mood.buildings_enabled else 0.0,
                    },
                    "visible": True,
                },
            ],
        }

    # Default modern grouped environmentGroup (GES modelVersion 17/18)
    return {
        "type": "environmentGroup",
        "attributes": [
            {
                "type": "sunGroup",
                "attributes": [
                    {
                        "type": "sunVisibility",
                        "value": {"relative": 1.0 if mood.sun_enabled else 0.0},
                    },
                    {
                        "type": "worldTime",
                        "value": {
                            "minValueRange": wt_min,
                            "maxValueRange": wt_max,
                            "relative": wt_rel,
                        },
                    },
                ],
            },
            {
                "type": "cloudGroup",
                "attributes": [
                    {
                        "type": "cloudVisibility",
                        "value": {"relative": 1.0 if mood.clouds_enabled else 0.0},
                    },
                    {
                        "type": "cloudopacity",
                        "value": {"relative": mood.cloud_opacity},
                    },
                    {
                        "type": "cloudheight",
                        "value": {"relative": mood.cloud_height},
                    },
                    {
                        "type": "clouddate",
                        "value": {"relative": 0.5},
                    },
                ],
            },
            {
                "type": "starsPlanetsGroup",
                "attributes": [
                    {
                        "type": "starsEnabled",
                        "value": {"relative": 1.0 if mood.stars_enabled else 0.0},
                    }
                ],
            },
            {
                "type": "seawaterGroup",
                "attributes": [
                    {"type": "seawater", "value": {}},
                    {"type": "influence", "value": {"relative": 1}},
                ],
            },
            {
                "type": "buildingsEnabled",
                "value": {"relative": 1.0 if mood.buildings_enabled else 0.0},
            },
        ],
    }


def _make_keyframe_list(
    times: list[float],
    values: list[float],
    step_flags: list[bool],
    use_bezier: bool,
    easing: str,
) -> list[dict[str, Any]]:
    if not times or not values:
        return []

    n = len(times)
    # Collapse completely flat tracks (e.g. static roll=0 or fov=45) to a single keyframe
    if n == 1 or all(abs(v - values[0]) <= 1e-9 for v in values):
        return [{"time": round(times[0], 8), "value": values[0]}]

    # Prune redundant plateau duplicates while keeping step jumps and motion boundaries
    kept_indices: list[int] = [0]
    for idx in range(1, n - 1):
        v_curr = values[idx]
        v_prev = values[kept_indices[-1]]
        v_next = values[idx + 1]
        is_jump_out = step_flags[idx] and abs(v_next - v_curr) > 1e-9
        is_jump_in = step_flags[idx - 1] and abs(v_curr - values[idx - 1]) > 1e-9
        if is_jump_out or is_jump_in:
            kept_indices.append(idx)
            continue
        if abs(v_curr - v_prev) <= 1e-9 and abs(v_next - v_curr) <= 1e-9:
            continue
        kept_indices.append(idx)

    last_idx = n - 1
    if (
        abs(values[last_idx] - values[kept_indices[-1]]) > 1e-9
        or (step_flags[last_idx - 1] and abs(values[last_idx] - values[last_idx - 1]) > 1e-9)
    ):
        kept_indices.append(last_idx)

    kfs: list[dict[str, Any]] = []
    num_kept = len(kept_indices)
    for k_pos, orig_idx in enumerate(kept_indices):
        tm = times[orig_idx]
        val = values[orig_idx]
        is_step_out = (
            k_pos < num_kept - 1
            and step_flags[orig_idx]
            and abs(values[kept_indices[k_pos + 1]] - val) > 1e-9
        )
        kf: dict[str, Any] = {"time": round(tm, 8), "value": val}
        if is_step_out:
            kf["transitionOut"] = step_transition()
            kf["transitionLinked"] = False
        elif use_bezier and num_kept >= 2:
            prev_orig = kept_indices[k_pos - 1] if k_pos > 0 else orig_idx
            next_orig = kept_indices[k_pos + 1] if k_pos < num_kept - 1 else orig_idx
            prev_stepped = k_pos > 0 and step_flags[prev_orig]
            has_in = (
                k_pos > 0
                and not prev_stepped
                and abs(val - values[prev_orig]) > 1e-9
            )
            has_out = (
                k_pos < num_kept - 1
                and abs(values[next_orig] - val) > 1e-9
            )
            dt_in = (tm - times[prev_orig]) if has_in else 1.0
            dt_out = (times[next_orig] - tm) if has_out else 1.0
            t_in, t_out = ges_transition_handles(easing, dt_in=dt_in, dt_out=dt_out)  # type: ignore[arg-type]
            if has_in:
                kf["transitionIn"] = dict(t_in)
            if has_out:
                kf["transitionOut"] = dict(t_out)
            if has_in != has_out:
                kf["transitionLinked"] = False
        kfs.append(kf)
    return kfs


def build_esp_document(
    project_name: str,
    width: int,
    height: int,
    fps: int,
    duration_frames: int,
    keyframes: list[CameraKeyframe],
    mood: MoodConfig,
    target_lon: float,
    track_points: list[TrackPointSpec],
    profile: EspProfile,
    kml_filenames: list[str] | None = None,
    layer_styles: dict[str, KmlLayerSpec] | None = None,
    use_bezier: bool = False,
    easing: str = "ease_in_out",
) -> dict[str, Any]:
    """Assemble a schema-valid Google Earth Studio `.esp` dictionary."""
    if not keyframes:
        raise ValueError(f"Cannot build .esp '{project_name}' with zero keyframes")

    from geo_shorts.esp.easing import insert_heading_wrap_seams

    keyframes = insert_heading_wrap_seams(keyframes, CameraKeyframe)
    denom = float(max(1, duration_frames))
    times = [kf.frame / denom for kf in keyframes]
    step_flags = [kf.use_step_out for kf in keyframes]

    lon_vals = [profile.encode_lon(kf.lon) for kf in keyframes]
    lat_vals = [profile.encode_lat(kf.lat) for kf in keyframes]
    alt_vals = [profile.encode_alt(kf.altitude_m) for kf in keyframes]
    rx_vals = [profile.encode_rot_x(kf.heading_deg) for kf in keyframes]
    ry_vals = [profile.encode_rot_y(kf.tilt_deg) for kf in keyframes]
    rz_vals = [profile.encode_rot_z(kf.roll_deg) for kf in keyframes]
    fov_vals = [profile.encode_fov(kf.fov_deg) for kf in keyframes]

    tl_key = profile.in_timeline_key

    pos_leaf_attrs = [
        {
            "type": "longitude",
            "value": {
                "minValueRange": profile.lon_min,
                "maxValueRange": profile.lon_max,
                "relative": lon_vals[0],
            },
            "keyframes": _make_keyframe_list(times, lon_vals, step_flags, use_bezier, easing),
            tl_key: True,
        },
        {
            "type": "latitude",
            "value": {
                "minValueRange": profile.lat_min,
                "maxValueRange": profile.lat_max,
                "relative": lat_vals[0],
            },
            "keyframes": _make_keyframe_list(times, lat_vals, step_flags, use_bezier, easing),
            tl_key: True,
        },
        {
            "type": "altitude",
            "value": {
                "minValueRange": profile.alt_min,
                "maxValueRange": profile.alt_max,
                "relative": alt_vals[0],
                "logarithmic": profile.alt_logarithmic,
            },
            "keyframes": _make_keyframe_list(times, alt_vals, step_flags, use_bezier, easing),
            tl_key: True,
        },
    ]

    if profile.camera_position_nested_in_position:
        camera_pos_group = {
            "type": "cameraPositionGroup",
            tl_key: True,
            "attributes": [
                {
                    "type": "position",
                    tl_key: True,
                    "attributesLocked": True,
                    "attributes": pos_leaf_attrs,
                }
            ],
        }
    else:
        camera_pos_group = {
            "type": "cameraPositionGroup",
            tl_key: True,
            "attributes": pos_leaf_attrs,
        }

    camera_rot_group = {
        "type": "cameraRotationGroup",
        tl_key: True,
        "attributes": [
            {
                "type": "rotationX",
                "value": {
                    "minValueRange": profile.rot_x_min,
                    "maxValueRange": profile.rot_x_max,
                    "relative": rx_vals[0],
                },
                "keyframes": _make_keyframe_list(times, rx_vals, step_flags, use_bezier, easing),
                tl_key: True,
            },
            {
                "type": "rotationY",
                "value": {
                    "minValueRange": profile.rot_y_min,
                    "maxValueRange": profile.rot_y_max,
                    "relative": ry_vals[0],
                },
                "keyframes": _make_keyframe_list(times, ry_vals, step_flags, use_bezier, easing),
                tl_key: True,
            },
            {
                "type": "rotationZ",
                "value": {
                    "minValueRange": profile.rot_z_min,
                    "maxValueRange": profile.rot_z_max,
                    "relative": rz_vals[0],
                },
                "keyframes": _make_keyframe_list(times, rz_vals, step_flags, use_bezier, easing),
                tl_key: True,
            },
        ],
    }

    camera_lens_group = {
        "type": "cameraLensGroup",
        "attributes": [
            {
                "type": "fov",
                "value": {
                    "minValueRange": profile.fov_min,
                    "maxValueRange": profile.fov_max,
                    "relative": fov_vals[0],
                },
                "keyframes": _make_keyframe_list(times, fov_vals, step_flags, use_bezier, easing),
                tl_key: True,
            }
        ],
    }

    camera_target_effect = {
        "type": "cameraTargetEffect",
        "attributes": [
            {"type": "enabled", "value": {"relative": 0}},
            {
                "type": "poi",
                "attributes": [
                    {"type": "longitudePOI", "value": {}},
                    {"type": "latitudePOI", "value": {}},
                    {"type": "altitudePOI", "value": {"logarithmic": False}},
                ],
            },
            {"type": "influence", "value": {}},
        ],
    }

    scene_attributes: list[dict[str, Any]]
    if profile.camera_rotation_inside_camera_group:
        scene_attributes = [
            {
                "type": "cameraGroup",
                tl_key: True,
                "attributes": [
                    camera_pos_group,
                    camera_target_effect,
                    camera_rot_group,
                    camera_lens_group,
                ],
            },
            _build_environment_group(mood, target_lon, profile),
        ]
    else:
        scene_attributes = [
            {
                "type": "cameraGroup",
                tl_key: True,
                "attributes": [camera_pos_group, camera_lens_group],
            },
            camera_rot_group,
            _build_environment_group(mood, target_lon, profile),
        ]

    scene_obj: dict[str, Any] = {
        "animationModel": {
            "roving": False,
            "logarithmic": profile.alt_logarithmic,
            "groupedPosition": True,
        },
        "duration": duration_frames,
        "attributes": scene_attributes,
        "cameraExport": {
            "logarithmic": profile.alt_logarithmic,
            "modelVersion": profile.camera_export_model_version,
        },
    }

    if kml_filenames:
        scene_obj["world"] = {
            "kmls": _build_kml_world_entries(kml_filenames, layer_styles=layer_styles)
        }

    tp_payload = _build_track_points_payload(track_points, profile)
    if tp_payload:
        if profile.track_points_location == "camera_export":
            scene_obj["cameraExport"]["trackPoints"] = tp_payload
        elif profile.track_points_location == "scene":
            scene_obj["trackPoints"] = tp_payload

    esp_doc: dict[str, Any] = {
        "modelVersion": profile.model_version,
        "settings": {
            "name": project_name,
            "frameRate": fps,
            "dimensions": {"width": width, "height": height},
            "duration": duration_frames,
            "timeFormat": "frames",
        },
        "scenes": [scene_obj],
        "playbackManager": {"range": {"start": 0, "end": duration_frames}},
    }

    if tp_payload and profile.track_points_location == "root":
        esp_doc["trackPoints"] = tp_payload

    return esp_doc


def write_esp_file(esp_doc: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(esp_doc, indent=2) + "\n", encoding="utf-8")
    return out_path


def write_esb_bundle(esp_doc: dict[str, Any], esp_filename: str, kml_files: list[Path], out_path: Path) -> Path:
    """Write a drag-and-drop Google Earth Studio `.esb` ZIP bundling `.esp` + `kml/*.kml`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(esp_filename, json.dumps(esp_doc, indent=2) + "\n")
        for kml_path in kml_files:
            if kml_path.is_file():
                zf.write(kml_path, arcname=f"kml/{kml_path.name}")
    return out_path


def compile_episode_esps(
    manifest: EpisodeManifest,
    esp_out_dir: Path,
    profile: EspProfile,
    resolved_polylines: dict[str, list[tuple[float, float]]] | None = None,
    layer_kml_paths: dict[str, Path] | None = None,
) -> dict[str, Any]:
    """Compile all per-scene `.esp`, clean-plate `.esp`, `.esb` bundles, and `master.esp`.

    Returns a dictionary of compiled metadata (`tracks`, `scene_files`, `clean_plate_files`,
    `esb_files`, `master_file`).
    """
    esp_out_dir.mkdir(parents=True, exist_ok=True)
    tracks: list[CameraTrack] = []
    scene_files: dict[str, Path] = {}
    clean_plate_files: dict[str, Path] = {}
    esb_files: dict[str, Path] = {}

    for idx, scene in enumerate(manifest.scenes, start=1):
        prefix = f"{idx:02d}_{scene.id}"
        track = compile_camera_track(
            scene=scene,
            width=manifest.width,
            height=manifest.height,
            fps=manifest.fps,
            handle_frames=manifest.handle_frames,
            default_safe_zone_bias_y=manifest.safe_zone_bias_y,
            resolved_polylines=resolved_polylines,
        )
        tracks.append(track)

        mood = MOOD_PRESETS[scene.mood]
        active_kml_paths = [
            layer_kml_paths[lid]
            for lid in scene.active_kml_layers
            if layer_kml_paths and lid in layer_kml_paths and layer_kml_paths[lid].is_file()
        ]
        active_kml_names = [p.name for p in active_kml_paths]

        esp_doc = build_esp_document(
            project_name=f"{manifest.slug}_{prefix}",
            width=manifest.width,
            height=manifest.height,
            fps=manifest.fps,
            duration_frames=track.total_frames,
            keyframes=track.keyframes,
            mood=mood,
            target_lon=track.target_lon,
            track_points=scene.track_points,
            profile=profile,
            kml_filenames=active_kml_names,
            layer_styles=manifest.kml_layers,
            use_bezier=track.use_bezier_tangents,
            easing=track.easing,
        )
        esp_path = write_esp_file(esp_doc, esp_out_dir / f"{prefix}.esp")
        scene_files[scene.id] = esp_path

        if manifest.export_esb_bundles and active_kml_paths:
            esb_path = write_esb_bundle(
                esp_doc=esp_doc,
                esp_filename=esp_path.name,
                kml_files=active_kml_paths,
                out_path=esp_out_dir / f"{prefix}.esb",
            )
            esb_files[scene.id] = esb_path

        if scene.clean_plate_reveal:
            clean_doc = build_esp_document(
                project_name=f"{manifest.slug}_{prefix}_clean_plate",
                width=manifest.width,
                height=manifest.height,
                fps=manifest.fps,
                duration_frames=track.total_frames,
                keyframes=track.keyframes,
                mood=mood,
                target_lon=track.target_lon,
                track_points=scene.track_points,
                profile=profile,
                kml_filenames=[],
                layer_styles=None,
                use_bezier=track.use_bezier_tangents,
                easing=track.easing,
            )
            clean_path = write_esp_file(clean_doc, esp_out_dir / f"{prefix}_clean_plate.esp")
            clean_plate_files[scene.id] = clean_path

    master_file: Path | None = None
    master_esb: Path | None = None
    if manifest.export_master_esp:
        master_doc = _compile_master_esp(
            manifest=manifest,
            profile=profile,
            resolved_polylines=resolved_polylines,
            layer_kml_paths=layer_kml_paths,
        )
        master_file = write_esp_file(master_doc, esp_out_dir / "master.esp")
        if manifest.export_esb_bundles and layer_kml_paths:
            all_kmls = [p for p in layer_kml_paths.values() if p.is_file()]
            if all_kmls:
                master_esb = write_esb_bundle(
                    esp_doc=master_doc,
                    esp_filename="master.esp",
                    kml_files=all_kmls,
                    out_path=esp_out_dir / "master.esb",
                )

    return {
        "tracks": tracks,
        "scene_files": scene_files,
        "clean_plate_files": clean_plate_files,
        "esb_files": esb_files,
        "master_file": master_file,
        "master_esb": master_esb,
    }


def _compile_master_esp(
    manifest: EpisodeManifest,
    profile: EspProfile,
    resolved_polylines: dict[str, list[tuple[float, float]]] | None = None,
    layer_kml_paths: dict[str, Path] | None = None,
) -> dict[str, Any]:
    """Stitch all scenes sequentially into one continuous `master.esp` timeline."""
    master_keyframes: list[CameraKeyframe] = []
    seen_tp: dict[str, TrackPointSpec] = {}
    all_kml_names: list[str] = []
    cursor_frame = 0

    for scene_idx, scene in enumerate(manifest.scenes):
        # Compile scene with zero per-scene handles for tight continuous master edit
        track = compile_camera_track(
            scene=scene,
            width=manifest.width,
            height=manifest.height,
            fps=manifest.fps,
            handle_frames=0,
            default_safe_zone_bias_y=manifest.safe_zone_bias_y,
            resolved_polylines=resolved_polylines,
        )
        for tp in scene.track_points:
            seen_tp.setdefault(tp.name, tp)
        for lid in scene.active_kml_layers:
            if layer_kml_paths and lid in layer_kml_paths:
                fname = layer_kml_paths[lid].name
                if fname not in all_kml_names:
                    all_kml_names.append(fname)

        is_last_scene = scene_idx == len(manifest.scenes) - 1
        next_is_cut = (not is_last_scene) and (manifest.scenes[scene_idx + 1].transition_in == "cut")

        for kf_idx, kf in enumerate(track.keyframes):
            global_frame = cursor_frame + kf.frame
            # Ensure strictly monotonic frames across hard-cut seams
            if master_keyframes and global_frame <= master_keyframes[-1].frame:
                global_frame = master_keyframes[-1].frame + 0.01
            is_last_kf = kf_idx == len(track.keyframes) - 1
            master_keyframes.append(
                CameraKeyframe(
                    frame=global_frame,
                    lat=kf.lat,
                    lon=kf.lon,
                    altitude_m=kf.altitude_m,
                    heading_deg=kf.heading_deg,
                    tilt_deg=kf.tilt_deg,
                    roll_deg=kf.roll_deg,
                    fov_deg=kf.fov_deg,
                    use_step_out=(is_last_kf and next_is_cut),
                )
            )

        cursor_frame += track.beat_frames + (1 if next_is_cut else 0)

    total_duration = max(1, int(math.ceil(master_keyframes[-1].frame)))
    first_scene = manifest.scenes[0]
    first_lon = first_scene.camera_params.lon or first_scene.camera_params.start_lon or 0.0
    return build_esp_document(
        project_name=f"{manifest.slug}_master",
        width=manifest.width,
        height=manifest.height,
        fps=manifest.fps,
        duration_frames=total_duration,
        keyframes=master_keyframes,
        mood=MOOD_PRESETS[first_scene.mood],
        target_lon=first_lon,
        track_points=list(seen_tp.values()),
        profile=profile,
        kml_filenames=all_kml_names,
        layer_styles=manifest.kml_layers,
        use_bezier=False,
    )

"""Autonomous `.esp` schema calibrator (`geo-shorts calibrate <reference.esp>`)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from geo_shorts.esp.profile import DEFAULT_PROFILE_FILENAME, EspProfile


@dataclass
class CalibrationResult:
    profile: EspProfile
    profile_path: Path
    changes: list[str]
    detected_kmls: int
    detected_track_points: int


def _find_attr_with_parent(
    attrs: list[dict[str, Any]],
    target_type: str,
    parent_type: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    for item in attrs:
        cur_type = item.get("type")
        if cur_type == target_type:
            return (item, parent_type)
        children = item.get("attributes")
        if isinstance(children, list):
            found, ptype = _find_attr_with_parent(children, target_type, cur_type)
            if found is not None:
                return (found, ptype)
    return (None, None)


def inspect_reference_esp(ref_esp_path: Path) -> tuple[EspProfile, int, int]:
    """Inspect a user-exported Google Earth Studio `.esp` file and extract its exact schema profile."""
    data = json.loads(ref_esp_path.read_text(encoding="utf-8"))
    profile = EspProfile(source_reference=str(ref_esp_path.resolve()))

    if isinstance(data.get("modelVersion"), int):
        profile.model_version = data["modelVersion"]

    scenes = data.get("scenes", [])
    if not scenes:
        raise ValueError("Reference .esp has no scenes[] array")
    scene0 = scenes[0]

    cam_export = scene0.get("cameraExport", {})
    if isinstance(cam_export.get("modelVersion"), int):
        profile.camera_export_model_version = cam_export["modelVersion"]

    attrs = scene0.get("attributes", [])

    # Detect inTimeline vs intimeline key casing
    raw_text = ref_esp_path.read_text(encoding="utf-8")
    if '"intimeline"' in raw_text and '"inTimeline"' not in raw_text:
        profile.in_timeline_key = "intimeline"
    else:
        profile.in_timeline_key = "inTimeline"

    # Detect camera position nesting & ranges
    lon_attr, lon_parent = _find_attr_with_parent(attrs, "longitude")
    if lon_parent == "position":
        profile.camera_position_nested_in_position = True
    elif lon_parent == "cameraPositionGroup":
        profile.camera_position_nested_in_position = False

    rot_group, rot_parent = _find_attr_with_parent(attrs, "cameraRotationGroup")
    if rot_group is not None:
        profile.camera_rotation_inside_camera_group = rot_parent == "cameraGroup"

    # Detect environment grouping style
    sun_group, _ = _find_attr_with_parent(attrs, "sunGroup")
    cloud_group, _ = _find_attr_with_parent(attrs, "cloudGroup")
    if sun_group is not None or cloud_group is not None:
        profile.environment_style = "grouped"
    else:
        profile.environment_style = "flat"

    # Extract explicit numeric value ranges from reference attributes
    range_map = [
        ("longitude", "lon_min", "lon_max"),
        ("latitude", "lat_min", "lat_max"),
        ("altitude", "alt_min", "alt_max"),
        ("rotationX", "rot_x_min", "rot_x_max"),
        ("rotationY", "rot_y_min", "rot_y_max"),
        ("rotationZ", "rot_z_min", "rot_z_max"),
        ("fov", "fov_min", "fov_max"),
    ]
    for attr_name, min_field, max_field in range_map:
        attr, _ = _find_attr_with_parent(attrs, attr_name)
        if attr is None:
            continue
        val = attr.get("value", {})
        if isinstance(val.get("minValueRange"), (int, float)):
            setattr(profile, min_field, float(val["minValueRange"]))
        if isinstance(val.get("maxValueRange"), (int, float)):
            setattr(profile, max_field, float(val["maxValueRange"]))
        if attr_name == "altitude" and isinstance(val.get("logarithmic"), bool):
            profile.alt_logarithmic = val["logarithmic"]

    # Detect trackPoints location
    detected_tps = 0
    if isinstance(scene0.get("trackPoints"), list):
        profile.track_points_location = "scene"
        detected_tps = len(scene0["trackPoints"])
    elif isinstance(cam_export.get("trackPoints"), list):
        profile.track_points_location = "camera_export"
        detected_tps = len(cam_export["trackPoints"])
    elif isinstance(data.get("trackPoints"), list):
        profile.track_points_location = "root"
        detected_tps = len(data["trackPoints"])

    detected_kmls = len(scene0.get("world", {}).get("kmls", []))
    return profile, detected_kmls, detected_tps


def calibrate_from_reference(
    ref_esp_path: Path,
    profile_out_path: Path | None = None,
) -> CalibrationResult:
    """Inspect `ref_esp_path`, compare against defaults, and persist calibrated `.geo_shorts_profile.json`."""
    old_profile = EspProfile.load(profile_out_path)
    new_profile, n_kmls, n_tps = inspect_reference_esp(ref_esp_path)

    target_path = profile_out_path or (Path.cwd() / DEFAULT_PROFILE_FILENAME)
    new_profile.save(target_path)

    changes: list[str] = []
    old_dict = old_profile.model_dump()
    new_dict = new_profile.model_dump()
    for key, new_val in new_dict.items():
        if key == "source_reference":
            continue
        old_val = old_dict.get(key)
        if old_val != new_val:
            changes.append(f"{key}: {old_val!r} -> {new_val!r}")

    return CalibrationResult(
        profile=new_profile,
        profile_path=target_path,
        changes=changes,
        detected_kmls=n_kmls,
        detected_track_points=n_tps,
    )

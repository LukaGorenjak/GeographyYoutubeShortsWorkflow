"""Tests for GES -> DaVinci Resolve Fusion track converter and Wikimedia license filtering."""

from __future__ import annotations

import json
from pathlib import Path

from geo_shorts.media.wikimedia import is_commercial_safe_license
from geo_shorts.resolve.fusion_tracker import convert_ges_tracking_to_resolve


def test_fusion_tracker_3d_projection_and_y_flip(tmp_path: Path) -> None:
    # Synthetic GES 3D Tracking Data JSON:
    # Camera at origin looking along +Z (rotation = 0,0,0) with 60 deg vertical FOV on 1080x1920.
    # TrackPoint 1 dead center (0, 0, 100) -> pixel (540, 960) -> Fusion (0.5, 0.5).
    # TrackPoint 2 shifted +X and -Y (upper-right in image pixel coords where +Y is down) -> Fusion x>0.5, y>0.5.
    ges_json = {
        "name": "test_scene",
        "width": 1080,
        "height": 1920,
        "frameRate": 30,
        "numFrames": 3,
        "cameraFrames": [
            {"position": {"x": 0.0, "y": 0.0, "z": 0.0}, "rotation": {"x": 0.0, "y": 0.0, "z": 0.0}, "fovVertical": 60.0},
            {"position": {"x": 0.0, "y": 0.0, "z": 10.0}, "rotation": {"x": 0.0, "y": 0.0, "z": 0.0}, "fovVertical": 60.0},
            {"position": {"x": 0.0, "y": 0.0, "z": 20.0}, "rotation": {"x": 0.0, "y": 0.0, "z": 0.0}, "fovVertical": 60.0},
        ],
        "trackPoints": [
            {"name": "Fort Montgomery", "position": {"x": 0.0, "y": 0.0, "z": 100.0}},
            {"name": "Upper Right Pin", "position": {"x": 20.0, "y": -20.0, "z": 100.0}},
        ],
    }
    in_path = tmp_path / "scene_tracking.json"
    in_path.write_text(json.dumps(ges_json), encoding="utf-8")

    res = convert_ges_tracking_to_resolve(in_path, out_dir=tmp_path / "out", frame_offset=10)
    assert res["frame_count"] == 3
    assert res["track_points"] == ["Fort Montgomery", "Upper Right Pin"]

    setting_text = res["setting_path"].read_text(encoding="utf-8")
    assert "Tools = ordered()" in setting_text
    assert "Track_Fort_Montgomery = Transform" in setting_text
    assert "Track_Fort_Montgomery_XYPath = XYPath" in setting_text
    assert "[10] = { 0.500000" in setting_text

    lua_text = res["lua_path"].read_text(encoding="utf-8")
    assert "comp:AddTool('Transform'" in lua_text
    assert "Track_Upper_Right_Pin" in lua_text

    # Verify Y flip: upper-right point (y_px < 960) maps to Fusion y_fu > 0.5
    csv_lines = res["csv_path"].read_text(encoding="utf-8").splitlines()
    upper_row = [ln.split(",") for ln in csv_lines if "Upper Right Pin" in ln][0]
    x_fu, y_fu = float(upper_row[3]), float(upper_row[4])
    assert x_fu > 0.5
    assert y_fu > 0.5


def test_fusion_tracker_direct_2d_frames(tmp_path: Path) -> None:
    ges_2d = {
        "width": 1080,
        "height": 1920,
        "frameRate": 30,
        "trackPoints": [
            {
                "name": "Border Line",
                "frames": [
                    {"frame": 0, "x": 540.0, "y": 480.0},
                    {"frame": 1, "x": 550.0, "y": 490.0},
                ],
            }
        ],
    }
    in_path = tmp_path / "direct_2d.json"
    in_path.write_text(json.dumps(ges_2d), encoding="utf-8")

    res = convert_ges_tracking_to_resolve(in_path, out_dir=tmp_path)
    csv_lines = res["csv_path"].read_text(encoding="utf-8").splitlines()
    row0 = csv_lines[1].split(",")
    # x=540/1080 = 0.5, y = 1 - 480/1920 = 0.75
    assert abs(float(row0[3]) - 0.5) < 1e-5
    assert abs(float(row0[4]) - 0.75) < 1e-5


def test_wikimedia_commercial_license_filter() -> None:
    assert is_commercial_safe_license("Public domain") == (True, False)
    assert is_commercial_safe_license("PD-USGov") == (True, False)
    assert is_commercial_safe_license("CC0 1.0") == (True, False)
    assert is_commercial_safe_license("CC BY-SA 4.0") == (True, True)
    assert is_commercial_safe_license("CC BY 3.0") == (True, True)

    # Strictly rejected for monetized YouTube Partner Program videos
    assert is_commercial_safe_license("CC BY-NC 4.0")[0] is False
    assert is_commercial_safe_license("CC BY-NC-SA 3.0")[0] is False
    assert is_commercial_safe_license("CC BY-ND 4.0")[0] is False
    assert is_commercial_safe_license("Fair use")[0] is False
    assert is_commercial_safe_license("")[0] is False

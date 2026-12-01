"""Tests for all 8 camera modules, .esp/.esb compiler, clean plates, moods, and profile encoding."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from geo_shorts.esp.camera_modules import compile_camera_track
from geo_shorts.esp.compiler import compile_episode_esps
from geo_shorts.esp.moods import MOOD_PRESETS, compute_world_time_ms
from geo_shorts.esp.profile import EspProfile
from geo_shorts.esp.validator import validate_esp_file
from geo_shorts.schema import EpisodeManifest, SceneSpec


def test_profile_linear_and_logarithmic_roundtrip() -> None:
    lin = EspProfile(alt_logarithmic=False)
    for lon in (-179.5, -73.3488, 0.0, 139.6917):
        assert abs(lin.decode_lon(lin.encode_lon(lon)) - lon) < 1e-6
    for lat in (-80.0, 0.0, 45.00606, 78.22):
        assert abs(lin.decode_lat(lin.encode_lat(lat)) - lat) < 1e-6
    for alt in (34.0, 500.0, 12_500.0, 450_000.0):
        assert abs(lin.decode_alt(lin.encode_alt(alt)) - alt) < 1e-3

    logp = EspProfile(alt_logarithmic=True, alt_min=1.0, alt_max=65_117_481.0)
    for alt in (50.0, 1200.0, 250_000.0):
        assert abs(logp.decode_alt(logp.encode_alt(alt)) - alt) < 1e-2


def test_mood_world_time_adjusts_for_longitude() -> None:
    m = MOOD_PRESETS["golden_hour"]
    _, _, rel_ny = compute_world_time_ms(m, -73.35)
    _, _, rel_tokyo = compute_world_time_ms(m, 139.7)
    assert 0.0 <= rel_ny <= 1.0
    assert 0.0 <= rel_tokyo <= 1.0
    assert abs(rel_ny - rel_tokyo) > 0.25


@pytest.mark.parametrize(
    "module,params",
    [
        ("globe_dive", {"lat": 45.006, "lon": -73.349, "start_altitude_m": 300000, "end_altitude_m": 2000}),
        ("fly_to", {"start_lat": 44.99, "start_lon": -73.38, "end_lat": 45.01, "end_lon": -73.33}),
        ("orbit_poi", {"lat": 45.006, "lon": -73.349, "altitude_m": 400, "tilt": 48, "sweep_deg": 60}),
        (
            "border_trace",
            {"waypoints": [[45.01, -73.40], [45.0105, -73.35], [45.011, -73.30]], "altitude_m": 1200, "tilt": 45},
        ),
        ("top_down_reveal", {"lat": 45.006, "lon": -73.349, "span_width_m": 2500, "tilt": 4}),
        ("low_altitude_tilt", {"lat": 45.006, "lon": -73.349, "start_altitude_m": 200, "end_altitude_m": 500}),
        ("pullback_reveal", {"lat": 45.006, "lon": -73.349, "start_altitude_m": 400, "end_altitude_m": 5000}),
        ("hold_drift", {"lat": 45.006, "lon": -73.349, "altitude_m": 1500, "drift_distance_m": 120}),
    ],
)
def test_all_eight_camera_modules_compile_cleanly(module: str, params: dict) -> None:
    scene = SceneSpec.model_validate(
        {
            "id": f"test_{module}",
            "name": f"Test {module}",
            "duration_sec": 5.0,
            "vo_lines": ["Narration beat."],
            "camera_module": module,
            "camera_params": params,
        }
    )
    track = compile_camera_track(scene, width=1080, height=1920, fps=30, handle_frames=15)
    assert track.beat_frames == 150
    assert track.total_frames == 180
    assert track.keyframes[0].frame == 0
    assert track.keyframes[-1].frame == 180
    # Monotonic frame progression & valid physical altitudes
    frames = [kf.frame for kf in track.keyframes]
    assert frames == sorted(frames)
    assert all(kf.altitude_m >= 20.0 for kf in track.keyframes)


def test_compile_episode_clean_plates_master_and_esb(tmp_path: Path) -> None:
    dummy_kml = tmp_path / "border.kml"
    dummy_kml.write_text("<kml><Document/></kml>", encoding="utf-8")

    manifest = EpisodeManifest.model_validate(
        {
            "slug": "mini_ep",
            "title": "Mini Episode",
            "handle_frames": 10,
            "export_master_esp": True,
            "export_esb_bundles": True,
            "kml_layers": {
                "border": {
                    "name": "Border",
                    "source": "procedural",
                    "procedural": {"kind": "parallel", "lat": 45.0, "lon_min": -73.4, "lon_max": -73.3},
                }
            },
            "scenes": [
                {
                    "id": "s1",
                    "name": "Reveal",
                    "duration_sec": 4.0,
                    "vo_lines": ["First line."],
                    "camera_module": "top_down_reveal",
                    "camera_params": {"lat": 45.005, "lon": -73.35, "span_width_m": 2000},
                    "active_kml_layers": ["border"],
                    "clean_plate_reveal": True,
                    "track_points": [{"name": "Fort", "lat": 45.006, "lon": -73.349, "altitude_m": 34.0}],
                },
                {
                    "id": "s2",
                    "name": "Orbit",
                    "duration_sec": 4.0,
                    "vo_lines": ["Second line."],
                    "camera_module": "orbit_poi",
                    "camera_params": {"lat": 45.006, "lon": -73.349, "altitude_m": 400, "tilt": 50},
                    "transition_in": "cut",
                    "active_kml_layers": ["border"],
                },
            ],
        }
    )

    out_dir = tmp_path / "esp"
    res = compile_episode_esps(
        manifest=manifest,
        esp_out_dir=out_dir,
        profile=EspProfile(),
        layer_kml_paths={"border": dummy_kml},
    )

    assert (out_dir / "01_s1.esp").is_file()
    assert (out_dir / "01_s1_clean_plate.esp").is_file()
    assert (out_dir / "01_s1.esb").is_file()
    assert (out_dir / "master.esp").is_file()
    assert (out_dir / "master.esb").is_file()

    # Clean plate has identical keyframes and zero world.kmls
    reg = json.loads((out_dir / "01_s1.esp").read_text(encoding="utf-8"))
    cln = json.loads((out_dir / "01_s1_clean_plate.esp").read_text(encoding="utf-8"))
    assert "world" in reg["scenes"][0]
    assert "world" not in cln["scenes"][0]
    assert reg["scenes"][0]["attributes"] == cln["scenes"][0]["attributes"]
    assert len(reg["scenes"][0]["trackPoints"]) == 1

    # ESB ZIP contains both .esp and kml/border.kml
    with zipfile.ZipFile(out_dir / "01_s1.esb") as zf:
        assert "01_s1.esp" in zf.namelist()
        assert "kml/border.kml" in zf.namelist()

    # All generated .esp files pass strict validator
    for esp_p in out_dir.glob("*.esp"):
        rep = validate_esp_file(esp_p)
        assert rep.ok, rep.errors


def test_fly_to_continental_dive_converges_horizontally_while_high() -> None:
    scene = SceneSpec.model_validate(
        {
            "id": "usa_dive",
            "name": "USA Hover to Fort Dive",
            "duration_sec": 5.0,
            "vo_lines": ["Continental dive test."],
            "camera_module": "fly_to",
            "camera_params": {
                "start_lat": 39.8,
                "start_lon": -96.5,
                "start_altitude_m": 5_800_000.0,
                "end_lat": 45.00606,
                "end_lon": -73.3488,
                "end_altitude_m": 2800.0,
                "cruise_altitude_m": 5_800_000.0,
                "start_tilt": 0.0,
                "end_tilt": 32.0,
                "start_heading": 0.0,
                "end_heading": 0.0,
                "easing": "ease_in_out",
            },
        }
    )
    track = compile_camera_track(scene, width=1080, height=1920, fps=30, handle_frames=15)
    first = track.keyframes[0]
    mid = track.keyframes[len(track.keyframes) // 2]
    last = track.keyframes[-1]

    # Starts high over continental USA and lands near Fort Montgomery
    assert first.altitude_m > 5_000_000.0
    assert -100.0 < first.lon < -92.0
    assert last.altitude_m < 3_200.0
    assert abs(last.lon - (-73.3488)) < 0.05

    # By the time altitude drops below 100 km, camera is already close to target (no low-altitude ground skim)
    low_kfs = [k for k in track.keyframes if k.altitude_m < 100_000.0]
    assert low_kfs
    assert abs(low_kfs[0].lon - (-73.3488)) < 1.0
    assert mid.tilt_deg < 20.0


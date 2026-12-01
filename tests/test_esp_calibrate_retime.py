"""Tests for `geo-shorts calibrate` and `geo-shorts retime` (.srt & timings.json)."""

from __future__ import annotations

import json
from pathlib import Path

from geo_shorts.esp.calibrate import calibrate_from_reference
from geo_shorts.esp.retime import apply_scene_retimes, compute_durations_from_srt, load_timings_json
from geo_shorts.schema import EpisodeManifest


def test_calibrate_detects_custom_ranges_and_layout(tmp_path: Path) -> None:
    ref_esp = {
        "modelVersion": 16,
        "settings": {"name": "ref", "frameRate": 30, "dimensions": {"width": 1080, "height": 1920}, "duration": 90},
        "scenes": [
            {
                "duration": 90,
                "world": {"kmls": [{"name": "test.kml"}]},
                "attributes": [
                    {
                        "type": "cameraGroup",
                        "attributes": [
                            {
                                "type": "cameraPositionGroup",
                                "attributes": [
                                    {
                                        "type": "position",
                                        "attributes": [
                                            {"type": "longitude", "value": {"minValueRange": -180, "maxValueRange": 180}},
                                            {"type": "latitude", "value": {"minValueRange": -89.9999, "maxValueRange": 89.9999}},
                                            {
                                                "type": "altitude",
                                                "value": {
                                                    "minValueRange": 1,
                                                    "maxValueRange": 65117481,
                                                    "logarithmic": True,
                                                },
                                            },
                                        ],
                                    }
                                ],
                            },
                            {
                                "type": "cameraRotationGroup",
                                "attributes": [
                                    {"type": "rotationX", "value": {"minValueRange": -180, "maxValueRange": 180}},
                                    {"type": "rotationY", "value": {"minValueRange": 0, "maxValueRange": 180}},
                                ],
                            },
                        ],
                    },
                    {
                        "type": "environmentGroup",
                        "attributes": [{"type": "planet", "value": {"world": "earth"}}],
                    },
                ],
                "cameraExport": {"modelVersion": 2, "trackPoints": [{"name": "Pin1"}]},
            }
        ],
        "playbackManager": {"range": {"start": 0, "end": 90}},
    }
    ref_path = tmp_path / "reference.esp"
    ref_path.write_text(json.dumps(ref_esp), encoding="utf-8")
    prof_path = tmp_path / "profile.json"

    res = calibrate_from_reference(ref_path, profile_out_path=prof_path)
    assert prof_path.is_file()
    assert res.profile.model_version == 16
    assert res.profile.lat_max == 89.9999
    assert res.profile.alt_min == 1.0
    assert res.profile.alt_logarithmic is True
    assert res.profile.rot_x_min == -180.0
    assert res.profile.environment_style == "flat"
    assert res.profile.track_points_location == "camera_export"
    assert res.detected_kmls == 1
    assert res.detected_track_points == 1
    assert len(res.changes) >= 5


def _two_scene_manifest() -> EpisodeManifest:
    return EpisodeManifest.model_validate(
        {
            "slug": "retime_test",
            "title": "Retime Test",
            "scenes": [
                {
                    "id": "alpha",
                    "name": "Alpha",
                    "duration_sec": 5.0,
                    "vo_lines": ["One two three four five six"],
                    "camera_module": "hold_drift",
                    "camera_params": {"lat": 45.0, "lon": -73.35, "altitude_m": 1000},
                },
                {
                    "id": "beta",
                    "name": "Beta",
                    "duration_sec": 5.0,
                    "vo_lines": ["Seven eight nine ten eleven twelve"],
                    "camera_module": "hold_drift",
                    "camera_params": {"lat": 45.01, "lon": -73.35, "altitude_m": 1000},
                },
            ],
        }
    )


def test_retime_from_srt_and_timings_json(tmp_path: Path) -> None:
    manifest = _two_scene_manifest()

    # 1-to-1 SRT test
    srt_1to1 = tmp_path / "vo_1to1.srt"
    srt_1to1.write_text(
        "1\n00:00:00,000 --> 00:00:04,200\nOne two three four five six\n\n"
        "2\n00:00:04,200 --> 00:00:10,500\nSeven eight nine ten eleven twelve\n",
        encoding="utf-8",
    )
    durs = compute_durations_from_srt(manifest, srt_1to1)
    assert durs["alpha"] == 4.2
    assert durs["beta"] == 6.3

    # Multi-cue Whisper-style SRT test
    srt_multi = tmp_path / "vo_whisper.srt"
    srt_multi.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nOne two three\n\n"
        "2\n00:00:01,600 --> 00:00:03,400\nfour five six\n\n"
        "3\n00:00:03,600 --> 00:00:06,000\nSeven eight nine\n\n"
        "4\n00:00:06,100 --> 00:00:09,000\nten eleven twelve\n",
        encoding="utf-8",
    )
    durs_multi = compute_durations_from_srt(manifest, srt_multi)
    assert abs((durs_multi["alpha"] + durs_multi["beta"]) - 9.0) < 0.05
    assert 3.2 <= durs_multi["alpha"] <= 3.8

    # timings.json test
    tpath = tmp_path / "timings.json"
    tpath.write_text(json.dumps({"alpha": 3.75, "beta": 7.25}), encoding="utf-8")
    loaded_t = load_timings_json(tpath)
    retimed, changes = apply_scene_retimes(manifest, loaded_t)
    assert retimed.scenes[0].duration_sec == 3.75
    assert retimed.scenes[1].duration_sec == 7.25
    assert len(changes) == 2

"""Tests for Pydantic v2 EpisodeManifest schema contract and cross-reference validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from geo_shorts.schema import EpisodeManifest


def _minimal_manifest() -> dict:
    return {
        "slug": "test_ep",
        "title": "Test Border Mystery",
        "kml_layers": {
            "line_a": {
                "name": "Parallel",
                "source": "procedural",
                "procedural": {"kind": "parallel", "lat": 45.0, "lon_min": -74.0, "lon_max": -73.0},
            }
        },
        "scenes": [
            {
                "id": "scene_one",
                "name": "Opening Dive",
                "duration_sec": 6.0,
                "vo_lines": "Look closely at this straight line.",
                "camera_module": "globe_dive",
                "camera_params": {"lat": 45.0, "lon": -73.5},
                "active_kml_layers": ["line_a"],
            }
        ],
    }


def test_valid_minimal_manifest_and_coercions() -> None:
    m = EpisodeManifest.model_validate(_minimal_manifest())
    assert m.width == 1080
    assert m.height == 1920
    assert m.fps == 30
    assert m.handle_frames == 15
    assert m.scenes[0].vo_lines == ["Look closely at this straight line."]
    assert m.total_duration_sec == 6.0


def test_list_form_kml_layers_normalizes_to_dict() -> None:
    raw = _minimal_manifest()
    raw["kml_layers"] = [
        {
            "id": "line_a",
            "name": "Parallel",
            "source": "procedural",
            "procedural": {"kind": "parallel", "lat": 45.0, "lon_min": -74.0, "lon_max": -73.0},
        }
    ]
    m = EpisodeManifest.model_validate(raw)
    assert "line_a" in m.kml_layers


def test_undeclared_active_kml_layer_rejected() -> None:
    raw = _minimal_manifest()
    raw["scenes"][0]["active_kml_layers"] = ["does_not_exist"]
    with pytest.raises(ValidationError, match="undeclared KML layer"):
        EpisodeManifest.model_validate(raw)


def test_duplicate_scene_ids_rejected() -> None:
    raw = _minimal_manifest()
    raw["scenes"].append(dict(raw["scenes"][0]))
    with pytest.raises(ValidationError, match="Duplicate scene id"):
        EpisodeManifest.model_validate(raw)


def test_out_of_bounds_coordinates_rejected() -> None:
    raw = _minimal_manifest()
    raw["scenes"][0]["camera_params"]["lat"] = 95.0
    with pytest.raises(ValidationError):
        EpisodeManifest.model_validate(raw)


def test_fly_to_requires_start_and_end_coords() -> None:
    raw = _minimal_manifest()
    raw["scenes"][0]["camera_module"] = "fly_to"
    raw["scenes"][0]["camera_params"] = {"start_lat": 45.0, "start_lon": -73.5}
    with pytest.raises(ValidationError, match="fly_to"):
        EpisodeManifest.model_validate(raw)


def test_border_trace_requires_layer_or_waypoints() -> None:
    raw = _minimal_manifest()
    raw["scenes"][0]["camera_module"] = "border_trace"
    raw["scenes"][0]["camera_params"] = {"altitude_m": 1200.0}
    with pytest.raises(ValidationError, match="border_trace"):
        EpisodeManifest.model_validate(raw)

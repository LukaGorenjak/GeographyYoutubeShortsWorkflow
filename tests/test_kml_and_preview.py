"""Tests for procedural KML geometry, dual-stroke glowing KML XML, offline fallback, and Leaflet preview."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from geo_shorts.esp.camera_modules import compile_camera_track
from geo_shorts.esp.validator import validate_kml_file
from geo_shorts.kml.builder import build_episode_kmls, hex_to_kml_aabbggrr
from geo_shorts.kml.preview_map import generate_preview_map
from geo_shorts.schema import EpisodeManifest


def test_hex_to_kml_aabbggrr_conversion() -> None:
    # CSS #FF3B30 at 100% opacity -> alpha=ff, blue=30, green=3b, red=ff -> ff303bff
    assert hex_to_kml_aabbggrr("#FF3B30", 1.0) == "ff303bff"
    # CSS #00E5FF at 50% opacity -> alpha=80 (128), blue=ff, green=e5, red=00 -> 80ffe500
    assert hex_to_kml_aabbggrr("#00E5FF", 0.5) == "80ffe500"


def test_kml_procedural_osm_fallback_dual_stroke_and_preview(tmp_path: Path) -> None:
    manifest = EpisodeManifest.model_validate(
        {
            "slug": "kml_suite",
            "title": "KML Suite Test",
            "kml_layers": {
                "osm_border": {
                    "name": "OSM Border (Offline Fallback)",
                    "source": "osm_fetch",
                    "osm": {
                        "query_type": "international_border",
                        "bbox": [44.99, -73.40, 45.02, -73.30],
                        "fallback_geometry_type": "polyline",
                        "fallback_coords": [[45.010, -73.40], [45.0106, -73.35], [45.0112, -73.30]],
                    },
                    "style": {"line_color": "#FF3B30", "glow_enabled": True},
                },
                "parallel_45": {
                    "name": "45th Parallel",
                    "source": "procedural",
                    "procedural": {"kind": "parallel", "lat": 45.0, "lon_min": -73.40, "lon_max": -73.30},
                    "style": {"line_color": "#FFD60A", "glow_enabled": True},
                },
                "gap": {
                    "name": "Gap Strip",
                    "source": "procedural",
                    "procedural": {
                        "kind": "gap_polygon",
                        "top_layer_id": "osm_border",
                        "bottom_layer_id": "parallel_45",
                    },
                    "style": {"line_color": "#FF9F0A", "fill_color": "#FF3B30", "fill_opacity": 0.25},
                },
                "ring": {
                    "name": "Focus Ring",
                    "source": "procedural",
                    "procedural": {"kind": "focus_ring", "lat": 45.006, "lon": -73.349, "radius_m": 150, "rings": 2},
                },
                "measure": {
                    "name": "Distance Line",
                    "source": "procedural",
                    "procedural": {
                        "kind": "distance_callout_line",
                        "coords": [[45.0, -73.356], [45.0106, -73.356]],
                        "tick_length_m": 120.0,
                    },
                },
                "meridian": {
                    "name": "Meridian",
                    "source": "procedural",
                    "procedural": {"kind": "meridian", "lon": -73.35, "lat_min": 44.99, "lat_max": 45.02},
                },
            },
            "scenes": [
                {
                    "id": "sc1",
                    "name": "Overview",
                    "duration_sec": 6.0,
                    "vo_lines": ["Test scene."],
                    "camera_module": "top_down_reveal",
                    "camera_params": {"lat": 45.005, "lon": -73.35, "span_width_m": 2400},
                    "active_kml_layers": ["osm_border", "parallel_45", "gap", "ring", "measure", "meridian"],
                    "track_points": [{"name": "Fort", "lat": 45.006, "lon": -73.349, "altitude_m": 34.0}],
                }
            ],
        }
    )

    kml_dir = tmp_path / "kml"
    resolved, layer_paths, scene_paths = build_episode_kmls(
        manifest=manifest,
        kml_out_dir=kml_dir,
        cache_dir=tmp_path / "cache",
        offline=True,
    )

    assert len(layer_paths) == 6
    assert "sc1" in scene_paths
    assert resolved["osm_border"].source_note == "fallback (offline mode)"
    assert len(resolved["gap"].polygons) == 1
    assert len(resolved["ring"].lines) == 2
    assert len(resolved["measure"].lines) == 3  # main line + 2 perpendicular ticks

    # Validate every generated KML file: valid XML, zero <Point> pushpins, dual-stroke present
    for kpath in list(layer_paths.values()) + list(scene_paths.values()):
        rep = validate_kml_file(kpath)
        assert rep.ok, rep.errors
        assert not rep.warnings
        root = ET.parse(kpath).getroot()
        tags = {el.tag.split("}")[-1] for el in root.iter()}
        assert "Point" not in tags
        assert "IconStyle" not in tags

    # Verify glow dual-stroke emitted both _outer and _inner styles on osm_border
    border_xml = layer_paths["osm_border"].read_text(encoding="utf-8")
    assert 'id="osm_border_outer"' in border_xml
    assert 'id="osm_border_inner"' in border_xml

    # Verify static Leaflet preview_map.html generation
    track = compile_camera_track(manifest.scenes[0], 1080, 1920, 30, 15)
    preview_path = generate_preview_map(manifest, resolved, [track], tmp_path / "preview_map.html")
    html_text = preview_path.read_text(encoding="utf-8")
    assert "leaflet@1.9.4" in html_text
    assert "KML Suite Test" in html_text
    assert "Fort" in html_text

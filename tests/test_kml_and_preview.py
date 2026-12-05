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


def test_merge_single_linestring_and_country_border_helpers(tmp_path: Path) -> None:
    import json
    from shapely.geometry import LineString
    from geo_shorts.kml.gis_fetch import (
        _merge_and_clip_shapely,
        _query_country_border,
        _splice_ring_with_line,
        fetch_osm_layer,
    )
    from geo_shorts.schema import OsmFetchSpec

    # Regression: unary_union of one LineString must not crash Shapely linemerge
    single = LineString([(-74.0, 45.01), (-73.35, 45.011), (-72.5, 45.012)])
    lines, polys = _merge_and_clip_shapely([single], [], (44.99, -74.0, 45.03, -72.5))
    assert len(lines) == 1 and len(polys) == 0
    assert len(lines[0]) == 3

    # Ring splice across wrapped ring start index
    ring = [
        (45.004, -74.0),
        (45.005, -73.5),
        (45.006, -73.0),
        (44.0, -72.0),
        (43.0, -75.0),
        (45.003, -74.2),
        (45.004, -74.0),
    ]
    highres = [(45.011, -74.0), (45.011, -73.5), (45.012, -73.0)]
    spliced = _splice_ring_with_line(ring, highres, (44.99, -74.1, 45.03, -72.9))
    assert spliced[0] == spliced[-1]
    assert (45.011, -73.5) in spliced
    assert (45.005, -73.5) not in spliced

    # Country lookup prioritizes ADMIN over SOVEREIGNT (e.g. Territories vs United States of America)
    fake_ne = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"ADMIN": "Puerto Rico", "SOVEREIGNT": "United States of America"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-67.0, 18.0], [-66.0, 18.0], [-66.0, 18.5], [-67.0, 18.0]]],
                },
            },
            {
                "type": "Feature",
                "properties": {"ADMIN": "United States of America", "SOVEREIGNT": "United States of America"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-120.0, 35.0], [-75.0, 35.0], [-75.0, 48.0], [-120.0, 35.0]]],
                },
            },
        ],
    }
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "ne_50m_admin_0_countries.geojson").write_text(json.dumps(fake_ne), encoding="utf-8")

    spec = OsmFetchSpec(
        query_type="country_border",
        name="United States of America",
        as_outline=True,
        fallback_coords=[(35.0, -120.0), (35.0, -75.0)],
        fallback_lines=[[(60.0, -160.0), (65.0, -141.0), (60.0, -160.0)]],
    )
    out_lines, out_polys = _query_country_border(spec, cache_dir)
    assert len(out_lines) == 1 and out_polys == []
    assert any(lat > 40.0 for lat, _lon in out_lines[0])

    # Offline fallback_lines combines primary fallback_coords + fallback_lines
    offline_geom = fetch_osm_layer("usa", "USA", spec, tmp_path / "empty_cache", offline=True)
    assert len(offline_geom.lines) == 2


def test_polygon_holes_kml_and_max_area_filtering(tmp_path: Path) -> None:
    import json
    from geo_shorts.kml.builder import _write_kml_document
    from geo_shorts.kml.gis_fetch import ResolvedGeometry, _query_nominatim_with_holes
    from geo_shorts.schema import KmlLayerSpec, OsmFetchSpec

    # Verify max_polygon_area_deg2 isolates small enclaves and preserves interior holes
    cache_dir = tmp_path / "gis_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    fake_gj = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[4.0, 51.0], [5.0, 51.0], [5.0, 52.0], [4.0, 52.0], [4.0, 51.0]]],
            [
                [[4.92, 51.43], [4.94, 51.43], [4.94, 51.445], [4.92, 51.445], [4.92, 51.43]],
                [[4.925, 51.435], [4.93, 51.435], [4.93, 51.438], [4.925, 51.438], [4.925, 51.435]],
            ],
        ],
    }
    (cache_dir / "nominatim_R99999.json").write_text(json.dumps(fake_gj), encoding="utf-8")

    spec = OsmFetchSpec(
        query_type="nominatim",
        osm_id=99999,
        osm_type="relation",
        max_polygon_area_deg2=0.01,
    )
    lines, polys, holes = _query_nominatim_with_holes(spec, cache_dir=cache_dir)
    assert lines == []
    assert len(polys) == 1
    assert len(holes) == 1 and len(holes[0]) == 1

    # Verify KML builder emits <innerBoundaryIs> and passes validate_kml_file
    layer_spec = KmlLayerSpec(
        name="Enclave With Hole",
        source="osm_fetch",
        osm=spec,
        style={"line_color": "#FF3B30", "fill_color": "#FF3B30", "fill_opacity": 0.16, "glow_enabled": True},
    )
    geom = ResolvedGeometry(layer_id="enc", name="Enclave", polygons=polys, polygon_holes=holes)
    out_kml = _write_kml_document("Enclave Test", [("enc", layer_spec, geom)], tmp_path / "enclave.kml")
    xml_txt = out_kml.read_text(encoding="utf-8")
    assert "<innerBoundaryIs>" in xml_txt
    rep = validate_kml_file(out_kml)
    assert rep.ok, rep.errors



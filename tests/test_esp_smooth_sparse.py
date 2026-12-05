from __future__ import annotations

import json
from pathlib import Path

from geo_shorts.esp.camera_modules import compile_camera_track
from geo_shorts.esp.compiler import _make_keyframe_list, compile_episode_esps
from geo_shorts.esp.easing import chaikin_smooth_polyline, ges_transition_handles
from geo_shorts.esp.profile import EspProfile
from geo_shorts.esp.validator import validate_esp_file
from geo_shorts.schema import CameraParams, EpisodeManifest, KmlLayerSpec, KmlStyleSpec, ProceduralGeometrySpec, SceneSpec


def _find_attr_kfs(esp_doc: dict, attr_type: str) -> list[dict]:
    def walk(attrs: list[dict]) -> list[dict] | None:
        for attr in attrs:
            if attr.get("type") == attr_type:
                return attr.get("keyframes", [])
            if "attributes" in attr:
                found = walk(attr["attributes"])
                if found is not None:
                    return found
        return None

    kfs = walk(esp_doc["scenes"][0]["attributes"])
    assert kfs is not None
    return kfs


def test_adaptive_sparse_mode_drastically_reduces_keyframes() -> None:
    scene = SceneSpec(
        id="orbit_test",
        name="Orbit Test",
        duration_sec=8.0,
        vo_lines=["Test voiceover line."],
        camera_module="orbit_poi",
        camera_params=CameraParams(
            lat=51.444,
            lon=4.918,
            altitude_m=155.0,
            tilt=48.0,
            start_azimuth_deg=215.0,
            sweep_deg=65.0,
        ),
    )
    dense = compile_camera_track(
        scene.model_copy(
            update={"camera_params": scene.camera_params.model_copy(update={"keyframe_step_frames": 3})}
        ),
        fps=30,
        handle_frames=15,
        width=1080,
        height=1920,
    )
    sparse = compile_camera_track(
        scene,
        fps=30,
        handle_frames=15,
        width=1080,
        height=1920,
    )
    assert sparse.keyframes[0].frame == 0
    assert sparse.keyframes[-1].frame == 270
    assert len(sparse.keyframes) < len(dense.keyframes) * 0.35
    assert len(sparse.keyframes) <= 24


def test_constant_tracks_and_plateaus_deduplicate_without_step_bleed() -> None:
    # Completely constant channel collapses to 1 keyframe
    flat = _make_keyframe_list(
        times=[0.0, 0.25, 0.5, 0.75, 1.0],
        values=[0.5, 0.5, 0.5, 0.5, 0.5],
        step_flags=[False, False, True, False, False],
        use_bezier=True,
        easing="ease_in_out",
    )
    assert len(flat) == 1
    assert flat[0] == {"time": 0.0, "value": 0.5}

    # Plateau -> step jump -> Bezier ramp scales handles by dt and isolates the step cut
    mixed = _make_keyframe_list(
        times=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
        values=[0.2, 0.2, 0.2, 0.7, 0.9, 0.9],
        step_flags=[False, False, True, False, False, False],
        use_bezier=True,
        easing="ease_in_out",
    )
    assert len(mixed) == 4
    assert mixed[0]["time"] == 0.0
    assert mixed[1]["time"] == 0.4
    assert mixed[1]["transitionOut"] == {"type": "step"}
    assert "transitionIn" not in mixed[1]
    assert mixed[2]["time"] == 0.6
    assert "transitionIn" not in mixed[2]
    assert mixed[2]["transitionOut"]["x"] == round(0.33 * 0.2, 8)
    assert mixed[3]["time"] == 0.8
    assert mixed[3]["transitionIn"]["x"] == round(-0.33 * 0.2, 8)


def test_ges_transition_handles_scale_by_dt() -> None:
    t_in, t_out = ges_transition_handles("ease_in_out", dt_in=0.25, dt_out=0.5)
    assert t_in == {"x": -0.0825, "y": 0.0}
    assert t_out == {"x": 0.165, "y": 0.0}


def test_north_crossing_orbit_inserts_step_wrap_seam_in_scene_and_master(tmp_path: Path) -> None:
    manifest = EpisodeManifest(
        slug="north_wrap_test",
        title="North Crossing Orbit Wrap Seam Test",
        width=1080,
        height=1920,
        fps=30,
        handle_frames=15,
        export_master_esp=True,
        export_esb_bundles=False,
        kml_layers={
            "ring": KmlLayerSpec(
                name="Focus",
                description="Focus ring",
                source="procedural",
                procedural=ProceduralGeometrySpec(kind="focus_ring", lat=51.444, lon=4.918, radius_m=50.0),
                style=KmlStyleSpec(line_color="#FF3B30", line_width=1.5, glow_enabled=False),
            )
        },
        scenes=[
            SceneSpec(
                id="cross_north",
                name="Orbit Across North",
                duration_sec=6.0,
                vo_lines=["Crossing due North cleanly."],
                camera_module="orbit_poi",
                camera_params=CameraParams(
                    lat=51.444,
                    lon=4.918,
                    altitude_m=150.0,
                    tilt=45.0,
                    start_azimuth_deg=165.0,
                    sweep_deg=65.0,
                ),
                active_kml_layers=["ring"],
            )
        ],
    )
    outputs = compile_episode_esps(manifest, tmp_path, EspProfile())
    for esp_path in [outputs["scene_files"]["cross_north"], outputs["master_file"]]:
        assert esp_path is not None
        report = validate_esp_file(Path(esp_path))
        assert not report.errors, report.errors

        doc = json.loads(Path(esp_path).read_text(encoding="utf-8"))
        rx_kfs = _find_attr_kfs(doc, "rotationX")
        rz_kfs = _find_attr_kfs(doc, "rotationZ")
        assert len(rz_kfs) == 1

        step_indices = [
            i for i, kf in enumerate(rx_kfs)
            if kf.get("transitionOut", {}).get("type") == "step"
        ]
        assert len(step_indices) == 1
        si = step_indices[0]
        assert rx_kfs[si]["value"] * 360.0 > 359.9
        assert rx_kfs[si + 1]["value"] * 360.0 < 0.1

        # Verify no unstepped segment wraps backwards by >180 degrees
        for i in range(len(rx_kfs) - 1):
            if rx_kfs[i].get("transitionOut", {}).get("type") == "step":
                continue
            deg_jump = abs(rx_kfs[i + 1]["value"] - rx_kfs[i]["value"]) * 360.0
            assert deg_jump < 30.0


def test_chaikin_smooth_polyline_preserves_endpoints_and_softens_corner() -> None:
    pts = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
    smoothed = chaikin_smooth_polyline(pts, passes=2)
    assert smoothed[0] == pts[0]
    assert smoothed[-1] == pts[-1]
    assert len(smoothed) > len(pts)
    # Corner (0, 1) must be rounded inward (x > 0, y < 1) rather than sharp 90 deg
    assert any(0.05 < x < 0.95 and 0.05 < y < 0.95 for x, y in smoothed)


def test_baarle_manifest_kmls_and_esps_are_slim_and_valid() -> None:
    ep_path = Path(__file__).resolve().parents[1] / "episodes" / "baarle_enclaves" / "episode.json"
    manifest = EpisodeManifest.model_validate_json(ep_path.read_text(encoding="utf-8"))
    for layer in manifest.kml_layers.values():
        assert layer.style.line_width <= 2.0
        assert layer.style.glow_enabled is False
    assert "baarle_hertog_enclaves" not in manifest.scenes[0].active_kml_layers
    assert "baarle_macro_ring" in manifest.scenes[0].active_kml_layers
    assert manifest.scenes[5].transition_in == "cut"

    master_esp = ep_path.parent / "02_earth_studio_esp" / "master.esp"
    doc = json.loads(master_esp.read_text(encoding="utf-8"))
    total_kf = sum(len(_find_attr_kfs(doc, t)) for t in ("longitude", "latitude", "altitude", "rotationX", "rotationY", "rotationZ", "fov"))
    assert total_kf < 700

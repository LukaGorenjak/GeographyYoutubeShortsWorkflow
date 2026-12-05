"""End-to-end validation test for the Fort Montgomery ('Fort Blunder') pilot episode."""

from __future__ import annotations

from pathlib import Path

from geo_shorts.esp.validator import validate_path
from geo_shorts.pipeline import build_episode

REPO_ROOT = Path(__file__).resolve().parent.parent
PILOT_MANIFEST = REPO_ROOT / "episodes" / "fort_montgomery" / "episode.json"


def test_fort_montgomery_pilot_end_to_end_offline_build_and_validate(tmp_path: Path) -> None:
    assert PILOT_MANIFEST.is_file()
    out_dir = tmp_path / "fort_montgomery"

    summary = build_episode(
        manifest_path=PILOT_MANIFEST,
        out_root=out_dir,
        cache_root=tmp_path / ".cache",
        offline=True,
        skip_media=True,
    )

    assert summary.slug == "fort_montgomery"
    assert summary.scene_count == 6
    assert summary.esp_count == 7  # 6 per-scene + master.esp
    assert summary.clean_plate_count == 2  # scenes 2 & 5 clean_plate_reveal=true
    assert summary.esb_count == 7  # 6 per-scene + master.esb
    assert summary.kml_layer_count == 8

    # Verify complete 6-folder directory contract
    expected_folders = [
        "01_script_and_manifest",
        "02_earth_studio_esp",
        "03_kml_layers",
        "04_preview",
        "05_archival_media",
        "06_resolve_handoff",
    ]
    for folder in expected_folders:
        assert (out_dir / folder).is_dir(), f"Missing output folder: {folder}"

    assert (out_dir / "01_script_and_manifest" / "script.md").is_file()
    assert (out_dir / "01_script_and_manifest" / "fact_dossier.md").is_file()
    assert (out_dir / "03_kml_layers" / "layers" / "usa_whole_border.kml").is_file()
    assert (out_dir / "03_kml_layers" / "layers" / "canada_whole_border.kml").is_file()
    assert (out_dir / "04_preview" / "preview_map.html").is_file()
    assert (out_dir / "05_archival_media" / "ATTRIBUTION.md").is_file()
    assert (out_dir / "06_resolve_handoff" / "edit_sheet.md").is_file()

    # Verify intended 45th parallel is Green (#22C55E -> fa5ec522) and blunder border is Red (#FF3B30 -> ff303bff)
    assert "fa5ec522" in (out_dir / "03_kml_layers" / "layers" / "true_45th_parallel.kml").read_text(encoding="utf-8")
    assert "ff303bff" in (out_dir / "03_kml_layers" / "layers" / "us_canada_border_real.kml").read_text(encoding="utf-8")
    assert "f5ff7929" in (out_dir / "03_kml_layers" / "layers" / "usa_whole_border.kml").read_text(encoding="utf-8")
    assert "f5303bff" in (out_dir / "03_kml_layers" / "layers" / "canada_whole_border.kml").read_text(encoding="utf-8")

    # Validate every single compiled .json, .esp, and .kml file
    reports = validate_path(out_dir)
    assert len(reports) >= 22
    failures = [r for r in reports if not r.ok]
    assert not failures, [f"{r.target}: {r.errors}" for r in failures]

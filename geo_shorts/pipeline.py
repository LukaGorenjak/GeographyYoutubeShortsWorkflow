"""End-to-end deterministic episode build pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from geo_shorts.esp.compiler import compile_episode_esps
from geo_shorts.esp.profile import EspProfile
from geo_shorts.kml.builder import build_episode_kmls
from geo_shorts.kml.preview_map import generate_preview_map
from geo_shorts.media.wikimedia import ArchivalAsset, fetch_archival_media, write_attribution_md
from geo_shorts.resolve.edit_sheet import write_edit_sheet, write_script_and_dossier
from geo_shorts.resolve.fusion_tracker import (
    ProjectedSample,
    TrackSeries,
    generate_fusion_setting,
)
from geo_shorts.schema import EpisodeManifest


@dataclass
class BuildSummary:
    episode_dir: Path
    slug: str
    title: str
    scene_count: int
    esp_count: int
    clean_plate_count: int
    esb_count: int
    kml_layer_count: int
    archival_count: int
    preview_map_path: Path
    edit_sheet_path: Path
    layer_sources: dict[str, str]


def _write_sample_fusion_template(manifest: EpisodeManifest, out_dir: Path) -> Path:
    """Write a starter Fusion `.setting` macro listing the episode's Track Point node names."""
    seen: list[str] = []
    series: list[TrackSeries] = []
    for scene in manifest.scenes:
        for tp in scene.track_points:
            if tp.name in seen:
                continue
            seen.append(tp.name)
            safe = "".join(ch if ch.isalnum() else "_" for ch in tp.name).strip("_") or "Point"
            series.append(
                TrackSeries(
                    name=tp.name,
                    node_name=f"Track_{safe}",
                    samples=[
                        ProjectedSample(0, 0.5, 0.58, manifest.width * 0.5, manifest.height * 0.42, True),
                        ProjectedSample(
                            manifest.fps, 0.5, 0.58, manifest.width * 0.5, manifest.height * 0.42, True
                        ),
                    ],
                )
            )
    if not series:
        series.append(
            TrackSeries(
                name="Hero_Landmark",
                node_name="Track_Hero_Landmark",
                samples=[
                    ProjectedSample(0, 0.5, 0.58, manifest.width * 0.5, manifest.height * 0.42, True),
                    ProjectedSample(30, 0.5, 0.58, manifest.width * 0.5, manifest.height * 0.42, True),
                ],
            )
        )
    out_path = out_dir / "fusion_track_template_placeholder.setting"
    out_path.write_text(
        generate_fusion_setting(series, source_name=f"{manifest.slug}_placeholder"),
        encoding="utf-8",
    )
    return out_path


def load_manifest(manifest_path: Path) -> EpisodeManifest:
    """Load and strictly validate an `episode.json` manifest."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    return EpisodeManifest.model_validate(raw)


def build_episode(
    manifest_path: Path,
    out_root: Path | None = None,
    cache_root: Path | None = None,
    profile_path: Path | None = None,
    offline: bool = False,
    skip_media: bool = False,
) -> BuildSummary:
    """Compile an `episode.json` manifest into the complete 6-folder production package."""
    manifest = load_manifest(manifest_path)
    profile = EspProfile.load(profile_path)

    # Default output directory: if manifest already sits inside `episodes/<slug>/episode.json`,
    # build straight into `episodes/<slug>/`; otherwise create `episodes/<slug>/`.
    if out_root is not None:
        episode_dir = out_root
    elif manifest_path.parent.name == manifest.slug:
        episode_dir = manifest_path.parent
    else:
        episode_dir = manifest_path.parent / "episodes" / manifest.slug

    cache_base = cache_root or (Path.cwd() / ".cache")
    gis_cache = cache_base / "gis"
    media_cache = cache_base / "media"

    dir_01 = episode_dir / "01_script_and_manifest"
    dir_02 = episode_dir / "02_earth_studio_esp"
    dir_03 = episode_dir / "03_kml_layers"
    dir_04 = episode_dir / "04_preview"
    dir_05 = episode_dir / "05_archival_media"
    dir_06 = episode_dir / "06_resolve_handoff"

    # 1. Script, manifest copy & fact dossier
    write_script_and_dossier(manifest, dir_01)

    # 2. Hybrid OSM + procedural KML layers
    resolved_layers, layer_kml_paths, _scene_kml_paths = build_episode_kmls(
        manifest=manifest,
        kml_out_dir=dir_03,
        cache_dir=gis_cache,
        offline=offline,
    )
    resolved_polylines = {
        lid: geom.primary_polyline for lid, geom in resolved_layers.items() if geom.primary_polyline
    }

    # 3. Modular Google Earth Studio .esp + clean plates + .esb bundles + master.esp
    esp_result: dict[str, Any] = compile_episode_esps(
        manifest=manifest,
        esp_out_dir=dir_02,
        profile=profile,
        resolved_polylines=resolved_polylines,
        layer_kml_paths=layer_kml_paths,
    )
    tracks = esp_result["tracks"]

    # 4. Static 2D Leaflet verification map
    preview_path = generate_preview_map(
        manifest=manifest,
        resolved_layers=resolved_layers,
        tracks=tracks,
        out_path=dir_04 / "preview_map.html",
    )

    # 5. Wikimedia Commons commercial-safe archival imagery + ATTRIBUTION.md
    assets: list[ArchivalAsset]
    if skip_media:
        assets = []
        write_attribution_md(manifest, assets, dir_05 / "ATTRIBUTION.md")
    else:
        assets = fetch_archival_media(
            manifest=manifest,
            media_out_dir=dir_05,
            cache_dir=media_cache,
            max_per_query=2,
            offline=offline,
        )

    # 6. DaVinci Resolve Free edit sheet & Fusion starter template
    edit_sheet_path = write_edit_sheet(
        manifest=manifest,
        tracks=tracks,
        assets=assets,
        out_path=dir_06 / "edit_sheet.md",
    )
    _write_sample_fusion_template(manifest, dir_06)

    esp_count = len(esp_result["scene_files"]) + (1 if esp_result["master_file"] else 0)
    esb_count = len(esp_result["esb_files"]) + (1 if esp_result["master_esb"] else 0)
    downloaded_count = sum(1 for a in assets if a.local_path and a.local_path.is_file())

    return BuildSummary(
        episode_dir=episode_dir,
        slug=manifest.slug,
        title=manifest.title,
        scene_count=len(manifest.scenes),
        esp_count=esp_count,
        clean_plate_count=len(esp_result["clean_plate_files"]),
        esb_count=esb_count,
        kml_layer_count=len(layer_kml_paths),
        archival_count=downloaded_count,
        preview_map_path=preview_path,
        edit_sheet_path=edit_sheet_path,
        layer_sources={lid: g.source_note for lid, g in resolved_layers.items()},
    )

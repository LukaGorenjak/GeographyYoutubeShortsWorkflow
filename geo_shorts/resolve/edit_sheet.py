"""Generators for `script.md`, `fact_dossier.md`, and DaVinci Resolve Free `edit_sheet.md`."""

from __future__ import annotations

from pathlib import Path

from geo_shorts.esp.camera_modules import CameraTrack
from geo_shorts.media.wikimedia import ArchivalAsset
from geo_shorts.schema import EpisodeManifest


def _fmt_tc(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = seconds - mins * 60
    return f"{mins}:{secs:04.1f}"


def write_script_and_dossier(
    manifest: EpisodeManifest,
    out_dir: Path,
) -> tuple[Path, Path, Path]:
    """Write `episode.json`, clean TTS `script.md`, and `fact_dossier.md` into `01_script_and_manifest/`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_copy = out_dir / "episode.json"
    manifest_copy.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")

    # Clean TTS / teleprompter script + beat pacing table
    full_vo = "\n\n".join(" ".join(s.vo_lines) for s in manifest.scenes)
    word_count = len(full_vo.split())
    script_lines = [
        f"# Voiceover Script — {manifest.title}",
        "",
        f"- **Episode Slug:** `{manifest.slug}`",
        f"- **Estimated Duration:** `{manifest.total_duration_sec:.1f}s` ({len(manifest.scenes)} modular scenes)",
        f"- **Word Count:** `{word_count} words` (~{word_count / max(0.1, manifest.total_duration_sec / 60.0):.0f} WPM)",
        "",
        "## Clean TTS / Teleprompter Text (Copy-Paste Ready)",
        "",
        full_vo,
        "",
        "## Beat-by-Beat Pacing Breakdown",
        "",
        "| # | Scene ID | Timecode | Dur (s) | Camera Module | Mood | Voiceover Lines |",
        "| :---: | :--- | :---: | :---: | :--- | :--- | :--- |",
    ]
    cursor = 0.0
    for idx, scene in enumerate(manifest.scenes, start=1):
        t0, t1 = cursor, cursor + scene.duration_sec
        cursor = t1
        vo_txt = " ".join(scene.vo_lines).replace("|", "\\|")
        script_lines.append(
            f"| {idx} | `{scene.id}` | `{_fmt_tc(t0)}–{_fmt_tc(t1)}` | `{scene.duration_sec:.1f}s` | "
            f"`{scene.camera_module}` | `{scene.mood}` | {vo_txt} |"
        )
    script_path = out_dir / "script.md"
    script_path.write_text("\n".join(script_lines) + "\n", encoding="utf-8")

    # Fact & Coordinate Dossier
    dossier_lines = [
        f"# Verified Fact & Coordinate Dossier — {manifest.title}",
        "",
    ]
    if manifest.fact_dossier and manifest.fact_dossier.summary:
        dossier_lines.extend([manifest.fact_dossier.summary, ""])

    if manifest.fact_dossier and manifest.fact_dossier.facts:
        dossier_lines.extend(
            [
                "## Historical & Geographical Facts",
                "",
                "| Date / Metric | Verified Fact | Primary Source |",
                "| :--- | :--- | :--- |",
            ]
        )
        for fact in manifest.fact_dossier.facts:
            dossier_lines.append(f"| **{fact.date_or_metric}** | {fact.claim} | {fact.source} |")
        dossier_lines.append("")

    # Coordinate register collected from Track Points
    seen_tp: set[str] = set()
    tp_rows: list[str] = []
    for scene in manifest.scenes:
        for tp in scene.track_points:
            if tp.name in seen_tp:
                continue
            seen_tp.add(tp.name)
            tp_rows.append(
                f"| **{tp.name}** | `{tp.lat:.6f}` | `{tp.lon:.6f}` | `{tp.altitude_m:.0f}m` | {tp.label_hint or '—'} |"
            )
    if tp_rows:
        dossier_lines.extend(
            [
                "## Verified Key Coordinates (3D Track Points)",
                "",
                "| Landmark / Label | Latitude | Longitude | Altitude | Resolve Callout Hint |",
                "| :--- | :---: | :---: | :---: | :--- |",
                *tp_rows,
                "",
            ]
        )

    if manifest.fact_dossier and manifest.fact_dossier.sources:
        dossier_lines.extend(["## Authoritative References", ""])
        for src in manifest.fact_dossier.sources:
            dossier_lines.append(f"- {src}")
        dossier_lines.append("")

    dossier_path = out_dir / "fact_dossier.md"
    dossier_path.write_text("\n".join(dossier_lines) + "\n", encoding="utf-8")
    return manifest_copy, script_path, dossier_path


def write_edit_sheet(
    manifest: EpisodeManifest,
    tracks: list[CameraTrack],
    assets: list[ArchivalAsset],
    out_path: Path,
) -> Path:
    """Write beat-by-beat manual editing guide (`06_resolve_handoff/edit_sheet.md`) for DaVinci Resolve Free."""
    assets_by_scene: dict[str, list[ArchivalAsset]] = {}
    for a in assets:
        for sid in a.scene_ids:
            assets_by_scene.setdefault(sid, []).append(a)

    lines = [
        f"# DaVinci Resolve (Free) Edit Sheet — {manifest.title}",
        "",
        "## Project & Timeline Setup",
        f"- **Resolution / FPS:** `{manifest.width}x{manifest.height}` (9:16 Vertical) @ `{manifest.fps} fps`",
        f"- **Per-Scene Handle Frames:** `{manifest.handle_frames}` frames head & `{manifest.handle_frames}` frames tail "
        f"(`{manifest.handle_frames / manifest.fps:.2f}s` each side for smooth trimming & voiceover sync)",
        "- **Audio Rule (Pure YPP Zero-Split):** Keep `0` commercial Shorts Audio Picker songs. Use YouTube Audio Library "
        "ambient bed on `A4` (`-26 dB`) + CC0 foley SFX on `A2`/`A3` (`-14 dB`) + VO on `A1` (`-14 LUFS`).",
        "- **Google Attribution Safe-Zone Rule:** Never crop out Google Earth Studio's bottom attribution watermark. "
        "Frame GES footage inside a stylized upper-middle Dossier Viewport (above YouTube's bottom 22% UI bar) or keep the watermark clearly visible.",
        "- **Re-timing After Voiceover:** If final voiceover durations differ from estimates, run "
        "`geo-shorts retime 01_script_and_manifest/episode.json --srt voiceover.srt --rebuild` to recompile `.esp` scenes cleanly.",
        "",
        "## Recommended Track Stack (`1080x1920` @ `30fps`)",
        "- `ST1`: AutoSubs Whisper captions (2–4 word chunks, safe lower-middle band)",
        "- `V5`: Subtle film grain + vignette Adjustment Clip (`12–15%` opacity)",
        "- `V4`: Fusion Track-Point Callouts (Text+, flags, pulsing pins driven by `geo-shorts resolve-track`)",
        "- `V3`: Foreground Archival Cutouts (`05_archival_media/`, 2.5D DVE zoom + drop shadow) OR KML overlay plate for Clean-Plate fades",
        "- `V2`: Primary Google Earth Studio Renders (`02_earth_studio_esp/`)",
        "- `V1`: Subtle dark blueprint / parchment backdrop",
        "",
        "---",
        "",
        "## Beat-by-Beat Edit Plan",
        "",
    ]

    cursor = 0.0
    for idx, (scene, track) in enumerate(zip(manifest.scenes, tracks), start=1):
        t0, t1 = cursor, cursor + scene.duration_sec
        cursor = t1
        prefix = f"{idx:02d}_{scene.id}"
        esp_clip = f"02_earth_studio_esp/{prefix}.esp"
        esb_clip = f"02_earth_studio_esp/{prefix}.esb"
        kml_bundle = f"03_kml_layers/scenes/{prefix}.kml" if scene.active_kml_layers else "None"
        matched_assets = assets_by_scene.get(scene.id, [])

        lines.extend(
            [
                f"### Beat {idx}: {scene.name} (`{_fmt_tc(t0)} – {_fmt_tc(t1)}` | `{scene.duration_sec:.1f}s`)",
                "",
                f"- **Voiceover (`A1`):** {' '.join(scene.vo_lines)}",
                f"- **Camera Module & Mood:** `{scene.camera_module}` · `{scene.mood}` "
                f"(Total `.esp` frames: `{track.total_frames}` incl. `{track.handle_frames}f` head/tail handles; "
                f"active beat frames `{track.active_start_frame}–{track.active_end_frame}`)",
                f"- **Earth Studio Project:** `{esp_clip}`"
                + (f" *(or drag-and-drop `{esb_clip}`)*" if manifest.export_esb_bundles and scene.active_kml_layers else ""),
                f"- **Active KML Layers:** "
                + (", ".join(f"`{lid}`" for lid in scene.active_kml_layers) if scene.active_kml_layers else "_None_")
                + (f" (combined: `{kml_bundle}`)" if scene.active_kml_layers else ""),
            ]
        )

        if scene.clean_plate_reveal:
            lines.append(
                f"- **Clean-Plate Border Reveal:** Render BOTH `{prefix}_clean_plate.esp` (`V2`) and `{prefix}.esp` (`V3`, with KML). "
                "Align frame 0 on both tracks, then keyframe `V3` Opacity `0% -> 100%` over `12–15` frames right on the border reveal word!"
            )

        if scene.track_points:
            tp_items = "; ".join(
                f"`{tp.name}` ({tp.lat:.5f}, {tp.lon:.5f}) -> *{tp.label_hint or 'Pin label'}*"
                for tp in scene.track_points
            )
            lines.append(f"- **3D Track Points (`V4` Fusion):** {tp_items}")

        if matched_assets:
            asset_items = ", ".join(f"`05_archival_media/{a.filename}` ({a.license_name})" for a in matched_assets)
            lines.append(f"- **Matched Archival Media (`V3`):** {asset_items}")
        elif scene.archival_queries:
            lines.append(f"- **Archival Search Queries:** {', '.join(repr(q) for q in scene.archival_queries)}")

        rn = scene.resolve_notes
        if rn.callout_text:
            lines.append(f"- **On-Screen Callouts:** {', '.join(f'`{c}`' for c in rn.callout_text)}")
        if rn.flags:
            lines.append(f"- **Country Flags / Icons:** {', '.join(rn.flags)}")
        if rn.effects:
            lines.append(f"- **Fusion / Resolve Effects:** {', '.join(rn.effects)}")
        if rn.archival_placement:
            lines.append(f"- **Archival Framing:** {rn.archival_placement}")
        if rn.transitions:
            lines.append(f"- **Transition:** {rn.transitions}")
        if rn.sfx_cues:
            lines.append(f"- **SFX Cues (`A2`/`A3`):** {', '.join(rn.sfx_cues)}")

        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "## Importing 3D Track Points into DaVinci Resolve Free",
            "",
            "1. When rendering a scene in Google Earth Studio, enable **3D Tracking Data -> JSON**.",
            "2. Run:",
            "   ```bash",
            "   geo-shorts resolve-track path/to/scene_tracking.json --out-dir 06_resolve_handoff/",
            "   ```",
            "3. Open the generated `*_fusion_tracks.setting` file in any text editor, select all (`Ctrl+A`), copy (`Ctrl+C`), "
            "click inside Resolve Free's **Fusion** node graph, and paste (`Ctrl+V`).",
            "4. Pipe any `Text+`, country flag PNG, or glowing circle into the matching `Track_<Name>` Transform node, then merge over `MediaIn1`.",
            "",
        ]
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path

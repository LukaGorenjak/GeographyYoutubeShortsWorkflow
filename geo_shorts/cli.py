"""Typer + Rich command-line interface for `geo-shorts`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from geo_shorts import __version__
from geo_shorts.esp.calibrate import calibrate_from_reference
from geo_shorts.esp.profile import EspProfile
from geo_shorts.esp.retime import (
    apply_scene_retimes,
    compute_durations_from_srt,
    load_timings_json,
)
from geo_shorts.esp.validator import validate_path
from geo_shorts.pipeline import build_episode, load_manifest
from geo_shorts.resolve.fusion_tracker import convert_ges_tracking_to_resolve
from geo_shorts.schema import EpisodeManifest

app = typer.Typer(
    name="geo-shorts",
    help="Deterministic Google Earth Studio (.esp/.esb) + KML + DaVinci Resolve Free builder for geography YouTube Shorts.",
    no_args_is_help=True,
)
console = Console()


@app.command("build")
def cmd_build(
    manifest: Path = typer.Argument(..., exists=True, readable=True, help="Path to episode.json manifest"),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Custom episode output directory"),
    cache_dir: Optional[Path] = typer.Option(None, "--cache-dir", help="Local GIS/media cache directory"),
    profile: Optional[Path] = typer.Option(None, "--profile", help="Optional calibrated .esp profile JSON"),
    offline: bool = typer.Option(False, "--offline", help="Skip live network fetches and use cache/fallbacks only"),
    skip_media: bool = typer.Option(False, "--skip-media", help="Skip Wikimedia Commons archival downloads"),
) -> None:
    """Compile an `episode.json` manifest into .esp/.esb, .kml, preview_map.html, archival media, and Resolve handoff."""
    summary = build_episode(
        manifest_path=manifest,
        out_root=out_dir,
        cache_root=cache_dir,
        profile_path=profile,
        offline=offline,
        skip_media=skip_media,
    )

    table = Table(title=f"Built Episode: {summary.title} ({summary.slug})", show_header=True)
    table.add_column("Artifact", style="cyan")
    table.add_column("Details", style="green")
    table.add_row("Episode Folder", str(summary.episode_dir))
    table.add_row("Modular Scenes", str(summary.scene_count))
    table.add_row(
        "Earth Studio Projects",
        f"{summary.esp_count} .esp (+{summary.clean_plate_count} clean plate, {summary.esb_count} .esb bundles)",
    )
    table.add_row("KML Layers", f"{summary.kml_layer_count} geometry-only layers")
    table.add_row("Archival Media", f"{summary.archival_count} downloaded commercial-safe file(s)")
    table.add_row("2D Verification Map", str(summary.preview_map_path))
    table.add_row("Resolve Edit Sheet", str(summary.edit_sheet_path))
    console.print(table)

    src_table = Table(title="GIS / KML Layer Sources")
    src_table.add_column("Layer ID", style="magenta")
    src_table.add_column("Resolved Via", style="yellow")
    for lid, src in summary.layer_sources.items():
        src_table.add_row(lid, src)
    console.print(src_table)


@app.command("validate")
def cmd_validate(
    target: Path = typer.Argument(..., exists=True, help="Path to episode.json, .esp, .kml, or episode folder"),
    profile: Optional[Path] = typer.Option(None, "--profile", help="Optional calibrated .esp profile JSON"),
) -> None:
    """Validate episode.json, compiled .esp files, and .kml overlays against schema and sanity bounds."""
    prof = EspProfile.load(profile)
    reports = validate_path(target, profile=prof)

    table = Table(title=f"Validation Report: {target}")
    table.add_column("Target", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Summary")

    failed = 0
    for rep in reports:
        if rep.ok:
            status = "[green]PASS[/green]"
            msg = "; ".join(rep.checks_passed)
            if rep.warnings:
                msg += f" [yellow](warnings: {len(rep.warnings)})[/yellow]"
        else:
            failed += 1
            status = "[red]FAIL[/red]"
            msg = "; ".join(rep.errors)
        table.add_row(Path(rep.target).name, status, msg)

    console.print(table)
    for rep in reports:
        for w in rep.warnings:
            console.print(f"[yellow]WARN[/yellow] {Path(rep.target).name}: {w}")

    if failed:
        raise typer.Exit(code=1)


@app.command("calibrate")
def cmd_calibrate(
    reference_esp: Path = typer.Argument(
        ...,
        exists=True,
        readable=True,
        help="Reference .esp exported directly from Google Earth Studio",
    ),
    profile_out: Optional[Path] = typer.Option(
        None,
        "--profile-out",
        help="Destination path for calibrated profile JSON (default: ./.geo_shorts_profile.json)",
    ),
) -> None:
    """Inspect a live Google Earth Studio reference `.esp` and auto-calibrate schema profile ranges & layout."""
    res = calibrate_from_reference(reference_esp, profile_out_path=profile_out)
    console.print(
        Panel(
            f"[green]Calibrated .esp profile saved to:[/green] {res.profile_path}\n"
            f"modelVersion: {res.profile.model_version} | "
            f"environment_style: {res.profile.environment_style} | "
            f"track_points_location: {res.profile.track_points_location}\n"
            f"Detected KML refs: {res.detected_kmls} | Detected Track Points: {res.detected_track_points}",
            title="geo-shorts calibrate",
        )
    )
    if res.changes:
        for ch in res.changes:
            console.print(f"  [yellow]Updated[/yellow] {ch}")
    else:
        console.print("[green]Profile already matched defaults (0 field overrides needed).[/green]")


@app.command("retime")
def cmd_retime(
    manifest: Path = typer.Argument(..., exists=True, readable=True, help="Path to episode.json manifest"),
    srt: Optional[Path] = typer.Option(None, "--srt", exists=True, readable=True, help="Voiceover .srt file"),
    timings: Optional[Path] = typer.Option(
        None, "--timings", exists=True, readable=True, help="JSON mapping scene_id -> duration_sec"
    ),
    out_manifest: Optional[Path] = typer.Option(
        None, "--out-manifest", help="Write retimed manifest to this path (default: updates manifest in place if --in-place)"
    ),
    in_place: bool = typer.Option(False, "--in-place", help="Overwrite input episode.json directly"),
    rebuild: bool = typer.Option(True, "--rebuild/--no-rebuild", help="Recompile .esp/.kml/edit sheet after retiming"),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Custom output directory when rebuilding"),
    offline: bool = typer.Option(True, "--offline/--online", help="Use cached GIS/media during retime rebuild"),
    profile: Optional[Path] = typer.Option(None, "--profile", help="Optional calibrated .esp profile JSON"),
) -> None:
    """Recalculate scene durations from a recorded voiceover `.srt` or `timings.json` and recompile cleanly."""
    if (srt is None) == (timings is None):
        console.print("[red]Error:[/red] Provide exactly one of --srt or --timings.")
        raise typer.Exit(code=2)

    loaded = load_manifest(manifest)
    if srt is not None:
        new_durations = compute_durations_from_srt(loaded, srt)
    else:
        assert timings is not None
        new_durations = load_timings_json(timings)

    retimed, changes = apply_scene_retimes(loaded, new_durations)
    if out_manifest is not None:
        dest = out_manifest
    elif in_place:
        dest = manifest
    else:
        dest = manifest.with_name(f"{manifest.stem}_retimed.json")

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(retimed.model_dump_json(indent=2) + "\n", encoding="utf-8")

    tbl = Table(title=f"Retimed Scenes -> {dest.name} (Total: {retimed.total_duration_sec:.2f}s)")
    tbl.add_column("Scene ID", style="cyan")
    tbl.add_column("Old (s)", justify="right")
    tbl.add_column("New (s)", justify="right", style="green")
    if changes:
        for sid, old_s, new_s in changes:
            tbl.add_row(sid, f"{old_s:.2f}", f"{new_s:.2f}")
    else:
        tbl.add_row("(unchanged)", "-", "-")
    console.print(tbl)

    if rebuild:
        summary = build_episode(
            manifest_path=dest,
            out_root=out_dir or (manifest.parent if manifest.parent.name == retimed.slug else None),
            profile_path=profile,
            offline=offline,
            skip_media=offline,
        )
        console.print(f"[green]Recompiled {summary.esp_count} .esp files in {summary.episode_dir}[/green]")


@app.command("resolve-track")
def cmd_resolve_track(
    ges_tracking_json: Path = typer.Argument(
        ..., exists=True, readable=True, help="Google Earth Studio 3D Tracking Data (.json)"
    ),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Output folder for Fusion files"),
    frame_offset: int = typer.Option(0, "--frame-offset", help="Optional Fusion start frame offset (default 0)"),
) -> None:
    """Convert Google Earth Studio 3D Tracking Data JSON into DaVinci Resolve Free Fusion `.setting` & `.lua` nodes."""
    res = convert_ges_tracking_to_resolve(
        tracking_json_path=ges_tracking_json,
        out_dir=out_dir,
        frame_offset=frame_offset,
    )
    console.print(
        Panel(
            f"[green]Converted {len(res['track_points'])} Track Point(s) across {res['frame_count']} frames "
            f"({res['width']}x{res['height']} @ {res['fps']}fps)[/green]\n"
            f"Points: {', '.join(res['track_points'])}\n\n"
            f"• Fusion Macro (.setting, copy-paste into Fusion): {res['setting_path']}\n"
            f"• Fusion Lua Script (Console -> Lua):              {res['lua_path']}\n"
            f"• 2D Verification CSV:                             {res['csv_path']}",
            title="geo-shorts resolve-track",
        )
    )


@app.command("schema")
def cmd_schema(
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Optional path to write JSON Schema"),
) -> None:
    """Export the exact Pydantic v2 JSON Schema for `episode.json`."""
    schema_json = json.dumps(EpisodeManifest.model_json_schema(), indent=2) + "\n"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(schema_json, encoding="utf-8")
        console.print(f"[green]Wrote schema to {out}[/green]")
    else:
        console.print(schema_json)


@app.command("version")
def cmd_version() -> None:
    """Print geo-shorts version."""
    console.print(f"geo-shorts {__version__}")


if __name__ == "__main__":
    app()

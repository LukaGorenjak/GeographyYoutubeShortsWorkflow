"""Validators for `episode.json` manifests, compiled `.esp` files, and `.kml` overlays."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from geo_shorts.esp.profile import EspProfile
from geo_shorts.schema import EpisodeManifest


@dataclass
class ValidationReport:
    """Structured validation report for CLI and automated testing."""

    target: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks_passed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _find_attr_recursive(attrs: list[dict[str, Any]], attr_type: str) -> dict[str, Any] | None:
    for item in attrs:
        if item.get("type") == attr_type:
            return item
        children = item.get("attributes")
        if isinstance(children, list):
            found = _find_attr_recursive(children, attr_type)
            if found is not None:
                return found
    return None


def validate_manifest_file(path: Path) -> ValidationReport:
    """Validate an `episode.json` manifest against strict Pydantic schema & domain checks."""
    report = ValidationReport(target=str(path))
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        manifest = EpisodeManifest.model_validate(raw)
        report.checks_passed.append("Schema & cross-reference validation passed")
    except Exception as exc:
        report.errors.append(f"Manifest schema error: {exc}")
        return report

    total_sec = manifest.total_duration_sec
    if total_sec < 25.0:
        report.warnings.append(f"Short total duration ({total_sec:.1f}s); Shorts sweet spot is 42–60s.")
    elif total_sec > 75.0:
        report.warnings.append(f"Long total duration ({total_sec:.1f}s); typical high-retention Shorts run 45–60s.")
    else:
        report.checks_passed.append(f"Total duration {total_sec:.1f}s within Shorts target window")

    if manifest.width > manifest.height:
        report.warnings.append(f"Canvas {manifest.width}x{manifest.height} is horizontal (expected 9:16 vertical).")
    else:
        report.checks_passed.append(f"Vertical 9:16 canvas {manifest.width}x{manifest.height} @ {manifest.fps}fps")

    for scene in manifest.scenes:
        if scene.clean_plate_reveal and not scene.active_kml_layers:
            report.warnings.append(
                f"Scene '{scene.id}' has clean_plate_reveal=true but zero active_kml_layers."
            )
    return report


def validate_esp_file(path: Path, profile: EspProfile | None = None) -> ValidationReport:
    """Validate a compiled Google Earth Studio `.esp` file."""
    report = ValidationReport(target=str(path))
    prof = profile or EspProfile()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        report.errors.append(f"Invalid JSON: {exc}")
        return report

    for req_key in ("modelVersion", "settings", "scenes", "playbackManager"):
        if req_key not in data:
            report.errors.append(f"Missing top-level key '{req_key}'")
    if report.errors:
        return report

    settings = data["settings"]
    dims = settings.get("dimensions", {})
    w, h = dims.get("width", 0), dims.get("height", 0)
    if w < 100 or h < 100:
        report.errors.append(f"Invalid dimensions: {w}x{h}")
    duration = settings.get("duration", 0)
    if duration <= 0:
        report.errors.append(f"Invalid duration: {duration}")

    scenes = data.get("scenes", [])
    if not scenes:
        report.errors.append("scenes[] is empty")
        return report

    scene0 = scenes[0]
    attrs = scene0.get("attributes", [])
    if not isinstance(attrs, list):
        report.errors.append("scenes[0].attributes must be a list")
        return report

    required_tracks = ["longitude", "latitude", "altitude", "rotationX", "rotationY"]
    for track_name in required_tracks:
        attr = _find_attr_recursive(attrs, track_name)
        if attr is None:
            report.errors.append(f"Missing required camera attribute '{track_name}'")
            continue
        kfs = attr.get("keyframes", [])
        if not kfs:
            report.errors.append(f"Attribute '{track_name}' has no keyframes")
            continue

        prev_t = -1.0
        val_meta = attr.get("value", {})
        vmin = val_meta.get("minValueRange")
        vmax = val_meta.get("maxValueRange")

        for i, kf in enumerate(kfs):
            tm = kf.get("time")
            val = kf.get("value")
            if tm is None or val is None:
                report.errors.append(f"{track_name} keyframe #{i} missing 'time' or 'value'")
                continue
            if not (0.0 <= tm <= 1.000001):
                report.errors.append(f"{track_name} keyframe #{i} time={tm} out of [0, 1]")
            if tm < prev_t:
                report.errors.append(f"{track_name} keyframes not monotonic at #{i} ({tm} < {prev_t})")
            prev_t = tm
            if not (-0.001 <= val <= 1.001):
                report.errors.append(f"{track_name} keyframe #{i} relative value={val} out of [0, 1]")

            # Decode and verify physical sanity bounds
            if vmin is not None and vmax is not None:
                real_val = vmin + val * (vmax - vmin)
            elif track_name == "longitude":
                real_val = prof.decode_lon(val)
            elif track_name == "latitude":
                real_val = prof.decode_lat(val)
            elif track_name == "altitude":
                real_val = prof.decode_alt(val)
            elif track_name == "rotationX":
                real_val = prof.decode_rot_x(val)
            elif track_name == "rotationY":
                real_val = prof.decode_rot_y(val)
            else:
                real_val = val

            if track_name == "longitude" and not (-180.01 <= real_val <= 180.01):
                report.errors.append(f"Decoded longitude {real_val} out of [-180, 180]")
            elif track_name == "latitude" and not (-90.01 <= real_val <= 90.01):
                report.errors.append(f"Decoded latitude {real_val} out of [-90, 90]")
            elif track_name == "altitude" and not (-501.0 <= real_val <= 65_117_500.0):
                report.errors.append(f"Decoded altitude {real_val}m out of GES bounds")
            elif track_name == "rotationY" and not (-0.01 <= real_val <= 180.01):
                report.errors.append(f"Decoded tilt {real_val} deg out of [0, 180]")

    # Validate trackPoints if present
    tps = (
        scene0.get("trackPoints")
        or scene0.get("cameraExport", {}).get("trackPoints")
        or data.get("trackPoints")
        or []
    )
    for idx, tp in enumerate(tps):
        if not tp.get("name"):
            report.errors.append(f"trackPoints[{idx}] missing name")
        pos_attrs = tp.get("coordinate", {}).get("position", {}).get("attributes", [])
        if len(pos_attrs) < 3:
            report.errors.append(f"trackPoints[{idx}] missing longitude/latitude/altitude attributes")

    if not report.errors:
        report.checks_passed.append(
            f"Valid .esp ({w}x{h} @ {settings.get('frameRate')}fps, duration={duration}f, "
            f"{len(tps)} track points)"
        )
    return report


def validate_kml_file(path: Path) -> ValidationReport:
    """Validate a compiled `.kml` overlay (XML syntax, geometry-only, coordinate sanity)."""
    report = ValidationReport(target=str(path))
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:
        report.errors.append(f"Invalid XML: {exc}")
        return report

    ns_stripped = lambda tag: tag.split("}")[-1] if "}" in tag else tag
    if ns_stripped(root.tag) != "kml":
        report.errors.append(f"Root tag is '{root.tag}', expected 'kml'")

    points = [el for el in root.iter() if ns_stripped(el.tag) == "Point"]
    if points:
        report.warnings.append(
            f"Found {len(points)} <Point> element(s); geometry-only KML rule discourages Google Earth pins."
        )

    coord_nodes = [el for el in root.iter() if ns_stripped(el.tag) == "coordinates"]
    if not coord_nodes:
        report.errors.append("KML contains zero <coordinates> geometries")
        return report

    total_vertices = 0
    for cnode in coord_nodes:
        raw_text = (cnode.text or "").strip()
        if not raw_text:
            report.errors.append("Empty <coordinates> block")
            continue
        for token in raw_text.split():
            parts = token.split(",")
            if len(parts) < 2:
                report.errors.append(f"Malformed coordinate tuple: {token!r}")
                continue
            try:
                lon, lat = float(parts[0]), float(parts[1])
            except ValueError:
                report.errors.append(f"Non-numeric coordinate tuple: {token!r}")
                continue
            if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                report.errors.append(f"Coordinate out of bounds: lon={lon}, lat={lat}")
            total_vertices += 1

    if not report.errors:
        report.checks_passed.append(
            f"Valid geometry-only KML ({len(coord_nodes)} geometries, {total_vertices} vertices)"
        )
    return report


def validate_path(target: Path, profile: EspProfile | None = None) -> list[ValidationReport]:
    """Validate a single file (`episode.json`, `.esp`, `.kml`) or an entire compiled episode directory."""
    reports: list[ValidationReport] = []
    if target.is_file():
        suf = target.suffix.lower()
        if suf == ".json":
            reports.append(validate_manifest_file(target))
        elif suf == ".esp":
            reports.append(validate_esp_file(target, profile=profile))
        elif suf == ".kml":
            reports.append(validate_kml_file(target))
        else:
            rep = ValidationReport(target=str(target))
            rep.errors.append(f"Unsupported file extension '{suf}' (expected .json, .esp, or .kml)")
            reports.append(rep)
        return reports

    if target.is_dir():
        for json_file in sorted(target.rglob("episode.json")):
            reports.append(validate_manifest_file(json_file))
        for esp_file in sorted(target.rglob("*.esp")):
            reports.append(validate_esp_file(esp_file, profile=profile))
        for kml_file in sorted(target.rglob("*.kml")):
            reports.append(validate_kml_file(kml_file))
        if not reports:
            rep = ValidationReport(target=str(target))
            rep.errors.append("No episode.json, .esp, or .kml files found in directory")
            reports.append(rep)
        return reports

    rep = ValidationReport(target=str(target))
    rep.errors.append("Path does not exist")
    return [rep]

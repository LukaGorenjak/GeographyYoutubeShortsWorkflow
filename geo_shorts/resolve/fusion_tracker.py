"""Convert Google Earth Studio 3D Tracking Data JSON -> DaVinci Resolve Free Fusion nodes."""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from geo_shorts.geo_math import llh_to_ecef

SAFE_NODE_RE = re.compile(r"[^a-zA-Z0-9_]+")


@dataclass(frozen=True)
class ProjectedSample:
    frame: int
    x_fu: float  # Fusion normalized X [0..1], left -> right
    y_fu: float  # Fusion normalized Y [0..1], bottom -> top
    x_px: float  # Image pixel X [0..W], left -> right
    y_px: float  # Image pixel Y [0..H], top -> bottom
    in_frame: bool


@dataclass
class TrackSeries:
    name: str
    node_name: str
    samples: list[ProjectedSample]


def _safe_fusion_name(raw: str) -> str:
    cleaned = SAFE_NODE_RE.sub("_", raw.strip()).strip("_")
    if not cleaned:
        cleaned = "Point"
    if cleaned[0].isdigit():
        cleaned = f"P_{cleaned}"
    return f"Track_{cleaned}"


def _rot_matrix_ges(rx_deg: float, ry_deg: float, rz_deg: float) -> list[list[float]]:
    """Compute 3x3 world-to-camera rotation matrix matching Google Earth Studio JSON export (`Rx * Ry * Rz`)^T."""
    rx = math.radians(rx_deg)
    ry = math.radians(ry_deg)
    rz = math.radians(rz_deg)

    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    # Rx * Ry * Rz
    m00 = cy * cz
    m01 = -cy * sz
    m02 = sy

    m10 = cx * sz + sx * sy * cz
    m11 = cx * cz - sx * sy * sz
    m12 = -sx * cy

    m20 = sx * sz - cx * sy * cz
    m21 = sx * cz + cx * sy * sz
    m22 = cx * cy

    # Transpose -> world-to-camera rotation
    return [
        [m00, m10, m20],
        [m01, m11, m21],
        [m02, m12, m22],
    ]


def _project_point_3d_to_2d(
    cam_pos: tuple[float, float, float],
    cam_rot_deg: tuple[float, float, float],
    fov_v_deg: float,
    width: int,
    height: int,
    pt_3d: tuple[float, float, float],
) -> tuple[float, float, bool]:
    """Project a 3D world point (ECEF or local) through a GES camera frame into pixel `(x_px, y_px, in_front)`."""
    r = _rot_matrix_ges(*cam_rot_deg)
    dx = pt_3d[0] - cam_pos[0]
    dy = pt_3d[1] - cam_pos[1]
    dz = pt_3d[2] - cam_pos[2]

    xc = r[0][0] * dx + r[0][1] * dy + r[0][2] * dz
    yc = r[1][0] * dx + r[1][1] * dy + r[1][2] * dz
    zc = r[2][0] * dx + r[2][1] * dy + r[2][2] * dz

    # In GES camera coordinates, forward view can align with +Z (LARD) or -Z (OpenGL); handle magnitude safely
    if abs(zc) < 1e-6:
        return (width * 0.5, height * 0.5, False)

    fy = height / (2.0 * math.tan(math.radians(fov_v_deg / 2.0)))
    fx = fy  # Square pixels
    cx = width * 0.5
    cy = height * 0.5

    if zc > 0:
        x_px = fx * (xc / zc) + cx
        y_px = fy * (yc / zc) + cy
        in_front = True
    else:
        # Handle OpenGL-style negative-Z camera convention if encountered
        x_px = fx * (xc / (-zc)) + cx
        y_px = cy - fy * (yc / (-zc))
        in_front = False

    in_frame = in_front and (-0.25 * width <= x_px <= 1.25 * width) and (-0.25 * height <= y_px <= 1.25 * height)
    return (x_px, y_px, in_frame)


def _extract_track_point_3d(tp: dict[str, Any]) -> tuple[float, float, float] | None:
    pos = tp.get("position")
    if isinstance(pos, dict) and all(k in pos for k in ("x", "y", "z")):
        return (float(pos["x"]), float(pos["y"]), float(pos["z"]))
    coord = tp.get("coordinate", {})
    if all(k in coord for k in ("latitude", "longitude")):
        return llh_to_ecef(
            float(coord["latitude"]),
            float(coord["longitude"]),
            float(coord.get("altitude", 0.0)),
        )
    attrs = coord.get("position", {}).get("attributes", [])
    if len(attrs) >= 3:
        lon_v = attrs[0].get("value", {})
        lat_v = attrs[1].get("value", {})
        alt_v = attrs[2].get("value", {})
        lon = float(lon_v.get("minValueRange", -180.0)) + float(lon_v.get("relative", 0.5)) * (
            float(lon_v.get("maxValueRange", 180.0)) - float(lon_v.get("minValueRange", -180.0))
        )
        lat = float(lat_v.get("minValueRange", -90.0)) + float(lat_v.get("relative", 0.5)) * (
            float(lat_v.get("maxValueRange", 90.0)) - float(lat_v.get("minValueRange", -90.0))
        )
        alt = float(alt_v.get("minValueRange", -500.0)) + float(alt_v.get("relative", 0.0)) * (
            float(alt_v.get("maxValueRange", 65_117_481.0)) - float(alt_v.get("minValueRange", -500.0))
        )
        return llh_to_ecef(lat, lon, alt)
    return None


def parse_ges_tracking_json(tracking_json_path: Path, frame_offset: int = 0) -> tuple[int, int, float, list[TrackSeries]]:
    """Parse Google Earth Studio exported `3D Tracking Data (JSON)` into Fusion-normalized 2D track series.

    Supports both:
    - Direct 2D screen-space per-frame arrays (`trackPoints[].frames[]` with `x`, `y` or `screenPosition`), and
    - Standard GES 3D Tracking Data (`cameraFrames[]` + `trackPoints[].position` / `.coordinate`) projected
      through each frame's camera intrinsics & extrinsics.
    """
    data = json.loads(tracking_json_path.read_text(encoding="utf-8"))
    width = int(data.get("width", 1080))
    height = int(data.get("height", 1920))
    fps = float(data.get("frameRate", 30.0))

    raw_tps = data.get("trackPoints", [])
    if not raw_tps:
        raise ValueError(f"No 'trackPoints' array found in {tracking_json_path}")

    camera_frames = data.get("cameraFrames", [])
    used_names: set[str] = set()
    series_list: list[TrackSeries] = []

    for tp_idx, tp in enumerate(raw_tps):
        tp_name = str(tp.get("name") or f"TrackPoint_{tp_idx + 1}")
        base_node = _safe_fusion_name(tp_name)
        node_name = base_node
        suffix = 2
        while node_name in used_names:
            node_name = f"{base_node}_{suffix}"
            suffix += 1
        used_names.add(node_name)

        samples: list[ProjectedSample] = []

        # Path A: Pre-projected 2D screen coordinates directly attached to trackPoint
        direct_frames = tp.get("frames") or tp.get("screenFrames") or tp.get("points2d")
        if isinstance(direct_frames, list) and direct_frames:
            for f_idx, fr in enumerate(direct_frames):
                frame_num = int(fr.get("frame", f_idx)) + frame_offset
                if "screenPosition" in fr and isinstance(fr["screenPosition"], dict):
                    x_val = float(fr["screenPosition"]["x"])
                    y_val = float(fr["screenPosition"]["y"])
                else:
                    x_val = float(fr["x"])
                    y_val = float(fr["y"])

                # Auto-detect normalized [0..1] vs pixel coordinates
                if 0.0 <= abs(x_val) <= 1.5 and 0.0 <= abs(y_val) <= 1.5 and fr.get("normalized", False):
                    x_px = x_val * width
                    y_px = y_val * height
                else:
                    x_px = x_val
                    y_px = y_val

                x_fu = x_px / float(width)
                y_fu = 1.0 - (y_px / float(height))
                in_frame = bool(fr.get("visible", (0.0 <= x_fu <= 1.0 and 0.0 <= y_fu <= 1.0)))
                samples.append(ProjectedSample(frame_num, x_fu, y_fu, x_px, y_px, in_frame))
        else:
            # Path B: Standard GES 3D Tracking Data JSON -> project 3D point through cameraFrames
            if not camera_frames:
                raise ValueError(
                    f"Track point '{tp_name}' has no 2D frames and JSON contains no 'cameraFrames'"
                )
            pt_3d = _extract_track_point_3d(tp)
            if pt_3d is None:
                raise ValueError(f"Track point '{tp_name}' lacks 3D position or coordinate")

            for f_idx, cf in enumerate(camera_frames):
                frame_num = f_idx + frame_offset
                cpos = cf.get("position")
                if isinstance(cpos, dict) and all(k in cpos for k in ("x", "y", "z")):
                    cam_xyz = (float(cpos["x"]), float(cpos["y"]), float(cpos["z"]))
                else:
                    cc = cf["coordinate"]
                    cam_xyz = llh_to_ecef(
                        float(cc["latitude"]), float(cc["longitude"]), float(cc.get("altitude", 0.0))
                    )
                crot = cf["rotation"]
                cam_rot = (float(crot["x"]), float(crot["y"]), float(crot["z"]))
                fov_v = float(cf.get("fovVertical", data.get("fovVertical", 30.0)))

                x_px, y_px, in_frame = _project_point_3d_to_2d(
                    cam_xyz, cam_rot, fov_v, width, height, pt_3d
                )
                x_fu = x_px / float(width)
                y_fu = 1.0 - (y_px / float(height))
                samples.append(ProjectedSample(frame_num, x_fu, y_fu, x_px, y_px, in_frame))

        series_list.append(TrackSeries(name=tp_name, node_name=node_name, samples=samples))

    return width, height, fps, series_list


def generate_fusion_setting(
    series_list: list[TrackSeries],
    source_name: str = "GES_Tracks",
) -> str:
    """Render a copy-pasteable DaVinci Resolve Free Fusion `.setting` Lua table.

    Each Track Point creates an animated `Transform` node driven by an `XYPath` + two `BezierSpline`s
    (`X` and `Y`). Paste directly into Resolve Free's Fusion node graph (`Ctrl+V`) and attach any
    Text+, flag PNG, or archival cutout to the `Transform` input!
    """
    lines: list[str] = [
        "{",
        "\tTools = ordered() {",
    ]

    for idx, series in enumerate(series_list):
        node = series.node_name
        xypath = f"{node}_XYPath"
        spline_x = f"{node}_X"
        spline_y = f"{node}_Y"
        pos_x = 180 + idx * 220
        pos_y = 100

        lines.extend(
            [
                f"\t\t{node} = Transform {{",
                "\t\t\tNameSet = true,",
                "\t\t\tInputs = {",
                "\t\t\t\tCenter = Input {",
                f'\t\t\t\t\tSourceOp = "{xypath}",',
                '\t\t\t\t\tSource = "Value",',
                "\t\t\t\t},",
                "\t\t\t},",
                f"\t\t\tViewInfo = OperatorInfo {{ Pos = {{ {pos_x}, {pos_y} }} }},",
                "\t\t},",
                f"\t\t{xypath} = XYPath {{",
                "\t\t\tShowKeyPoints = false,",
                '\t\t\tDrawMode = "ModifyOnly",',
                "\t\t\tInputs = {",
                "\t\t\t\tX = Input {",
                f'\t\t\t\t\tSourceOp = "{spline_x}",',
                '\t\t\t\t\tSource = "Value",',
                "\t\t\t\t},",
                "\t\t\t\tY = Input {",
                f'\t\t\t\t\tSourceOp = "{spline_y}",',
                '\t\t\t\t\tSource = "Value",',
                "\t\t\t\t},",
                "\t\t\t},",
                "\t\t},",
                f"\t\t{spline_x} = BezierSpline {{",
                "\t\t\tSplineColor = { Red = 255, Green = 64, Blue = 64 },",
                "\t\t\tNameSet = true,",
                "\t\t\tKeyFrames = {",
            ]
        )
        for s in series.samples:
            lines.append(f"\t\t\t\t[{s.frame}] = {{ {s.x_fu:.6f}, Flags = {{ Linear = true }} }},")
        lines.extend(
            [
                "\t\t\t},",
                "\t\t},",
                f"\t\t{spline_y} = BezierSpline {{",
                "\t\t\tSplineColor = { Red = 64, Green = 220, Blue = 120 },",
                "\t\t\tNameSet = true,",
                "\t\t\tKeyFrames = {",
            ]
        )
        for s in series.samples:
            lines.append(f"\t\t\t\t[{s.frame}] = {{ {s.y_fu:.6f}, Flags = {{ Linear = true }} }},")
        lines.extend(
            [
                "\t\t\t},",
                "\t\t},",
            ]
        )

    underlay_w = max(260, len(series_list) * 220 + 80)
    safe_group = SAFE_NODE_RE.sub("_", source_name).strip("_") or "GES_Tracks"
    lines.extend(
        [
            f"\t\tUnderlay_{safe_group} = Underlay {{",
            "\t\t\tNameSet = true,",
            "\t\t\tViewInfo = UnderlayInfo {",
            f"\t\t\t\tPos = {{ {180 + max(0, (len(series_list) - 1) * 110)}, 100 }},",
            f"\t\t\t\tSize = {{ {underlay_w}, 150 }},",
            "\t\t\t},",
            "\t\t\tColors = { TileColor = { R = 0.14, G = 0.38, B = 0.62 }, },",
            "\t\t},",
            "\t},",
            "}",
        ]
    )
    return "\n".join(lines) + "\n"


def generate_fusion_lua_script(series_list: list[TrackSeries], source_name: str = "GES_Tracks") -> str:
    """Generate a Fusion Lua script runnable inside DaVinci Resolve Free (`Workspace > Console > Lua`)."""
    lines = [
        f"-- Auto-generated by geo-shorts from {source_name}",
        "-- Run inside DaVinci Resolve Free: Fusion Page -> Workspace -> Console -> Lua",
        "local comp = fu:GetCurrentComp()",
        "assert(comp, 'Open a Fusion composition in DaVinci Resolve first.')",
        "comp:Lock()",
        "comp:StartUndo('Import geo-shorts GES Track Points')",
        "",
    ]
    for idx, series in enumerate(series_list):
        var = f"xf_{idx}"
        lines.extend(
            [
                f"local {var} = comp:AddTool('Transform', {idx * 3}, 1)",
                f"{var}:SetAttrs({{ TOOLS_Name = '{series.node_name}' }})",
                f"{var}.Center = comp:XYPath()",
            ]
        )
        for s in series.samples:
            lines.append(f"{var}.Center[{s.frame}] = {{ {s.x_fu:.6f}, {s.y_fu:.6f} }}")
        lines.append("")

    lines.extend(
        [
            "comp:EndUndo(true)",
            "comp:Unlock()",
            f"print('geo-shorts: imported {len(series_list)} tracked Transform node(s).')",
        ]
    )
    return "\n".join(lines) + "\n"


def convert_ges_tracking_to_resolve(
    tracking_json_path: Path,
    out_dir: Path | None = None,
    frame_offset: int = 0,
) -> dict[str, Any]:
    """Convert GES 3D Tracking JSON into Resolve Free `.setting`, `.lua`, and `.csv` verification table."""
    width, height, fps, series_list = parse_ges_tracking_json(
        tracking_json_path, frame_offset=frame_offset
    )
    target_dir = out_dir or tracking_json_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = tracking_json_path.stem

    setting_path = target_dir / f"{stem}_fusion_tracks.setting"
    lua_path = target_dir / f"{stem}_import_tracks.lua"
    csv_path = target_dir / f"{stem}_tracks_2d.csv"

    setting_path.write_text(generate_fusion_setting(series_list, source_name=stem), encoding="utf-8")
    lua_path.write_text(generate_fusion_lua_script(series_list, source_name=stem), encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["frame", "track_point", "node_name", "x_fusion", "y_fusion", "x_px", "y_px", "in_frame"])
        for series in series_list:
            for s in series.samples:
                writer.writerow(
                    [
                        s.frame,
                        series.name,
                        series.node_name,
                        f"{s.x_fu:.6f}",
                        f"{s.y_fu:.6f}",
                        f"{s.x_px:.2f}",
                        f"{s.y_px:.2f}",
                        int(s.in_frame),
                    ]
                )

    return {
        "width": width,
        "height": height,
        "fps": fps,
        "track_points": [s.name for s in series_list],
        "frame_count": len(series_list[0].samples) if series_list else 0,
        "setting_path": setting_path,
        "lua_path": lua_path,
        "csv_path": csv_path,
    }

"""Mathematically exact procedural geometry generators for KML layers."""

from __future__ import annotations

import math

from geo_shorts.geo_math import destination_point, initial_bearing_deg, interpolate_geodesic
from geo_shorts.kml.gis_fetch import ResolvedGeometry, chaikin_smooth
from geo_shorts.schema import ProceduralGeometrySpec


def _resample_line(coords: list[tuple[float, float]], n_points: int) -> list[tuple[float, float]]:
    if len(coords) < 2 or n_points <= len(coords):
        return list(coords)
    out: list[tuple[float, float]] = []
    segs = len(coords) - 1
    for i in range(n_points):
        u = i / float(n_points - 1)
        pos = u * segs
        seg_idx = min(segs - 1, int(math.floor(pos)))
        local_t = pos - seg_idx
        p0, p1 = coords[seg_idx], coords[seg_idx + 1]
        out.append(interpolate_geodesic(p0[0], p0[1], p1[0], p1[1], local_t))
    return out


def _align_eastbound(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Order a predominantly east-west polyline from west to east for gap polygon stitching."""
    if len(coords) >= 2 and coords[0][1] > coords[-1][1]:
        return list(reversed(coords))
    return list(coords)


def generate_procedural_layer(
    layer_id: str,
    name: str,
    spec: ProceduralGeometrySpec,
    resolved_layers: dict[str, ResolvedGeometry] | None = None,
) -> ResolvedGeometry:
    """Build exact procedural lines or polygons for a `ProceduralGeometrySpec`."""
    kind = spec.kind
    lines: list[list[tuple[float, float]]] = []
    polys: list[list[tuple[float, float]]] = []

    if kind == "parallel":
        assert spec.lat is not None and spec.lon_min is not None and spec.lon_max is not None
        pts = [
            (spec.lat, spec.lon_min + (spec.lon_max - spec.lon_min) * (i / float(spec.sample_points - 1)))
            for i in range(spec.sample_points)
        ]
        lines.append(pts)

    elif kind == "meridian":
        assert spec.lon is not None and spec.lat_min is not None and spec.lat_max is not None
        pts = [
            (spec.lat_min + (spec.lat_max - spec.lat_min) * (i / float(spec.sample_points - 1)), spec.lon)
            for i in range(spec.sample_points)
        ]
        lines.append(pts)

    elif kind == "polyline":
        pts = _resample_line(spec.coords, spec.sample_points) if len(spec.coords) == 2 else list(spec.coords)
        if spec.smooth_iterations > 0:
            pts = chaikin_smooth(pts, iterations=spec.smooth_iterations, closed=False)
        lines.append(pts)

    elif kind == "polygon":
        pts = list(spec.coords)
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        if spec.smooth_iterations > 0:
            pts = chaikin_smooth(pts, iterations=spec.smooth_iterations, closed=True)
        polys.append(pts)

    elif kind == "focus_ring":
        assert spec.lat is not None and spec.lon is not None and spec.radius_m is not None
        n_pts = max(36, spec.sample_points)
        for ring_idx in range(spec.rings):
            r_m = spec.radius_m * (spec.ring_step_ratio**ring_idx)
            ring: list[tuple[float, float]] = []
            for i in range(n_pts + 1):
                brng = (360.0 * i) / float(n_pts)
                ring.append(destination_point(spec.lat, spec.lon, brng, r_m))
            lines.append(ring)

    elif kind == "distance_callout_line":
        p0, p1 = spec.coords[0], spec.coords[1]
        main_line = _resample_line([p0, p1], max(8, spec.sample_points // 4))
        lines.append(main_line)
        if spec.tick_length_m > 0.0:
            brng = initial_bearing_deg(p0[0], p0[1], p1[0], p1[1])
            perp_l = (brng - 90.0) % 360.0
            perp_r = (brng + 90.0) % 360.0
            half_tick = spec.tick_length_m * 0.5
            for pt in (p0, p1):
                t_a = destination_point(pt[0], pt[1], perp_l, half_tick)
                t_b = destination_point(pt[0], pt[1], perp_r, half_tick)
                lines.append([t_a, t_b])

    elif kind == "gap_polygon":
        top_pts: list[tuple[float, float]] = []
        bot_pts: list[tuple[float, float]] = []
        if spec.top_layer_id and spec.bottom_layer_id:
            if not resolved_layers:
                raise ValueError(f"gap_polygon '{layer_id}' requires resolved_layers")
            if spec.top_layer_id not in resolved_layers or spec.bottom_layer_id not in resolved_layers:
                raise ValueError(
                    f"gap_polygon '{layer_id}' references unresolved layers "
                    f"({spec.top_layer_id}, {spec.bottom_layer_id})"
                )
            top_pts = resolved_layers[spec.top_layer_id].primary_polyline
            bot_pts = resolved_layers[spec.bottom_layer_id].primary_polyline
        else:
            top_pts = list(spec.top_coords)
            bot_pts = list(spec.bottom_coords)

        if len(top_pts) < 2 or len(bot_pts) < 2:
            raise ValueError(f"gap_polygon '{layer_id}' needs >=2 points on both top and bottom boundaries")

        top_ordered = _align_eastbound(top_pts)
        bot_ordered = _align_eastbound(bot_pts)

        # Clip both polylines to their overlapping longitude window so the shaded strip has crisp vertical ends
        lon_lo = max(min(p[1] for p in top_ordered), min(p[1] for p in bot_ordered))
        lon_hi = min(max(p[1] for p in top_ordered), max(p[1] for p in bot_ordered))
        if spec.lon_min is not None:
            lon_lo = max(lon_lo, spec.lon_min)
        if spec.lon_max is not None:
            lon_hi = min(lon_hi, spec.lon_max)

        def clip_lon_window(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
            if lon_hi <= lon_lo:
                return pts
            out: list[tuple[float, float]] = []
            for idx in range(len(pts) - 1):
                y0, x0 = pts[idx]
                y1, x1 = pts[idx + 1]
                dx = x1 - x0
                if abs(dx) < 1e-12:
                    if lon_lo - 1e-6 <= x0 <= lon_hi + 1e-6:
                        out.append((y0, x0))
                        out.append((y1, x1))
                    continue
                t0, t1 = (lon_lo - x0) / dx, (lon_hi - x0) / dx
                lo_t, hi_t = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
                if hi_t >= lo_t - 1e-9:
                    p_a = (y0 + (y1 - y0) * lo_t, x0 + dx * lo_t)
                    p_b = (y0 + (y1 - y0) * hi_t, x0 + dx * hi_t)
                    if not out or out[-1] != p_a:
                        out.append(p_a)
                    if p_b != out[-1]:
                        out.append(p_b)
            return out if len(out) >= 2 else pts

        top_clip = clip_lon_window(top_ordered)
        bot_clip = clip_lon_window(bot_ordered)
        ring = top_clip + list(reversed(bot_clip)) + [top_clip[0]]
        if spec.smooth_iterations > 0:
            ring = chaikin_smooth(ring, iterations=spec.smooth_iterations, closed=True)
        polys.append(ring)

    else:
        raise ValueError(f"Unsupported procedural geometry kind: {kind!r}")

    return ResolvedGeometry(
        layer_id=layer_id,
        name=name,
        lines=lines,
        polygons=polys,
        source_note=f"procedural:{kind}",
    )

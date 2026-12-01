"""Geodesic, 9:16 vertical camera framing, and WGS84 coordinate math."""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_008.8
WGS84_A = 6_378_137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two WGS84 lat/lon points."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial compass bearing in degrees [0, 360) from point 1 to point 2."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def destination_point(lat: float, lon: float, bearing_deg: float, distance_m: float) -> tuple[float, float]:
    """Destination (lat, lon) starting at (lat, lon) traveling distance_m along bearing_deg."""
    if abs(distance_m) < 1e-6:
        return (lat, lon)
    ang_dist = distance_m / EARTH_RADIUS_M
    brng = math.radians(bearing_deg)
    p1 = math.radians(lat)
    l1 = math.radians(lon)

    sin_p2 = math.sin(p1) * math.cos(ang_dist) + math.cos(p1) * math.sin(ang_dist) * math.cos(brng)
    p2 = math.asin(clamp(sin_p2, -1.0, 1.0))
    y = math.sin(brng) * math.sin(ang_dist) * math.cos(p1)
    x = math.cos(ang_dist) - math.sin(p1) * math.sin(p2)
    l2 = l1 + math.atan2(y, x)

    lon2 = ((math.degrees(l2) + 540.0) % 360.0) - 180.0
    lat2 = clamp(math.degrees(p2), -89.9999, 89.9999)
    return (lat2, lon2)


def interpolate_geodesic(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    t: float,
) -> tuple[float, float]:
    """Spherical linear interpolation (slerp) between two lat/lon points for t in [0, 1]."""
    t = clamp(t, 0.0, 1.0)
    dist = haversine_distance_m(lat1, lon1, lat2, lon2)
    if dist < 1e-3:
        return (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)
    brng = initial_bearing_deg(lat1, lon1, lat2, lon2)
    return destination_point(lat1, lon1, brng, dist * t)


def shortest_angle_delta_deg(start_deg: float, end_deg: float) -> float:
    """Signed shortest angular delta in (-180, 180] from start_deg to end_deg."""
    return ((end_deg - start_deg + 180.0) % 360.0) - 180.0


def lerp_angle_deg(start_deg: float, end_deg: float, t: float) -> float:
    """Interpolate compass heading along the shortest angular arc, normalized to [0, 360)."""
    delta = shortest_angle_delta_deg(start_deg, end_deg)
    return (start_deg + delta * t) % 360.0


def horizontal_fov_deg(vertical_fov_deg: float, width: int, height: int) -> float:
    """Convert Google Earth Studio vertical FOV to horizontal FOV for canvas width x height."""
    aspect = width / float(height)
    half_v = math.radians(vertical_fov_deg / 2.0)
    half_h = math.atan(aspect * math.tan(half_v))
    return math.degrees(2.0 * half_h)


def altitude_for_ground_span(
    span_width_m: float,
    vertical_fov_deg: float,
    width: int = 1080,
    height: int = 1920,
    fill_ratio: float = 0.76,
) -> float:
    """Minimum nadir camera altitude (m) so span_width_m fits cleanly inside 9:16 horizontal safe area."""
    hfov_rad = math.radians(horizontal_fov_deg(vertical_fov_deg, width, height))
    effective_width = span_width_m / max(0.2, min(0.95, fill_ratio))
    return effective_width / (2.0 * math.tan(hfov_rad / 2.0))


def safe_zone_aim_point(
    target_lat: float,
    target_lon: float,
    altitude_above_target_m: float,
    heading_deg: float,
    tilt_deg: float,
    vertical_fov_deg: float,
    safe_zone_bias_y: float = 0.08,
) -> tuple[float, float]:
    """Shift ground aim point slightly back along the look axis so target sits in 9:16 upper-middle safe band.

    In YouTube Shorts (1080x1920), the bottom ~25% carries captions, handle, and title UI.
    Shifting the camera aim point slightly behind (opposite camera heading) raises the target
    upward in the vertical viewport by ~`safe_zone_bias_y` of frame height.
    """
    if safe_zone_bias_y <= 1e-6 or altitude_above_target_m <= 1.0:
        return (target_lat, target_lon)

    # Vertical ground footprint half-span at target distance
    tilt_rad = math.radians(clamp(tilt_deg, 0.0, 75.0))
    slant_range = altitude_above_target_m / max(0.25, math.cos(tilt_rad))
    full_v_span = 2.0 * slant_range * math.tan(math.radians(vertical_fov_deg / 2.0))
    # Dampen shift on steep oblique views so landmark stays gracefully framed
    oblique_damp = math.cos(tilt_rad)
    shift_m = full_v_span * safe_zone_bias_y * oblique_damp
    back_bearing = (heading_deg + 180.0) % 360.0
    return destination_point(target_lat, target_lon, back_bearing, shift_m)


def camera_pose_for_target(
    target_lat: float,
    target_lon: float,
    target_elev_m: float,
    altitude_above_target_m: float,
    azimuth_from_target_deg: float,
    tilt_deg: float,
    vertical_fov_deg: float,
    safe_zone_bias_y: float = 0.08,
) -> tuple[float, float, float, float, float]:
    """Compute camera (lat, lon, alt_m, heading_deg, tilt_deg) looking at target with 9:16 safe-zone framing.

    `azimuth_from_target_deg` is the compass bearing FROM target TO camera (e.g. 180 = camera is south of target,
    looking north at heading 0).
    """
    tilt_clamped = clamp(tilt_deg, 0.0, 88.0)
    heading_deg = (azimuth_from_target_deg + 180.0) % 360.0
    aim_lat, aim_lon = safe_zone_aim_point(
        target_lat=target_lat,
        target_lon=target_lon,
        altitude_above_target_m=altitude_above_target_m,
        heading_deg=heading_deg,
        tilt_deg=tilt_clamped,
        vertical_fov_deg=vertical_fov_deg,
        safe_zone_bias_y=safe_zone_bias_y,
    )
    horiz_offset_m = altitude_above_target_m * math.tan(math.radians(tilt_clamped))
    cam_lat, cam_lon = destination_point(aim_lat, aim_lon, azimuth_from_target_deg, horiz_offset_m)
    cam_alt = max(20.0, target_elev_m + altitude_above_target_m)
    return (cam_lat, cam_lon, cam_alt, heading_deg, tilt_clamped)


def llh_to_ecef(lat_deg: float, lon_deg: float, alt_m: float) -> tuple[float, float, float]:
    """Convert geodetic WGS84 (lat_deg, lon_deg, alt_m) to ECEF (X, Y, Z) in meters."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    x = (n + alt_m) * cos_lat * math.cos(lon)
    y = (n + alt_m) * cos_lat * math.sin(lon)
    z = (n * (1.0 - WGS84_E2) + alt_m) * sin_lat
    return (x, y, z)


def polyline_length_m(coords: list[tuple[float, float]]) -> float:
    """Total geodesic length of a [lat, lon] polyline in meters."""
    if len(coords) < 2:
        return 0.0
    return sum(
        haversine_distance_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        for i in range(len(coords) - 1)
    )


def sample_polyline_at_fraction(coords: list[tuple[float, float]], frac: float) -> tuple[float, float]:
    """Sample a [lat, lon] polyline at normalized arc-length fraction frac in [0, 1]."""
    if not coords:
        raise ValueError("Cannot sample empty polyline")
    if len(coords) == 1:
        return coords[0]
    frac = clamp(frac, 0.0, 1.0)
    seg_lengths = [
        haversine_distance_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        for i in range(len(coords) - 1)
    ]
    total = sum(seg_lengths)
    if total < 1e-6:
        return coords[0]
    target_d = frac * total
    accum = 0.0
    for i, seg_len in enumerate(seg_lengths):
        if accum + seg_len >= target_d or i == len(seg_lengths) - 1:
            local_t = 0.0 if seg_len < 1e-6 else (target_d - accum) / seg_len
            return interpolate_geodesic(
                coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1], local_t
            )
        accum += seg_len
    return coords[-1]

"""Reusable modular 3D camera-move library for 9:16 vertical Google Earth Studio scenes."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from geo_shorts.esp.easing import ease_scalar
from geo_shorts.esp.moods import MOOD_PRESETS
from geo_shorts.geo_math import (
    altitude_for_ground_span,
    camera_pose_for_target,
    clamp,
    destination_point,
    haversine_distance_m,
    initial_bearing_deg,
    interpolate_geodesic,
    lerp_angle_deg,
    polyline_length_m,
    safe_zone_aim_point,
    sample_polyline_at_fraction,
    shortest_angle_delta_deg,
)
from geo_shorts.schema import CameraParams, SceneSpec


@dataclass(frozen=True)
class CameraKeyframe:
    """Single camera state at a specific integer/float frame index."""

    frame: float
    lat: float
    lon: float
    altitude_m: float
    heading_deg: float  # rotationX (0 = North, 90 = East, 180 = South, 270 = West)
    tilt_deg: float  # rotationY (0 = straight down nadir, 90 = horizon)
    roll_deg: float = 0.0  # rotationZ
    fov_deg: float = 30.0
    use_step_out: bool = False  # True on final frame before a hard cut in master.esp


@dataclass
class CameraTrack:
    """Compiled camera timeline for one scene including head/tail handle frames."""

    scene_id: str
    scene_name: str
    fps: int
    beat_frames: int
    handle_frames: int
    total_frames: int  # 0 .. total_frames inclusive (GES duration = total_frames)
    keyframes: list[CameraKeyframe] = field(default_factory=list)
    use_bezier_tangents: bool = False
    easing: str = "ease_in_out"
    target_lat: float = 0.0
    target_lon: float = 0.0

    @property
    def active_start_frame(self) -> int:
        return self.handle_frames

    @property
    def active_end_frame(self) -> int:
        return self.handle_frames + self.beat_frames


def _exp_lerp(a: float, b: float, u: float) -> float:
    """Exponential interpolation between positive altitudes for optically constant zoom rate."""
    a_safe = max(10.0, a)
    b_safe = max(10.0, b)
    if abs(a_safe - b_safe) < 1e-6:
        return a_safe
    return math.exp(math.log(a_safe) + (math.log(b_safe) - math.log(a_safe)) * u)


def _sample_frame_grid(total_frames: int, handle_frames: int, step_frames: int) -> list[int]:
    """Generate monotonically increasing integer frames ensuring exact boundaries at handles."""
    frames: set[int] = {0, total_frames}
    if handle_frames > 0 and handle_frames < total_frames:
        frames.add(handle_frames)
        frames.add(total_frames - handle_frames)
    f = 0
    while f < total_frames:
        frames.add(f)
        f += max(1, step_frames)
    return sorted(frames)


def _normalized_beat_u(frame: float, handle_frames: int, beat_frames: int, easing: str) -> float:
    """Map frame index to an eased progress `u` with damped continuous handle extrapolation.

    Inside the main beat `[handle_frames, handle_frames + beat_frames]`, `u` smoothly progresses
    from `0.0` to `1.0` according to `easing`.
    During head/tail handles, `u` gently drifts slightly outside `[0, 1]` (by up to ±0.06) so
    the camera is already softly in motion at cut-in and doesn't freeze abruptly on tail handles.
    """
    if beat_frames <= 0:
        return 0.0
    raw_t = (frame - handle_frames) / float(beat_frames)
    if raw_t < 0.0:
        # Head handle: smooth damped pre-roll (-0.055 .. 0.0)
        if handle_frames <= 0:
            return 0.0
        h_frac = clamp(frame / float(handle_frames), 0.0, 1.0)
        return -0.055 * ((1.0 - h_frac) ** 1.6)
    if raw_t > 1.0:
        # Tail handle: smooth damped follow-through (1.0 .. 1.055)
        if handle_frames <= 0:
            return 1.0
        over = clamp((frame - (handle_frames + beat_frames)) / float(handle_frames), 0.0, 1.0)
        return 1.0 + 0.055 * (1.0 - (1.0 - over) ** 1.6)
    return ease_scalar(raw_t, easing)  # type: ignore[arg-type]


def _smooth_headings(headings: list[float], window: int = 5) -> list[float]:
    """Circular moving average over compass headings to eliminate abrupt corner snaps."""
    if len(headings) <= 2 or window <= 1:
        return headings
    half = window // 2
    out: list[float] = []
    for i in range(len(headings)):
        lo = max(0, i - half)
        hi = min(len(headings), i + half + 1)
        sx = sum(math.sin(math.radians(h)) for h in headings[lo:hi])
        cx = sum(math.cos(math.radians(h)) for h in headings[lo:hi])
        out.append((math.degrees(math.atan2(sx, cx)) + 360.0) % 360.0)
    return out


def compile_camera_track(
    scene: SceneSpec,
    width: int,
    height: int,
    fps: int,
    handle_frames: int,
    default_safe_zone_bias_y: float = 0.08,
    resolved_polylines: dict[str, list[tuple[float, float]]] | None = None,
) -> CameraTrack:
    """Compile one `SceneSpec` into a smooth, 9:16-framed `CameraTrack`."""
    p: CameraParams = scene.camera_params
    mood = MOOD_PRESETS[scene.mood]
    fov = p.fov if p.fov is not None else mood.default_fov_deg
    bias_y = p.safe_zone_bias_y if p.safe_zone_bias_y is not None else default_safe_zone_bias_y

    beat_frames = max(1, int(round(scene.duration_sec * fps)))
    total_frames = beat_frames + 2 * handle_frames
    step = p.keyframe_step_frames
    adaptive_sparse = step is None
    if adaptive_sparse:
        frames = sorted(
            {0, total_frames} | set(range(handle_frames, handle_frames + beat_frames + 1))
        )
    else:
        frames = _sample_frame_grid(total_frames, handle_frames, step)

    mod = scene.camera_module
    keyframes: list[CameraKeyframe] = []
    target_lat = p.lat if p.lat is not None else (p.start_lat or 0.0)
    target_lon = p.lon if p.lon is not None else (p.start_lon or 0.0)

    if mod == "globe_dive":
        assert p.lat is not None and p.lon is not None
        alt_start = p.start_altitude_m or 450_000.0
        alt_end = p.end_altitude_m or p.altitude_m or 2_500.0
        if p.span_width_m is not None:
            alt_end = max(alt_end, altitude_for_ground_span(p.span_width_m, fov, width, height))
        tilt_start = p.start_tilt if p.start_tilt is not None else 0.0
        tilt_end = p.end_tilt if p.end_tilt is not None else p.tilt
        hdg_start = p.start_heading if p.start_heading is not None else p.heading
        hdg_end = p.end_heading if p.end_heading is not None else p.heading

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_alt = clamp(u, -0.04, 1.03)
            u_ang = clamp(u, 0.0, 1.0)
            alt_above = max(40.0, _exp_lerp(alt_start, alt_end, u_alt) - p.target_elevation_m)
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * (u_ang**1.35), 0.0, 88.0)
            hdg = lerp_angle_deg(hdg_start, hdg_end, u_ang)
            az = (hdg + 180.0) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                p.lat, p.lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "pullback_reveal":
        assert p.lat is not None and p.lon is not None
        alt_start = p.start_altitude_m or p.altitude_m or 450.0
        alt_end = p.end_altitude_m or 18_000.0
        if p.span_width_m is not None:
            alt_end = max(alt_end, altitude_for_ground_span(p.span_width_m, fov, width, height))
        tilt_start = p.start_tilt if p.start_tilt is not None else (p.tilt or 42.0)
        tilt_end = p.end_tilt if p.end_tilt is not None else 12.0
        hdg_start = p.start_heading if p.start_heading is not None else p.heading
        hdg_end = p.end_heading if p.end_heading is not None else p.heading

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_alt = clamp(u, -0.03, 1.04)
            u_ang = clamp(u, 0.0, 1.0)
            alt_above = max(40.0, _exp_lerp(alt_start, alt_end, u_alt) - p.target_elevation_m)
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * u_ang, 0.0, 88.0)
            hdg = lerp_angle_deg(hdg_start, hdg_end, u_ang)
            az = (hdg + 180.0) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                p.lat, p.lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "top_down_reveal":
        assert p.lat is not None and p.lon is not None
        span_alt = (
            altitude_for_ground_span(p.span_width_m, fov, width, height)
            if p.span_width_m is not None
            else None
        )
        base_alt = p.altitude_m or span_alt or 3_200.0
        alt_start = p.start_altitude_m or (base_alt * (1.0 / p.zoom_factor if p.zoom_factor > 1.0 else 1.08))
        alt_end = p.end_altitude_m or (base_alt if span_alt is None else max(base_alt, span_alt))
        if span_alt is not None and p.start_altitude_m is None and p.end_altitude_m is None:
            alt_start = span_alt * 1.12
            alt_end = span_alt
        tilt_start = p.start_tilt if p.start_tilt is not None else clamp(p.tilt, 0.0, 20.0)
        tilt_end = p.end_tilt if p.end_tilt is not None else tilt_start
        hdg_start = p.start_heading if p.start_heading is not None else p.heading
        hdg_end = p.end_heading if p.end_heading is not None else hdg_start

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_clamped = clamp(u, -0.04, 1.04)
            alt_above = max(50.0, _exp_lerp(alt_start, alt_end, u_clamped) - p.target_elevation_m)
            drift_center = destination_point(p.lat, p.lon, p.drift_bearing_deg, p.drift_distance_m * (u - 0.5))
            hdg = lerp_angle_deg(hdg_start, hdg_end, clamp(u, 0.0, 1.0))
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * clamp(u, 0.0, 1.0), 0.0, 88.0)
            az = (hdg + 180.0) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                drift_center[0], drift_center[1], p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "orbit_poi":
        assert p.lat is not None and p.lon is not None
        tilt_start = p.start_tilt if p.start_tilt is not None else (p.tilt if p.tilt > 1.0 else 48.0)
        tilt_end = p.end_tilt if p.end_tilt is not None else tilt_start
        if p.radius_m is not None:
            alt_above_start = p.radius_m / max(0.15, math.tan(math.radians(max(5.0, tilt_start))))
            alt_above_end = p.radius_m / max(0.15, math.tan(math.radians(max(5.0, tilt_end))))
        else:
            alt_start_abs = p.start_altitude_m or p.altitude_m or 650.0
            alt_end_abs = p.end_altitude_m or alt_start_abs
            alt_above_start = max(40.0, alt_start_abs - p.target_elevation_m)
            alt_above_end = max(40.0, alt_end_abs - p.target_elevation_m)

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            az = (p.start_azimuth_deg + p.sweep_deg * u) % 360.0
            u_c = clamp(u, 0.0, 1.0)
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * u_c, 5.0, 85.0)
            alt_above = max(40.0, _exp_lerp(alt_above_start, alt_above_end, u_c))
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                p.lat, p.lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "low_altitude_tilt":
        assert p.lat is not None and p.lon is not None
        alt_start = p.start_altitude_m or 220.0
        alt_end = p.end_altitude_m or p.altitude_m or 480.0
        tilt_start = p.start_tilt if p.start_tilt is not None else 28.0
        tilt_end = p.end_tilt if p.end_tilt is not None else (p.tilt if p.tilt > 1.0 else 68.0)
        az_start = (
            p.approach_azimuth_deg
            if p.approach_azimuth_deg is not None
            else ((p.start_heading if p.start_heading is not None else p.heading) + 180.0) % 360.0
        )
        az_end = (
            (p.end_heading + 180.0) % 360.0
            if p.end_heading is not None
            else (az_start + (p.sweep_deg if p.sweep_deg != 65.0 else 18.0)) % 360.0
        )

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_c = clamp(u, -0.04, 1.04)
            alt_above = max(35.0, _exp_lerp(alt_start, alt_end, u_c) - p.target_elevation_m)
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * clamp(u, 0.0, 1.0), 5.0, 86.0)
            az_delta = shortest_angle_delta_deg(az_start, az_end)
            az = (az_start + az_delta * u) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                p.lat, p.lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "fly_to":
        assert (
            p.start_lat is not None
            and p.start_lon is not None
            and p.end_lat is not None
            and p.end_lon is not None
        )
        target_lat = p.end_lat
        target_lon = p.end_lon
        dist_m = haversine_distance_m(p.start_lat, p.start_lon, p.end_lat, p.end_lon)
        alt_start = p.start_altitude_m or p.altitude_m or 2_500.0
        alt_end = p.end_altitude_m or p.altitude_m or 1_800.0
        default_cruise = max(alt_start, alt_end) + max(400.0, dist_m * 0.28)
        cruise_alt = max(alt_start, alt_end, p.cruise_altitude_m or default_cruise)
        travel_bearing = initial_bearing_deg(p.start_lat, p.start_lon, p.end_lat, p.end_lon)
        hdg_start = p.start_heading if p.start_heading is not None else travel_bearing
        hdg_end = p.end_heading if p.end_heading is not None else travel_bearing
        tilt_start = p.start_tilt if p.start_tilt is not None else (p.tilt or 35.0)
        tilt_end = p.end_tilt if p.end_tilt is not None else tilt_start

        alt_span = alt_end - alt_start
        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_c = clamp(u, 0.0, 1.0)
            base_alt = _exp_lerp(alt_start, alt_end, u_c)
            # Altitude-coupled horizontal progress keeps screen-space motion uniform
            # during continental-to-local dives and reduces smoothly to u_c when alt_start ~= alt_end.
            if abs(alt_span) > 1.0:
                u_pos = clamp((base_alt - alt_start) / alt_span, 0.0, 1.0)
            else:
                u_pos = u_c
            pt_lat, pt_lon = interpolate_geodesic(p.start_lat, p.start_lon, p.end_lat, p.end_lon, u_pos)
            arc_bump = 4.0 * u_c * (1.0 - u_c) * max(0.0, cruise_alt - max(alt_start, alt_end))
            alt_above = max(50.0, (base_alt + arc_bump) - p.target_elevation_m)
            hdg = lerp_angle_deg(hdg_start, hdg_end, u_c)
            tilt_u = u_c**1.5 if alt_start > alt_end * 10.0 else u_c
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * tilt_u, 0.0, 86.0)
            az = (hdg + 180.0) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                pt_lat, pt_lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    elif mod == "border_trace":
        from geo_shorts.esp.easing import chaikin_smooth_polyline

        path_coords: list[tuple[float, float]] = []
        if p.kml_layer_id and resolved_polylines and p.kml_layer_id in resolved_polylines:
            path_coords = list(resolved_polylines[p.kml_layer_id])
        elif p.waypoints:
            path_coords = list(p.waypoints)
        if len(path_coords) >= 3:
            path_coords = chaikin_smooth_polyline(path_coords, passes=2)
        if len(path_coords) < 2:
            raise ValueError(f"Scene '{scene.id}' (border_trace) has fewer than 2 resolved path coordinates")
        if p.reverse_path:
            path_coords = list(reversed(path_coords))

        total_len = max(1.0, polyline_length_m(path_coords))
        look_frac_delta = clamp(p.look_ahead_m / total_len, 0.02, 0.30)
        alt_start = p.start_altitude_m or p.altitude_m or 1_400.0
        alt_end = p.end_altitude_m or alt_start
        tilt_val = p.tilt if p.tilt > 0.0 else 48.0

        mid_pt = sample_polyline_at_fraction(path_coords, 0.5)
        target_lat, target_lon = mid_pt

        raw_positions: list[tuple[int, float, float, float, float]] = []
        raw_headings: list[float] = []
        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_c = clamp(u, 0.0, 1.0)
            cur_lat, cur_lon = sample_polyline_at_fraction(path_coords, u_c)
            ahead_u = clamp(u_c + look_frac_delta, 0.0, 1.0)
            if ahead_u <= u_c + 1e-4:
                prev_lat, prev_lon = sample_polyline_at_fraction(path_coords, max(0.0, u_c - look_frac_delta))
                hdg = initial_bearing_deg(prev_lat, prev_lon, cur_lat, cur_lon)
                look_lat, look_lon = cur_lat, cur_lon
            else:
                look_lat, look_lon = sample_polyline_at_fraction(path_coords, ahead_u)
                hdg = initial_bearing_deg(cur_lat, cur_lon, look_lat, look_lon)
            alt_above = max(50.0, _exp_lerp(alt_start, alt_end, u_c) - p.target_elevation_m)
            raw_positions.append((f, look_lat, look_lon, alt_above, tilt_val))
            raw_headings.append(hdg)

        smooth_hdgs = _smooth_headings(raw_headings, window=7)
        for (f, look_lat, look_lon, alt_above, tilt_v), hdg in zip(raw_positions, smooth_hdgs):
            aim_lat, aim_lon = safe_zone_aim_point(
                look_lat, look_lon, alt_above, hdg, tilt_v, fov, bias_y
            )
            back_brng = (hdg + 180.0) % 360.0
            back_dist = max(p.camera_back_offset_m, alt_above * math.tan(math.radians(tilt_v)))
            cam_lat, cam_lon = destination_point(aim_lat, aim_lon, back_brng, back_dist)
            if abs(p.lateral_offset_m) > 1e-3:
                side_brng = (hdg + (90.0 if p.lateral_offset_m > 0 else 270.0)) % 360.0
                cam_lat, cam_lon = destination_point(cam_lat, cam_lon, side_brng, abs(p.lateral_offset_m))
                hdg = initial_bearing_deg(cam_lat, cam_lon, aim_lat, aim_lon)
            cam_alt = max(40.0, p.target_elevation_m + alt_above)
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, hdg, tilt_v, p.roll, fov))

    elif mod == "hold_drift":
        assert p.lat is not None and p.lon is not None
        alt_base = p.altitude_m or p.start_altitude_m or 2_200.0
        alt_start = p.start_altitude_m or alt_base
        alt_end = p.end_altitude_m or (alt_start / max(0.25, p.zoom_factor if p.zoom_factor != 1.0 else 1.12))
        drift_m = p.drift_distance_m if p.drift_distance_m > 0.0 else max(80.0, alt_base * 0.08)
        hdg_start = p.start_heading if p.start_heading is not None else p.heading
        hdg_end = p.end_heading if p.end_heading is not None else (hdg_start + 4.0) % 360.0
        tilt_start = p.start_tilt if p.start_tilt is not None else (p.tilt or 32.0)
        tilt_end = p.end_tilt if p.end_tilt is not None else tilt_start

        for f in frames:
            u = _normalized_beat_u(f, handle_frames, beat_frames, p.easing)
            u_c = clamp(u, -0.04, 1.04)
            pt_lat, pt_lon = destination_point(p.lat, p.lon, p.drift_bearing_deg, drift_m * (u - 0.5))
            alt_above = max(40.0, _exp_lerp(alt_start, alt_end, u_c) - p.target_elevation_m)
            hdg = lerp_angle_deg(hdg_start, hdg_end, clamp(u, 0.0, 1.0))
            tilt = clamp(tilt_start + (tilt_end - tilt_start) * clamp(u, 0.0, 1.0), 0.0, 86.0)
            az = (hdg + 180.0) % 360.0
            cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt = camera_pose_for_target(
                pt_lat, pt_lon, p.target_elevation_m, alt_above, az, tilt, fov, bias_y
            )
            keyframes.append(CameraKeyframe(f, cam_lat, cam_lon, cam_alt, cam_hdg, cam_tilt, p.roll, fov))

    else:
        raise ValueError(f"Unsupported camera_module: {mod!r}")

    if adaptive_sparse:
        from geo_shorts.esp.easing import select_sparse_keyframes

        keyframes = select_sparse_keyframes(
            keyframes,
            handle_frames=handle_frames,
            tol_px=32.0,
            viewport_height_px=height,
        )

    from geo_shorts.esp.easing import insert_heading_wrap_seams

    keyframes = insert_heading_wrap_seams(keyframes, CameraKeyframe)

    return CameraTrack(
        scene_id=scene.id,
        scene_name=scene.name,
        fps=fps,
        beat_frames=beat_frames,
        handle_frames=handle_frames,
        total_frames=total_frames,
        keyframes=keyframes,
        use_bezier_tangents=(
            (len(keyframes) == 2 and p.easing != "linear")
            or (step is not None and len(keyframes) <= 6)
        ),
        easing=p.easing,
        target_lat=target_lat,
        target_lon=target_lon,
    )

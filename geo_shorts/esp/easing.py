"""Easing curves and Google Earth Studio cubic bezier tangent helpers."""

from __future__ import annotations

from typing import Any

from geo_shorts.geo_math import clamp
from geo_shorts.schema import EasingName


def ease_scalar(t: float, easing: EasingName = "ease_in_out") -> float:
    """Evaluate smooth scalar easing in [0, 1] -> [0, 1]."""
    t = clamp(t, 0.0, 1.0)
    if easing == "linear":
        return t
    if easing == "ease_in":
        return t * t * t
    if easing == "ease_out":
        inv = 1.0 - t
        return 1.0 - inv * inv * inv
    if easing == "dramatic_dive":
        # Fast authoritative plunge with silky cinematic deceleration at landing
        return 1.0 - (1.0 - t) ** 3.2
    # Default: smooth cubic ease_in_out
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def ease_derivative(t: float, easing: EasingName = "ease_in_out") -> float:
    """First derivative d(ease)/dt used for smooth handle velocity continuation."""
    t = clamp(t, 0.0, 1.0)
    if easing == "linear":
        return 1.0
    if easing == "ease_in":
        return 3.0 * t * t
    if easing == "ease_out":
        return 3.0 * (1.0 - t) ** 2
    if easing == "dramatic_dive":
        return 3.2 * ((1.0 - t) ** 2.2)
    if t < 0.5:
        return 12.0 * t * t
    return 12.0 * (1.0 - t) ** 2


def ges_transition_handles(
    easing: EasingName,
    dt_in: float = 1.0,
    dt_out: float = 1.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return GES `(transitionIn, transitionOut)` cubic bezier handle offsets.

    In Earth Studio `.esp` JSON, `x` offsets sit in normalized timeline `[0, 1]`
    units relative to the segment duration (`dt_in` / `dt_out`).
    """
    in_scale = max(1e-6, float(dt_in))
    out_scale = max(1e-6, float(dt_out))
    if easing == "linear":
        in_x, out_x = -0.05, 0.05
    elif easing == "ease_in":
        in_x, out_x = -0.1, 0.42
    elif easing == "ease_out":
        in_x, out_x = -0.42, 0.1
    elif easing == "dramatic_dive":
        in_x, out_x = -0.45, 0.18
    else:
        # Smooth S-curve ease_in_out
        in_x, out_x = -0.33, 0.33
    return (
        {"x": round(in_x * in_scale, 8), "y": 0.0},
        {"x": round(out_x * out_scale, 8), "y": 0.0},
    )


def step_transition() -> dict[str, Any]:
    """Return GES step transition for crisp hard cuts between scenes in master.esp."""
    return {"type": "step"}


def chaikin_smooth_polyline(
    coords: list[tuple[float, float]],
    passes: int = 2,
) -> list[tuple[float, float]]:
    """Apply endpoint-preserving Chaikin corner cutting to smooth sharp path corners."""
    cur = list(coords)
    for _ in range(max(0, passes)):
        if len(cur) < 3:
            return cur
        nxt: list[tuple[float, float]] = [cur[0]]
        for idx in range(len(cur) - 1):
            p0 = cur[idx]
            p1 = cur[idx + 1]
            if idx > 0:
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            if idx < len(cur) - 2:
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        nxt.append(cur[-1])
        cur = nxt
    return cur


def select_sparse_keyframes(
    dense_kfs: list[Any],
    handle_frames: int = 0,
    tol_px: float = 32.0,
    viewport_height_px: int = 1920,
) -> list[Any]:
    """Thin dense 1-frame CameraKeyframes to minimal sparse keys bounded by screen error.

    Always preserves start, beat_start, beat_mid, beat_end, end, and any explicit
    step boundary while keeping maximum linear-interpolation deviation under `tol_px`.
    """
    import math

    n = len(dense_kfs)
    if n <= 3:
        return list(dense_kfs)

    total = dense_kfs[-1].frame
    b_start = min(max(0, handle_frames), total)
    b_end = max(b_start, total - max(0, handle_frames))
    b_mid = 0.5 * (b_start + b_end)

    keep: set[int] = {0, n - 1}
    for target in (b_start, b_mid, b_end):
        best_idx = min(range(n), key=lambda i: abs(dense_kfs[i].frame - target))
        keep.add(best_idx)
    for i, kf in enumerate(dense_kfs):
        if getattr(kf, "use_step_out", False):
            keep.add(i)
            if i + 1 < n:
                keep.add(i + 1)

    height = float(max(480, viewport_height_px))

    while True:
        anchors = sorted(keep)
        added = False
        for a, b in zip(anchors[:-1], anchors[1:]):
            if b - a <= 1 or getattr(dense_kfs[a], "use_step_out", False):
                continue
            sa, sb = dense_kfs[a], dense_kfs[b]
            span_f = float(sb.frame - sa.frame)
            if span_f <= 1e-9:
                continue

            dh = sb.heading_deg - sa.heading_deg
            while dh > 180.0:
                dh -= 360.0
            while dh < -180.0:
                dh += 360.0

            best_i = -1
            best_err = -1.0
            for i in range(a + 1, b):
                u = (dense_kfs[i].frame - sa.frame) / span_f
                lat = sa.lat + u * (sb.lat - sa.lat)
                lon = sa.lon + u * (sb.lon - sa.lon)
                alt = sa.altitude_m + u * (sb.altitude_m - sa.altitude_m)
                hdg = (sa.heading_deg + u * dh) % 360.0
                tilt = sa.tilt_deg + u * (sb.tilt_deg - sa.tilt_deg)

                rk = dense_kfs[i]
                fov = max(5.0, float(rk.fov_deg))
                px_per_deg = height / fov
                d_tilt = abs(rk.tilt_deg - tilt) * px_per_deg
                d_h = abs(rk.heading_deg - hdg)
                if d_h > 180.0:
                    d_h = 360.0 - d_h
                d_hdg = d_h * math.sin(math.radians(max(rk.tilt_deg, 12.0))) * px_per_deg
                ground_span_m = max(1.0, 2.0 * rk.altitude_m * math.tan(math.radians(fov * 0.5)))
                dlat_m = (rk.lat - lat) * 111_132.0
                dlon_m = (rk.lon - lon) * 111_320.0 * math.cos(math.radians(rk.lat))
                d_pos = (math.hypot(dlat_m, dlon_m) / ground_span_m) * height
                d_alt = abs(math.log(max(1.0, alt) / max(1.0, rk.altitude_m))) * height

                err = max(d_tilt, d_hdg, d_pos, d_alt)
                if err > best_err:
                    best_err = err
                    best_i = i

            if best_err > tol_px and best_i > a:
                keep.add(best_i)
                added = True
        if not added:
            break

    return [dense_kfs[i] for i in sorted(keep)]


def insert_heading_wrap_seams(keyframes: list[Any], kf_cls: type[Any]) -> list[Any]:
    """Split 0/360 heading wrap crossings with sub-frame step transitions.

    Without a step transition across `359.99° -> 0.00°`, Google Earth Studio
    interpolates linearly backwards through ~180° (a full 359° whip-pan).
    """
    if len(keyframes) < 2:
        return list(keyframes)

    out: list[Any] = []
    for i in range(len(keyframes) - 1):
        a = keyframes[i]
        b = keyframes[i + 1]
        out.append(a)
        if getattr(a, "use_step_out", False):
            continue

        raw_diff = b.heading_deg - a.heading_deg
        if abs(raw_diff) <= 180.0:
            continue

        # Shortest signed delta across the 0/360 boundary
        dh = ((raw_diff + 180.0) % 360.0) - 180.0
        if abs(dh) < 1e-6:
            continue

        if raw_diff < -180.0 and dh > 0.0:
            # Crossing upward past 360 -> 0 (e.g. 358 -> 2)
            alpha = (360.0 - (a.heading_deg % 360.0)) / dh
            pre_hdg = 359.999
            post_hdg = 0.0
        elif raw_diff > 180.0 and dh < 0.0:
            # Crossing downward past 0 -> 360 (e.g. 2 -> 358)
            alpha = (a.heading_deg % 360.0) / (-dh)
            pre_hdg = 0.0
            post_hdg = 359.999
        else:
            continue

        alpha = min(0.999, max(0.001, alpha))
        dt = float(b.frame - a.frame)
        if dt <= 1e-4:
            continue

        eps = min(0.01, dt * 0.25)
        t_cross = a.frame + alpha * dt
        t_pre = max(a.frame + eps * 0.5, min(b.frame - 1.5 * eps, t_cross - 0.5 * eps))
        t_post = min(b.frame - eps * 0.5, t_pre + eps)

        lat_c = a.lat + alpha * (b.lat - a.lat)
        lon_c = a.lon + alpha * (b.lon - a.lon)
        alt_c = a.altitude_m + alpha * (b.altitude_m - a.altitude_m)
        tilt_c = a.tilt_deg + alpha * (b.tilt_deg - a.tilt_deg)
        roll_c = a.roll_deg + alpha * (b.roll_deg - a.roll_deg)
        fov_c = a.fov_deg + alpha * (b.fov_deg - a.fov_deg)

        out.append(
            kf_cls(
                frame=round(t_pre, 4),
                lat=lat_c,
                lon=lon_c,
                altitude_m=alt_c,
                heading_deg=pre_hdg,
                tilt_deg=tilt_c,
                roll_deg=roll_c,
                fov_deg=fov_c,
                use_step_out=True,
            )
        )
        out.append(
            kf_cls(
                frame=round(t_post, 4),
                lat=lat_c,
                lon=lon_c,
                altitude_m=alt_c,
                heading_deg=post_hdg,
                tilt_deg=tilt_c,
                roll_deg=roll_c,
                fov_deg=fov_c,
                use_step_out=False,
            )
        )

    out.append(keyframes[-1])
    return out


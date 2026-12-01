"""Tests for WGS84 geodesic math and 9:16 vertical camera framing."""

from __future__ import annotations

import math

import pytest

from geo_shorts.geo_math import (
    altitude_for_ground_span,
    camera_pose_for_target,
    destination_point,
    haversine_distance_m,
    horizontal_fov_deg,
    initial_bearing_deg,
    llh_to_ecef,
    safe_zone_aim_point,
)


def test_haversine_and_destination_roundtrip() -> None:
    # Fort Montgomery to true 45th parallel directly south (~674 m)
    lat1, lon1 = 45.00606, -73.34880
    lat2, lon2 = 45.00000, -73.34880
    dist = haversine_distance_m(lat1, lon1, lat2, lon2)
    assert 665.0 < dist < 685.0

    brng = initial_bearing_deg(lat2, lon2, lat1, lon1)
    assert abs(brng - 0.0) < 0.05

    dest_lat, dest_lon = destination_point(lat2, lon2, 0.0, dist)
    assert abs(dest_lat - lat1) < 1e-5
    assert abs(dest_lon - lon1) < 1e-5


def test_vertical_9_16_horizontal_fov_and_span_altitude() -> None:
    # For 9:16 (1080x1920) with 30 deg vertical FOV, horizontal FOV must be narrower (~17.1 deg)
    hfov = horizontal_fov_deg(30.0, 1080, 1920)
    assert 16.5 < hfov < 17.8

    # Altitude to fit 2,600m horizontally in 9:16 must exceed altitude for 16:9
    alt_9_16 = altitude_for_ground_span(2600.0, 30.0, 1080, 1920)
    alt_16_9 = altitude_for_ground_span(2600.0, 30.0, 1920, 1080)
    assert alt_9_16 > alt_16_9 * 2.5


def test_safe_zone_bias_shifts_aim_south_when_looking_north() -> None:
    aim_lat, aim_lon = safe_zone_aim_point(
        target_lat=45.006,
        target_lon=-73.3488,
        altitude_above_target_m=2000.0,
        heading_deg=0.0,
        tilt_deg=0.0,
        vertical_fov_deg=30.0,
        safe_zone_bias_y=0.08,
    )
    # Looking north (heading 0): shifting aim point south raises the target into upper-middle safe band
    assert aim_lat < 45.006
    assert abs(aim_lon - (-73.3488)) < 1e-5


def test_camera_pose_for_target_south_oblique_looks_north() -> None:
    # Camera placed due south (azimuth_from_target=180) at 45 deg tilt and 500 m above target
    cam_lat, cam_lon, cam_alt, hdg, tilt = camera_pose_for_target(
        target_lat=45.00606,
        target_lon=-73.34880,
        target_elev_m=34.0,
        altitude_above_target_m=500.0,
        azimuth_from_target_deg=180.0,
        tilt_deg=45.0,
        vertical_fov_deg=30.0,
        safe_zone_bias_y=0.0,
    )
    assert cam_lat < 45.00606
    assert abs(cam_lon - (-73.34880)) < 1e-5
    assert abs(cam_alt - 534.0) < 1e-6
    assert abs(hdg - 0.0) < 1e-6
    assert abs(tilt - 45.0) < 1e-6
    ground_d = haversine_distance_m(45.00606, -73.34880, cam_lat, cam_lon)
    assert abs(ground_d - 500.0) < 5.0


def test_llh_to_ecef_equator_prime_meridian() -> None:
    x, y, z = llh_to_ecef(0.0, 0.0, 0.0)
    assert math.isclose(x, 6_378_137.0, rel_tol=1e-6)
    assert abs(y) < 1e-6
    assert abs(z) < 1e-6

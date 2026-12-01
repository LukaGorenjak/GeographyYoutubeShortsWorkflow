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


def ges_transition_handles(easing: EasingName) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return GES `(transitionIn, transitionOut)` cubic bezier handle offsets."""
    if easing == "linear":
        return ({"x": -0.05, "y": 0.0}, {"x": 0.05, "y": 0.0})
    if easing == "ease_in":
        return ({"x": -0.1, "y": 0.0}, {"x": 0.42, "y": 0.0})
    if easing == "ease_out":
        return ({"x": -0.42, "y": 0.0}, {"x": 0.1, "y": 0.0})
    if easing == "dramatic_dive":
        return ({"x": -0.45, "y": 0.0}, {"x": 0.18, "y": 0.0})
    # Smooth S-curve ease_in_out
    return ({"x": -0.33, "y": 0.0}, {"x": 0.33, "y": 0.0})


def step_transition() -> dict[str, Any]:
    """Return GES step transition for crisp hard cuts between scenes in master.esp."""
    return {"type": "step"}

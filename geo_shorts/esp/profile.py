"""Calibratable Google Earth Studio `.esp` schema profile and value encoders."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from geo_shorts.geo_math import clamp

DEFAULT_PROFILE_FILENAME = ".geo_shorts_profile.json"


class EspProfile(BaseModel):
    """Configurable `.esp` serialization profile — updated automatically by `geo-shorts calibrate`."""

    model_version: int = Field(default=18, description="Google Earth Studio project modelVersion")
    camera_export_model_version: int = Field(default=2)
    lon_min: float = -180.0
    lon_max: float = 180.0
    lat_min: float = -90.0
    lat_max: float = 90.0
    alt_min: float = -500.0
    alt_max: float = 65_117_481.0
    alt_logarithmic: bool = False
    rot_x_min: float = 0.0
    rot_x_max: float = 360.0
    rot_y_min: float = 0.0
    rot_y_max: float = 180.0
    rot_z_min: float = 0.0
    rot_z_max: float = 360.0
    fov_min: float = 1.0
    fov_max: float = 179.0
    camera_position_nested_in_position: bool = True
    camera_rotation_inside_camera_group: bool = True
    environment_style: Literal["grouped", "flat"] = "grouped"
    track_points_location: Literal["scene", "camera_export", "root"] = "scene"
    in_timeline_key: Literal["inTimeline", "intimeline"] = "inTimeline"
    source_reference: str | None = None

    def encode_linear(self, val: float, vmin: float, vmax: float) -> float:
        return clamp((val - vmin) / (vmax - vmin), 0.0, 1.0)

    def decode_linear(self, rel: float, vmin: float, vmax: float) -> float:
        return vmin + rel * (vmax - vmin)

    def encode_lon(self, lon: float) -> float:
        return self.encode_linear(lon, self.lon_min, self.lon_max)

    def decode_lon(self, rel: float) -> float:
        return self.decode_linear(rel, self.lon_min, self.lon_max)

    def encode_lat(self, lat: float) -> float:
        return self.encode_linear(lat, self.lat_min, self.lat_max)

    def decode_lat(self, rel: float) -> float:
        return self.decode_linear(rel, self.lat_min, self.lat_max)

    def encode_alt(self, alt_m: float) -> float:
        clamped = clamp(alt_m, self.alt_min, self.alt_max)
        if self.alt_logarithmic:
            # Logarithmic encoding shifted so domain is strictly positive
            shift = max(1.0, 1.0 - self.alt_min)
            lo = math.log(self.alt_min + shift)
            hi = math.log(self.alt_max + shift)
            return clamp((math.log(clamped + shift) - lo) / (hi - lo), 0.0, 1.0)
        return self.encode_linear(clamped, self.alt_min, self.alt_max)

    def decode_alt(self, rel: float) -> float:
        rel = clamp(rel, 0.0, 1.0)
        if self.alt_logarithmic:
            shift = max(1.0, 1.0 - self.alt_min)
            lo = math.log(self.alt_min + shift)
            hi = math.log(self.alt_max + shift)
            return math.exp(lo + rel * (hi - lo)) - shift
        return self.decode_linear(rel, self.alt_min, self.alt_max)

    def encode_rot_x(self, heading_deg: float) -> float:
        if self.rot_x_min < 0:
            wrapped = ((heading_deg + 180.0) % 360.0) - 180.0
        else:
            wrapped = heading_deg % 360.0
        return self.encode_linear(wrapped, self.rot_x_min, self.rot_x_max)

    def decode_rot_x(self, rel: float) -> float:
        return self.decode_linear(rel, self.rot_x_min, self.rot_x_max)

    def encode_rot_y(self, tilt_deg: float) -> float:
        return self.encode_linear(tilt_deg, self.rot_y_min, self.rot_y_max)

    def decode_rot_y(self, rel: float) -> float:
        return self.decode_linear(rel, self.rot_y_min, self.rot_y_max)

    def encode_rot_z(self, roll_deg: float) -> float:
        wrapped = roll_deg % 360.0 if self.rot_z_min >= 0 else ((roll_deg + 180.0) % 360.0) - 180.0
        return self.encode_linear(wrapped, self.rot_z_min, self.rot_z_max)

    def decode_rot_z(self, rel: float) -> float:
        return self.decode_linear(rel, self.rot_z_min, self.rot_z_max)

    def encode_fov(self, fov_deg: float) -> float:
        return self.encode_linear(fov_deg, self.fov_min, self.fov_max)

    def decode_fov(self, rel: float) -> float:
        return self.decode_linear(rel, self.fov_min, self.fov_max)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> "EspProfile":
        if path is not None and path.is_file():
            return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))
        default_path = Path.cwd() / DEFAULT_PROFILE_FILENAME
        if default_path.is_file():
            return cls.model_validate(json.loads(default_path.read_text(encoding="utf-8")))
        return cls()

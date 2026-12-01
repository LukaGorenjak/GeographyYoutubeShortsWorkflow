"""Atmosphere, lighting, cloud, and FOV mood presets for Google Earth Studio."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from geo_shorts.schema import MoodPresetName


@dataclass(frozen=True)
class MoodConfig:
    """Resolved Earth Studio environment parameters for a scene mood preset."""

    name: MoodPresetName
    description: str
    local_solar_hour: float  # 0..24 local solar time
    sun_enabled: bool
    clouds_enabled: bool
    cloud_opacity: float  # 0..1
    cloud_height: float  # 0..1 relative GES cloud height
    stars_enabled: bool
    buildings_enabled: bool
    default_fov_deg: float
    date_iso: str = "2024-06-21"  # Crisp high-sun summer solstice baseline


MOOD_PRESETS: dict[MoodPresetName, MoodConfig] = {
    "crisp_documentary": MoodConfig(
        name="crisp_documentary",
        description="Clear mid-morning sunlight, crisp terrain shadows, light high clouds, 30 deg lens",
        local_solar_hour=10.5,
        sun_enabled=True,
        clouds_enabled=True,
        cloud_opacity=0.18,
        cloud_height=0.35,
        stars_enabled=False,
        buildings_enabled=True,
        default_fov_deg=30.0,
    ),
    "golden_hour": MoodConfig(
        name="golden_hour",
        description="Warm late-afternoon grazing sunlight casting dramatic long shadows across ruins and borders",
        local_solar_hour=17.75,
        sun_enabled=True,
        clouds_enabled=True,
        cloud_opacity=0.28,
        cloud_height=0.30,
        stars_enabled=False,
        buildings_enabled=True,
        default_fov_deg=28.0,
    ),
    "dramatic_overcast": MoodConfig(
        name="dramatic_overcast",
        description="Moody afternoon light with heavier cloud deck for historical tension beats",
        local_solar_hour=15.5,
        sun_enabled=True,
        clouds_enabled=True,
        cloud_opacity=0.58,
        cloud_height=0.25,
        stars_enabled=False,
        buildings_enabled=True,
        default_fov_deg=26.0,
    ),
    "twilight_mystery": MoodConfig(
        name="twilight_mystery",
        description="Deep blue-hour dusk lighting with subtle stars for mysteries and forgotten places",
        local_solar_hour=19.8,
        sun_enabled=True,
        clouds_enabled=True,
        cloud_opacity=0.22,
        cloud_height=0.40,
        stars_enabled=True,
        buildings_enabled=True,
        default_fov_deg=32.0,
    ),
    "clean_cartographic": MoodConfig(
        name="clean_cartographic",
        description="High-noon even lighting with zero clouds for ultra-legible top-down border comparisons",
        local_solar_hour=12.5,
        sun_enabled=False,
        clouds_enabled=False,
        cloud_opacity=0.0,
        cloud_height=0.30,
        stars_enabled=False,
        buildings_enabled=True,
        default_fov_deg=25.0,
    ),
}


def compute_world_time_ms(mood: MoodConfig, target_lon: float) -> tuple[int, int, float]:
    """Compute GES `(min_epoch_ms, max_epoch_ms, relative)` for local solar time at `target_lon`.

    Solar offset is `target_lon / 15.0` hours from UTC. Using a 24-hour window centered on
    `date_iso` guarantees `relative` always lies strictly in [0, 1] for any longitude on Earth.
    """
    base_day = datetime.fromisoformat(f"{mood.date_iso}T00:00:00+00:00")
    day_start_ms = int(base_day.timestamp() * 1000)
    day_ms = 24 * 3600 * 1000
    utc_hour = (mood.local_solar_hour - (target_lon / 15.0)) % 24.0
    relative = utc_hour / 24.0
    return (day_start_ms, day_start_ms + day_ms, relative)

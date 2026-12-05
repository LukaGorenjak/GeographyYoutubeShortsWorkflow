"""Strict Pydantic v2 contract for `episode.json` manifests."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
HEX_COLOR_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")

CameraModuleName = Literal[
    "globe_dive",
    "fly_to",
    "orbit_poi",
    "border_trace",
    "top_down_reveal",
    "low_altitude_tilt",
    "pullback_reveal",
    "hold_drift",
]

MoodPresetName = Literal[
    "crisp_documentary",
    "golden_hour",
    "dramatic_overcast",
    "twilight_mystery",
    "clean_cartographic",
]

EasingName = Literal[
    "ease_in_out",
    "ease_in",
    "ease_out",
    "linear",
    "dramatic_dive",
]


def _normalize_hex(color: str) -> str:
    if not HEX_COLOR_RE.match(color):
        raise ValueError(f"Expected 6-digit hex color like '#FF3B30', got {color!r}")
    return f"#{color.lstrip('#').upper()}"


def _validate_lat_lon_pair(pair: tuple[float, float]) -> tuple[float, float]:
    lat, lon = pair
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitude {lat} out of range [-90, 90]")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Longitude {lon} out of range [-180, 180]")
    return (float(lat), float(lon))


class KmlStyleSpec(BaseModel):
    """Visual style for geometry-only KML overlays (zero pushpins or baked text)."""

    line_color: str = Field(default="#FF3B30", description="Primary inner stroke hex color (#RRGGBB)")
    line_opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    line_width: float = Field(default=4.0, gt=0.0, le=40.0)
    glow_enabled: bool = Field(
        default=True,
        description="Render a wider outer casing/glow stroke underneath the primary stroke",
    )
    glow_color: str = Field(
        default="#0B101B",
        description="Outer casing/glow stroke hex color (#RRGGBB)",
    )
    glow_opacity: float = Field(default=0.65, ge=0.0, le=1.0)
    glow_width_multiplier: float = Field(default=2.6, ge=1.2, le=8.0)
    fill_color: str | None = Field(default=None, description="Optional polygon fill hex color (#RRGGBB)")
    fill_opacity: float = Field(default=0.25, ge=0.0, le=1.0)
    altitude_m: float = Field(
        default=0.0,
        ge=0.0,
        le=50000.0,
        description="0 = clampToGround; >0 = relativeToGround elevation in meters",
    )
    extrude: bool = Field(default=False, description="Extrude non-zero altitude geometry to ground")

    @field_validator("line_color", "glow_color")
    @classmethod
    def check_hex(cls, v: str) -> str:
        return _normalize_hex(v)

    @field_validator("fill_color")
    @classmethod
    def check_fill_hex(cls, v: str | None) -> str | None:
        return None if v is None else _normalize_hex(v)


class OsmFetchSpec(BaseModel):
    """Parameters for fetching real geographic features from OSM / Natural Earth."""

    query_type: Literal[
        "international_border",
        "country_border",
        "admin_boundary",
        "waterway",
        "landmark_polygon",
        "nominatim",
        "overpass_raw",
    ] = "international_border"
    osm_id: int | None = Field(default=None, description="Optional explicit OSM way/relation/node ID")
    osm_type: Literal["way", "relation", "node"] | None = None
    name: str | None = Field(default=None, description="Feature or Nominatim search name")
    bbox: tuple[float, float, float, float] | None = Field(
        default=None,
        description="[south_lat, west_lon, north_lat, east_lon] clipping & query bounding box",
    )
    admin_level: int | None = Field(default=None, ge=1, le=12)
    overpass_ql: str | None = Field(default=None, description="Custom Overpass QL body if query_type='overpass_raw'")
    as_outline: bool = Field(
        default=False,
        description="Convert fetched polygon exterior rings into pure polyline outlines (ideal for country borders)",
    )
    min_polygon_area_deg2: float = Field(
        default=0.0,
        ge=0.0,
        le=500.0,
        description="Optional minimum polygon area (deg^2) when filtering MultiPolygons / country outlines",
    )
    max_polygon_area_deg2: float | None = Field(
        default=None,
        gt=0.0,
        le=500.0,
        description="Optional maximum polygon area (deg^2) to isolate small enclaves from larger mainland polygons",
    )
    refine_bbox: tuple[float, float, float, float] | None = Field(
        default=None,
        description="Optional [south, west, north, east] corridor where coarse boundary rings are spliced with exact OSM geometry",
    )
    refine_osm_id: int | None = Field(
        default=None,
        description="Optional OSM relation/way ID used to fetch high-resolution corridor geometry for refine_bbox",
    )
    refine_osm_type: Literal["way", "relation", "node"] | None = None
    simplify_tolerance_m: float = Field(
        default=0.0,
        ge=0.0,
        le=5000.0,
        description="Optional Douglas-Peucker simplification tolerance in meters",
    )
    smooth_iterations: int = Field(default=0, ge=0, le=4, description="Optional Chaikin smoothing passes")
    fallback_geometry_type: Literal["polyline", "polygon"] = "polyline"
    fallback_coords: list[tuple[float, float]] = Field(
        default_factory=list,
        description="Offline/resilience fallback coordinates in [lat, lon] order",
    )
    fallback_lines: list[list[tuple[float, float]]] = Field(
        default_factory=list,
        description="Optional multi-part offline fallback polylines in [lat, lon] order",
    )

    @field_validator("bbox", "refine_bbox")
    @classmethod
    def check_bbox(cls, v: tuple[float, float, float, float] | None) -> tuple[float, float, float, float] | None:
        if v is None:
            return None
        s, w, n, e = v
        if not (-90.0 <= s < n <= 90.0):
            raise ValueError(f"Invalid bbox latitudes (need -90 <= south < north <= 90): {v}")
        if not (-180.0 <= w < e <= 180.0):
            raise ValueError(f"Invalid bbox longitudes (need -180 <= west < east <= 180): {v}")
        return (float(s), float(w), float(n), float(e))

    @field_validator("fallback_coords")
    @classmethod
    def check_fallback_coords(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [_validate_lat_lon_pair(p) for p in v]

    @field_validator("fallback_lines")
    @classmethod
    def check_fallback_lines(cls, v: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
        return [[_validate_lat_lon_pair(p) for p in ln] for ln in v]


class ProceduralGeometrySpec(BaseModel):
    """Parameters for mathematically exact procedural KML geometry."""

    kind: Literal[
        "parallel",
        "meridian",
        "polyline",
        "polygon",
        "gap_polygon",
        "focus_ring",
        "distance_callout_line",
    ]
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    lat_min: float | None = Field(default=None, ge=-90.0, le=90.0)
    lat_max: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon_min: float | None = Field(default=None, ge=-180.0, le=180.0)
    lon_max: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_m: float | None = Field(default=None, gt=0.0, le=5_000_000.0)
    rings: int = Field(default=1, ge=1, le=5)
    ring_step_ratio: float = Field(default=1.45, gt=1.0, le=3.0)
    coords: list[tuple[float, float]] = Field(default_factory=list, description="[lat, lon] coordinate list")
    top_layer_id: str | None = Field(default=None, description="Upper/first boundary layer ID for gap_polygon")
    bottom_layer_id: str | None = Field(default=None, description="Lower/second boundary layer ID for gap_polygon")
    top_coords: list[tuple[float, float]] = Field(default_factory=list)
    bottom_coords: list[tuple[float, float]] = Field(default_factory=list)
    tick_length_m: float = Field(default=120.0, ge=0.0, le=50_000.0)
    sample_points: int = Field(default=64, ge=4, le=2048)
    smooth_iterations: int = Field(default=0, ge=0, le=4)

    @field_validator("coords", "top_coords", "bottom_coords")
    @classmethod
    def check_coords(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [_validate_lat_lon_pair(p) for p in v]

    @model_validator(mode="after")
    def validate_kind_fields(self) -> "ProceduralGeometrySpec":
        if self.kind == "parallel":
            if self.lat is None or self.lon_min is None or self.lon_max is None:
                raise ValueError("procedural.kind='parallel' requires lat, lon_min, and lon_max")
            if self.lon_min >= self.lon_max:
                raise ValueError("parallel requires lon_min < lon_max")
        elif self.kind == "meridian":
            if self.lon is None or self.lat_min is None or self.lat_max is None:
                raise ValueError("procedural.kind='meridian' requires lon, lat_min, and lat_max")
            if self.lat_min >= self.lat_max:
                raise ValueError("meridian requires lat_min < lat_max")
        elif self.kind == "focus_ring":
            if self.lat is None or self.lon is None or self.radius_m is None:
                raise ValueError("procedural.kind='focus_ring' requires lat, lon, and radius_m")
        elif self.kind == "polyline":
            if len(self.coords) < 2:
                raise ValueError("procedural.kind='polyline' requires at least 2 [lat, lon] coords")
        elif self.kind == "polygon":
            if len(self.coords) < 3:
                raise ValueError("procedural.kind='polygon' requires at least 3 [lat, lon] coords")
        elif self.kind == "distance_callout_line":
            if len(self.coords) != 2:
                raise ValueError("procedural.kind='distance_callout_line' requires exactly 2 [lat, lon] endpoints")
        elif self.kind == "gap_polygon":
            has_layers = bool(self.top_layer_id and self.bottom_layer_id)
            has_coords = len(self.top_coords) >= 2 and len(self.bottom_coords) >= 2
            if not (has_layers or has_coords):
                raise ValueError(
                    "procedural.kind='gap_polygon' requires either (top_layer_id & bottom_layer_id) "
                    "or (top_coords & bottom_coords)"
                )
        return self


class KmlLayerSpec(BaseModel):
    """Named reusable KML layer declared globally in `episode.json`."""

    name: str
    description: str = ""
    source: Literal["osm_fetch", "procedural"]
    osm: OsmFetchSpec | None = None
    procedural: ProceduralGeometrySpec | None = None
    style: KmlStyleSpec = Field(default_factory=KmlStyleSpec)

    @model_validator(mode="after")
    def validate_source_payload(self) -> "KmlLayerSpec":
        if self.source == "osm_fetch" and self.osm is None:
            raise ValueError("KmlLayerSpec with source='osm_fetch' requires 'osm' block")
        if self.source == "procedural" and self.procedural is None:
            raise ValueError("KmlLayerSpec with source='procedural' requires 'procedural' block")
        return self


class TrackPointSpec(BaseModel):
    """3D Track Point embedded in `.esp` for DaVinci Resolve Fusion pinning."""

    name: str = Field(min_length=1, max_length=64)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    altitude_m: float = Field(default=35.0, ge=-500.0, le=100_000.0)
    label_hint: str = Field(
        default="",
        description="Suggested callout text / flag / archival graphic to pin in Resolve Fusion",
    )


class CameraParams(BaseModel):
    """Unified, strictly validated parameter set for the 8 camera modules."""

    # Primary target / center coordinate (used by most modules)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    target_elevation_m: float = Field(default=30.0, ge=-500.0, le=9000.0)

    # Start / End coordinates (used by fly_to)
    start_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    start_lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    end_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    end_lon: float | None = Field(default=None, ge=-180.0, le=180.0)

    # Altitude controls (meters ASL)
    altitude_m: float | None = Field(default=None, ge=20.0, le=65_000_000.0)
    start_altitude_m: float | None = Field(default=None, ge=20.0, le=65_000_000.0)
    end_altitude_m: float | None = Field(default=None, ge=20.0, le=65_000_000.0)
    cruise_altitude_m: float | None = Field(default=None, ge=20.0, le=65_000_000.0)

    # 9:16 span helper (auto-computes minimum vertical altitude to fit horizontal width)
    span_width_m: float | None = Field(
        default=None,
        gt=10.0,
        le=20_000_000.0,
        description="Optional ground width (m) to guarantee fits cleanly inside 9:16 horizontal safe frame",
    )

    # Orientation controls (degrees; tilt 0 = straight down nadir, 90 = horizon)
    tilt: float = Field(default=0.0, ge=0.0, le=89.0)
    start_tilt: float | None = Field(default=None, ge=0.0, le=89.0)
    end_tilt: float | None = Field(default=None, ge=0.0, le=89.0)
    heading: float = Field(default=0.0, ge=-360.0, le=720.0)
    start_heading: float | None = Field(default=None, ge=-360.0, le=720.0)
    end_heading: float | None = Field(default=None, ge=-360.0, le=720.0)
    roll: float = Field(default=0.0, ge=-45.0, le=45.0)
    fov: float | None = Field(default=None, ge=12.0, le=90.0, description="Vertical FOV override in degrees")

    # Orbit controls (orbit_poi)
    radius_m: float | None = Field(default=None, gt=20.0, le=500_000.0)
    start_azimuth_deg: float = Field(default=200.0, ge=-360.0, le=720.0)
    sweep_deg: float = Field(default=65.0, ge=-360.0, le=360.0)

    # Low-altitude tilt controls (low_altitude_tilt)
    start_distance_m: float | None = Field(default=None, gt=20.0, le=50_000.0)
    end_distance_m: float | None = Field(default=None, gt=20.0, le=50_000.0)
    approach_azimuth_deg: float | None = Field(default=None, ge=-360.0, le=720.0)

    # Path trace controls (border_trace)
    kml_layer_id: str | None = Field(default=None, description="Named KML polyline layer to follow")
    waypoints: list[tuple[float, float]] = Field(default_factory=list, description="Inline [lat, lon] waypoints")
    reverse_path: bool = Field(default=False)
    look_ahead_m: float = Field(default=450.0, ge=50.0, le=100_000.0)
    camera_back_offset_m: float = Field(default=650.0, ge=0.0, le=100_000.0)
    lateral_offset_m: float = Field(default=0.0, ge=-50_000.0, le=50_000.0)

    # Drift / subtle motion controls (hold_drift, top_down_reveal)
    drift_distance_m: float = Field(default=0.0, ge=0.0, le=200_000.0)
    drift_bearing_deg: float = Field(default=90.0, ge=-360.0, le=720.0)
    zoom_factor: float = Field(default=1.0, gt=0.1, le=10.0)

    # Easing, sampling & safe-zone controls
    easing: EasingName = "ease_in_out"
    safe_zone_bias_y: float | None = Field(
        default=None,
        ge=0.0,
        le=0.25,
        description="Per-scene override for 9:16 upper-middle safe-zone shift",
    )
    keyframe_step_frames: int | None = Field(
        default=None,
        ge=1,
        le=30,
        description=(
            "Optional fixed sampling interval (frames) for curved paths; "
            "None (default) selects adaptive sparse keyframes"
        ),
    )

    @field_validator("waypoints")
    @classmethod
    def check_waypoints(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [_validate_lat_lon_pair(p) for p in v]


class ResolveNotesSpec(BaseModel):
    """Editorial cues for DaVinci Resolve Free handoff (`edit_sheet.md`)."""

    callout_text: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    effects: list[str] = Field(default_factory=list)
    transitions: str = ""
    sfx_cues: list[str] = Field(default_factory=list)
    archival_placement: str = ""


class SceneSpec(BaseModel):
    """One modular narrative/camera scene in an episode."""

    id: str
    name: str
    duration_sec: float = Field(gt=0.5, le=120.0)
    vo_lines: list[str] = Field(min_length=1)
    camera_module: CameraModuleName
    camera_params: CameraParams
    mood: MoodPresetName = "crisp_documentary"
    transition_in: Literal["cut", "smooth"] = "cut"
    active_kml_layers: list[str] = Field(default_factory=list)
    clean_plate_reveal: bool = Field(
        default=False,
        description="If true, also compile an identical-camera clean-plate .esp with zero KML overlays",
    )
    track_points: list[TrackPointSpec] = Field(default_factory=list)
    archival_queries: list[str] = Field(default_factory=list)
    resolve_notes: ResolveNotesSpec = Field(default_factory=ResolveNotesSpec)

    @field_validator("id")
    @classmethod
    def check_id(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError(f"Scene id {v!r} must match ^[a-z0-9][a-z0-9_-]*$")
        return v

    @field_validator("vo_lines", mode="before")
    @classmethod
    def coerce_vo_lines(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [v]
        return v

    @model_validator(mode="after")
    def validate_module_params(self) -> "SceneSpec":
        p = self.camera_params
        mod = self.camera_module
        if mod in {"globe_dive", "orbit_poi", "top_down_reveal", "low_altitude_tilt", "pullback_reveal", "hold_drift"}:
            if p.lat is None or p.lon is None:
                raise ValueError(f"Scene '{self.id}' ({mod}) requires camera_params.lat and camera_params.lon")
        elif mod == "fly_to":
            if None in (p.start_lat, p.start_lon, p.end_lat, p.end_lon):
                raise ValueError(
                    f"Scene '{self.id}' (fly_to) requires start_lat, start_lon, end_lat, and end_lon"
                )
        elif mod == "border_trace":
            if not p.kml_layer_id and len(p.waypoints) < 2:
                raise ValueError(
                    f"Scene '{self.id}' (border_trace) requires either kml_layer_id or >=2 waypoints"
                )
        return self


class FactEntry(BaseModel):
    """Single verified historical/geographical fact for the episode dossier."""

    date_or_metric: str
    claim: str
    source: str


class FactDossier(BaseModel):
    """Verified facts, historical timeline, and primary references."""

    summary: str = ""
    facts: list[FactEntry] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class EpisodeManifest(BaseModel):
    """Single deterministic contract between Story Director Prompt and geo-shorts CLI."""

    schema_version: str = Field(default="1.0")
    slug: str
    title: str
    subtitle: str | None = None
    width: int = Field(default=1080, ge=360, le=7680)
    height: int = Field(default=1920, ge=360, le=7680)
    fps: int = Field(default=30, ge=15, le=120)
    handle_frames: int = Field(default=15, ge=0, le=120)
    export_master_esp: bool = True
    export_esb_bundles: bool = True
    safe_zone_bias_y: float = Field(default=0.08, ge=0.0, le=0.25)
    fact_dossier: FactDossier | None = None
    kml_layers: dict[str, KmlLayerSpec] = Field(default_factory=dict)
    scenes: list[SceneSpec] = Field(min_length=1)

    @field_validator("slug")
    @classmethod
    def check_slug(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError(f"Episode slug {v!r} must match ^[a-z0-9][a-z0-9_-]*$")
        return v

    @model_validator(mode="before")
    @classmethod
    def normalize_kml_layers(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("kml_layers"), list):
            normalized: dict[str, Any] = {}
            for item in data["kml_layers"]:
                if not isinstance(item, dict) or "id" not in item:
                    raise ValueError("List-form kml_layers entries must each contain an 'id' key")
                item_copy = dict(item)
                layer_id = item_copy.pop("id")
                normalized[layer_id] = item_copy
            data = dict(data)
            data["kml_layers"] = normalized
        return data

    @model_validator(mode="after")
    def validate_cross_references(self) -> "EpisodeManifest":
        # Validate layer IDs & procedural gap_polygon references
        for layer_id, layer in self.kml_layers.items():
            if not SLUG_RE.match(layer_id):
                raise ValueError(f"KML layer id {layer_id!r} must match ^[a-z0-9][a-z0-9_-]*$")
            if layer.procedural and layer.procedural.kind == "gap_polygon":
                for ref_field in ("top_layer_id", "bottom_layer_id"):
                    ref_id = getattr(layer.procedural, ref_field)
                    if ref_id and ref_id not in self.kml_layers:
                        raise ValueError(
                            f"KML layer '{layer_id}' references unknown {ref_field}='{ref_id}'"
                        )

        seen_scene_ids: set[str] = set()
        for scene in self.scenes:
            if scene.id in seen_scene_ids:
                raise ValueError(f"Duplicate scene id: '{scene.id}'")
            seen_scene_ids.add(scene.id)

            for layer_id in scene.active_kml_layers:
                if layer_id not in self.kml_layers:
                    raise ValueError(
                        f"Scene '{scene.id}' references undeclared KML layer '{layer_id}'"
                    )

            if scene.camera_params.kml_layer_id and scene.camera_params.kml_layer_id not in self.kml_layers:
                raise ValueError(
                    f"Scene '{scene.id}' camera_params.kml_layer_id='{scene.camera_params.kml_layer_id}' "
                    "is not declared in kml_layers"
                )

        return self

    @property
    def total_duration_sec(self) -> float:
        return round(sum(s.duration_sec for s in self.scenes), 3)

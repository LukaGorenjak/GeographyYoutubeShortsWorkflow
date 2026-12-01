"""Free OpenStreetMap (Overpass / OSM 0.6 / Nominatim) & Natural Earth GIS fetcher with disk cache."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Polygon, box, shape
from shapely.ops import linemerge, unary_union

from geo_shorts.schema import OsmFetchSpec

USER_AGENT = "geo-shorts/0.1.0 (https://github.com/local/geo-shorts; documentary-map-builder)"
OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
OSM_API_MAP_URL = "https://api.openstreetmap.org/api/0.6/map.json"
OSM_API_BASE_URL = "https://api.openstreetmap.org/api/0.6"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_LOOKUP_URL = "https://nominatim.openstreetmap.org/lookup"
NATURAL_EARTH_BORDERS_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
    "ne_10m_admin_0_boundary_lines_land.geojson"
)


@dataclass
class ResolvedGeometry:
    """Normalized geographic geometry in internal `(lat, lon)` tuple lists."""

    layer_id: str
    name: str
    lines: list[list[tuple[float, float]]] = field(default_factory=list)
    polygons: list[list[tuple[float, float]]] = field(default_factory=list)
    source_note: str = ""

    @property
    def primary_polyline(self) -> list[tuple[float, float]]:
        """Longest line or polygon exterior ring, useful for `border_trace` or `gap_polygon`."""
        candidates = self.lines + self.polygons
        if not candidates:
            return []
        return max(candidates, key=len)


def chaikin_smooth(
    coords: list[tuple[float, float]], iterations: int = 1, closed: bool = False
) -> list[tuple[float, float]]:
    """Apply Chaikin corner-cutting smoothing to a `[lat, lon]` polyline or ring."""
    pts = list(coords)
    if iterations <= 0 or len(pts) < 3:
        return pts
    for _ in range(iterations):
        if closed:
            ring = pts[:-1] if pts[0] == pts[-1] else pts
            new_pts: list[tuple[float, float]] = []
            n = len(ring)
            for i in range(n):
                p0 = ring[i]
                p1 = ring[(i + 1) % n]
                new_pts.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                new_pts.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
            new_pts.append(new_pts[0])
            pts = new_pts
        else:
            new_pts = [pts[0]]
            for i in range(len(pts) - 1):
                p0, p1 = pts[i], pts[i + 1]
                new_pts.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                new_pts.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
            new_pts.append(pts[-1])
            pts = new_pts
    return pts


def _meters_to_deg(meters: float, ref_lat: float = 45.0) -> float:
    if meters <= 0.0:
        return 0.0
    m_per_deg = 111_132.0 * max(0.2, math.cos(math.radians(ref_lat)))
    return meters / m_per_deg


def _cache_key(spec: OsmFetchSpec) -> str:
    payload = spec.model_dump_json(exclude={"fallback_coords", "fallback_geometry_type"})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def _extract_lines_and_polys_from_geojson(
    geojson: dict[str, Any],
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    """Extract `(lines, polygons)` in `(lat, lon)` order from a GeoJSON geometry object."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates", [])
    lines: list[list[tuple[float, float]]] = []
    polys: list[list[tuple[float, float]]] = []

    if gtype == "LineString":
        lines.append([(float(c[1]), float(c[0])) for c in coords])
    elif gtype == "MultiLineString":
        for ls in coords:
            lines.append([(float(c[1]), float(c[0])) for c in ls])
    elif gtype == "Polygon":
        if coords:
            polys.append([(float(c[1]), float(c[0])) for c in coords[0]])
    elif gtype == "MultiPolygon":
        for poly in coords:
            if poly:
                polys.append([(float(c[1]), float(c[0])) for c in poly[0]])
    elif gtype == "GeometryCollection":
        for geom in geojson.get("geometries", []):
            l2, p2 = _extract_lines_and_polys_from_geojson(geom)
            lines.extend(l2)
            polys.extend(p2)
    return lines, polys


def _merge_and_clip_shapely(
    raw_lines: list[LineString],
    raw_polys: list[Polygon],
    bbox: tuple[float, float, float, float] | None,
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    clip_box = box(bbox[1], bbox[0], bbox[3], bbox[2]) if bbox is not None else None
    out_lines: list[list[tuple[float, float]]] = []
    out_polys: list[list[tuple[float, float]]] = []

    if raw_polys:
        merged_poly = unary_union(raw_polys)
        if clip_box is not None:
            merged_poly = merged_poly.intersection(clip_box)
        polys_iter = (
            [merged_poly]
            if isinstance(merged_poly, Polygon)
            else list(merged_poly.geoms)
            if isinstance(merged_poly, MultiPolygon)
            else []
        )
        for p in polys_iter:
            if p.is_empty:
                continue
            out_polys.append([(float(y), float(x)) for x, y in p.exterior.coords])

    if raw_lines:
        merged_lines = linemerge(unary_union(raw_lines))
        if clip_box is not None:
            merged_lines = merged_lines.intersection(clip_box)
        lines_iter: list[LineString] = []
        if isinstance(merged_lines, LineString):
            lines_iter = [merged_lines]
        elif isinstance(merged_lines, MultiLineString):
            lines_iter = list(merged_lines.geoms)
        elif hasattr(merged_lines, "geoms"):
            lines_iter = [g for g in merged_lines.geoms if isinstance(g, LineString)]
        lines_iter.sort(key=lambda ls: ls.length, reverse=True)
        for ls in lines_iter:
            if ls.is_empty or len(ls.coords) < 2:
                continue
            out_lines.append([(float(y), float(x)) for x, y in ls.coords])

    return out_lines, out_polys


def _build_overpass_query(spec: OsmFetchSpec) -> str:
    if spec.query_type == "overpass_raw" and spec.overpass_ql:
        return spec.overpass_ql

    bbox_str = ""
    if spec.bbox is not None:
        s, w, n, e = spec.bbox
        bbox_str = f"({s},{w},{n},{e})"

    if spec.osm_id is not None:
        osm_t = spec.osm_type or ("way" if spec.query_type == "landmark_polygon" else "relation")
        return f"[out:json][timeout:20];({osm_t}({spec.osm_id}););out geom;"

    if spec.query_type == "international_border":
        lvl = spec.admin_level or 2
        return (
            f"[out:json][timeout:20];"
            f'(way["boundary"="administrative"]["admin_level"="{lvl}"]{bbox_str};'
            f'relation["boundary"="administrative"]["admin_level"="{lvl}"]{bbox_str};);'
            f"out geom;"
        )

    if spec.query_type == "admin_boundary":
        lvl = spec.admin_level or 4
        return (
            f"[out:json][timeout:20];"
            f'(way["boundary"="administrative"]["admin_level"="{lvl}"]{bbox_str};);'
            f"out geom;"
        )

    if spec.query_type == "waterway":
        name_filter = f'["name"~"{spec.name}",i]' if spec.name else ""
        return (
            f"[out:json][timeout:20];"
            f'(way["waterway"]{name_filter}{bbox_str};'
            f'way["natural"="water"]{name_filter}{bbox_str};'
            f'relation["natural"="water"]{name_filter}{bbox_str};);'
            f"out geom;"
        )

    if spec.query_type == "landmark_polygon":
        name_filter = f'["name"~"{spec.name}",i]' if spec.name else ""
        return (
            f"[out:json][timeout:20];"
            f'(way["historic"]{name_filter}{bbox_str};'
            f'way["building"]{name_filter}{bbox_str};'
            f'relation["historic"]{name_filter}{bbox_str};);'
            f"out geom;"
        )

    raise ValueError(f"Unsupported Overpass query_type: {spec.query_type!r}")


def _parse_overpass_elements(
    data: dict[str, Any],
    spec: OsmFetchSpec,
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    raw_lines: list[LineString] = []
    raw_polys: list[Polygon] = []
    prefer_poly = spec.query_type == "landmark_polygon"

    def add_geom_points(geom_list: list[dict[str, float]]) -> None:
        if len(geom_list) < 2:
            return
        xy = [(float(pt["lon"]), float(pt["lat"])) for pt in geom_list]
        is_closed = len(xy) >= 4 and (
            abs(xy[0][0] - xy[-1][0]) < 1e-6 and abs(xy[0][1] - xy[-1][1]) < 1e-6
        )
        if prefer_poly and is_closed:
            poly = Polygon(xy)
            if poly.is_valid and not poly.is_empty:
                raw_polys.append(poly)
                return
        raw_lines.append(LineString(xy))

    for el in data.get("elements", []):
        etype = el.get("type")
        if etype == "way" and "geometry" in el:
            add_geom_points(el["geometry"])
        elif etype == "relation" and "members" in el:
            for mem in el["members"]:
                if mem.get("type") == "way" and "geometry" in mem:
                    add_geom_points(mem["geometry"])

    return _merge_and_clip_shapely(raw_lines, raw_polys, spec.bbox)


def _query_nominatim(
    spec: OsmFetchSpec, timeout_sec: float = 12.0
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    headers = {"User-Agent": USER_AGENT}
    if spec.osm_id is not None and spec.osm_type is not None:
        prefix = {"node": "N", "way": "W", "relation": "R"}[spec.osm_type]
        resp = requests.get(
            NOMINATIM_LOOKUP_URL,
            params={"osm_ids": f"{prefix}{spec.osm_id}", "format": "jsonv2", "polygon_geojson": 1},
            headers=headers,
            timeout=timeout_sec,
        )
    else:
        params: dict[str, Any] = {
            "q": spec.name or "",
            "format": "jsonv2",
            "polygon_geojson": 1,
            "limit": 3,
        }
        if spec.bbox is not None:
            s, w, n, e = spec.bbox
            params["viewbox"] = f"{w},{n},{e},{s}"
            params["bounded"] = 1
        resp = requests.get(NOMINATIM_SEARCH_URL, params=params, headers=headers, timeout=timeout_sec)

    resp.raise_for_status()
    items = resp.json()
    for item in items:
        gj = item.get("geojson")
        if gj and gj.get("type") in {
            "Polygon",
            "MultiPolygon",
            "LineString",
            "MultiLineString",
            "GeometryCollection",
        }:
            return _extract_lines_and_polys_from_geojson(gj)
    return [], []


def _query_overpass(
    spec: OsmFetchSpec, timeout_sec: float = 8.0
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    ql = _build_overpass_query(spec)
    headers = {"User-Agent": USER_AGENT}
    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            resp = requests.post(endpoint, data={"data": ql}, headers=headers, timeout=timeout_sec)
            resp.raise_for_status()
            return _parse_overpass_elements(resp.json(), spec)
        except Exception as exc:
            last_err = exc
            continue
    if last_err:
        raise last_err
    return [], []


def _query_osm_api_v06(
    spec: OsmFetchSpec, timeout_sec: float = 15.0
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    """Query official OSM v0.6 REST API (`map.json` or `way/<id>/full.json`) as a fast Overpass alternative."""
    headers = {"User-Agent": USER_AGENT}
    if spec.osm_id is not None and spec.osm_type in ("way", "relation"):
        url = f"{OSM_API_BASE_URL}/{spec.osm_type}/{spec.osm_id}/full.json"
        resp = requests.get(url, headers=headers, timeout=timeout_sec)
        resp.raise_for_status()
        data = resp.json()
    elif spec.bbox is not None:
        s, w, n, e = spec.bbox
        # OSM 0.6 map API caps bbox area at 0.25 sq degrees
        if (n - s) * (e - w) > 0.24:
            return [], []
        resp = requests.get(
            OSM_API_MAP_URL,
            params={"bbox": f"{w},{s},{e},{n}"},
            headers=headers,
            timeout=timeout_sec,
        )
        resp.raise_for_status()
        data = resp.json()
    else:
        return [], []

    els = data.get("elements", [])
    nodes = {el["id"]: (float(el["lon"]), float(el["lat"])) for el in els if el.get("type") == "node"}
    ways = {el["id"]: el for el in els if el.get("type") == "way"}

    selected_way_ids: set[int] = set()
    prefer_poly = spec.query_type == "landmark_polygon"

    if spec.osm_id is not None and spec.osm_type == "way" and spec.osm_id in ways:
        selected_way_ids.add(spec.osm_id)
    elif spec.query_type in ("international_border", "admin_boundary"):
        lvl = str(spec.admin_level or (2 if spec.query_type == "international_border" else 4))
        for el in els:
            tags = el.get("tags", {})
            if tags.get("boundary") == "administrative" and str(tags.get("admin_level")) == lvl:
                if el.get("type") == "way":
                    selected_way_ids.add(el["id"])
                elif el.get("type") == "relation":
                    for mem in el.get("members", []):
                        if mem.get("type") == "way" and mem.get("ref") in ways:
                            selected_way_ids.add(mem["ref"])
    elif spec.query_type == "waterway":
        target_name = (spec.name or "").lower()
        for wid, w_el in ways.items():
            tags = w_el.get("tags", {})
            if "waterway" in tags or tags.get("natural") == "water":
                if not target_name or target_name in str(tags.get("name", "")).lower():
                    selected_way_ids.add(wid)
    elif spec.query_type == "landmark_polygon":
        target_name = (spec.name or "").lower()
        for wid, w_el in ways.items():
            tags = w_el.get("tags", {})
            if target_name and target_name in str(tags.get("name", "")).lower():
                if any(k in tags for k in ("historic", "building", "place", "tourism", "leisure")):
                    selected_way_ids.add(wid)

    raw_lines: list[LineString] = []
    raw_polys: list[Polygon] = []
    for wid in sorted(selected_way_ids):
        pts = [nodes[nid] for nid in ways[wid].get("nodes", []) if nid in nodes]
        if len(pts) < 2:
            continue
        is_closed = len(pts) >= 4 and (
            abs(pts[0][0] - pts[-1][0]) < 1e-6 and abs(pts[0][1] - pts[-1][1]) < 1e-6
        )
        if prefer_poly and is_closed:
            poly = Polygon(pts)
            if poly.is_valid and not poly.is_empty:
                raw_polys.append(poly)
                continue
        raw_lines.append(LineString(pts))

    return _merge_and_clip_shapely(raw_lines, raw_polys, spec.bbox)


def _query_natural_earth_borders(
    spec: OsmFetchSpec,
    cache_dir: Path,
    timeout_sec: float = 20.0,
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    """Fetch & locally cache Natural Earth 10m land international borders clipped to `spec.bbox`."""
    if spec.query_type != "international_border" or spec.bbox is None:
        return [], []
    ne_cache = cache_dir / "ne_10m_admin_0_boundary_lines_land.geojson"
    if not ne_cache.is_file():
        resp = requests.get(
            NATURAL_EARTH_BORDERS_URL,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout_sec,
        )
        resp.raise_for_status()
        ne_cache.write_bytes(resp.content)

    gj = json.loads(ne_cache.read_text(encoding="utf-8"))
    s, w, n, e = spec.bbox
    clip_box = box(w, s, e, n)
    raw_lines: list[LineString] = []
    for feat in gj.get("features", []):
        geom = shape(feat["geometry"])
        if not geom.intersects(clip_box):
            continue
        clipped = geom.intersection(clip_box)
        if isinstance(clipped, LineString):
            raw_lines.append(clipped)
        elif isinstance(clipped, MultiLineString):
            raw_lines.extend(list(clipped.geoms))
    return _merge_and_clip_shapely(raw_lines, [], spec.bbox)


def _postprocess_geometry(
    lines: list[list[tuple[float, float]]],
    polys: list[list[tuple[float, float]]],
    spec: OsmFetchSpec,
) -> tuple[list[list[tuple[float, float]]], list[list[tuple[float, float]]]]:
    ref_lat = (
        0.5 * (spec.bbox[0] + spec.bbox[2])
        if spec.bbox
        else (lines[0][0][0] if lines else (polys[0][0][0] if polys else 45.0))
    )
    tol_deg = _meters_to_deg(spec.simplify_tolerance_m, ref_lat)

    final_lines: list[list[tuple[float, float]]] = []
    for ln in lines:
        pts = ln
        if tol_deg > 0.0 and len(pts) > 2:
            ls = LineString([(lon, lat) for lat, lon in pts]).simplify(tol_deg, preserve_topology=True)
            pts = [(float(y), float(x)) for x, y in ls.coords]
        if spec.smooth_iterations > 0:
            pts = chaikin_smooth(pts, iterations=spec.smooth_iterations, closed=False)
        if len(pts) >= 2:
            final_lines.append(pts)

    final_polys: list[list[tuple[float, float]]] = []
    for poly in polys:
        pts = poly
        if tol_deg > 0.0 and len(pts) > 4:
            p = Polygon([(lon, lat) for lat, lon in pts]).simplify(tol_deg, preserve_topology=True)
            if isinstance(p, Polygon) and not p.is_empty:
                pts = [(float(y), float(x)) for x, y in p.exterior.coords]
        if spec.smooth_iterations > 0:
            pts = chaikin_smooth(pts, iterations=spec.smooth_iterations, closed=True)
        if len(pts) >= 3:
            if pts[0] != pts[-1]:
                pts.append(pts[0])
            final_polys.append(pts)

    return final_lines, final_polys


def fetch_osm_layer(
    layer_id: str,
    name: str,
    spec: OsmFetchSpec,
    cache_dir: Path,
    offline: bool = False,
) -> ResolvedGeometry:
    """Resolve an `osm_fetch` layer via cache -> Nominatim/OSM 0.6/Overpass/Natural Earth -> fallback."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{layer_id}_{_cache_key(spec)}.json"

    if cache_file.is_file():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        lines = [[(float(p[0]), float(p[1])) for p in ln] for ln in cached.get("lines", [])]
        polys = [[(float(p[0]), float(p[1])) for p in pl] for pl in cached.get("polygons", [])]
        if lines or polys:
            lines, polys = _postprocess_geometry(lines, polys, spec)
            return ResolvedGeometry(
                layer_id=layer_id,
                name=name,
                lines=lines,
                polygons=polys,
                source_note=f"cache ({cached.get('origin', 'osm')})",
            )

    fallback_reason = "fallback (offline mode)"
    if not offline:
        lines: list[list[tuple[float, float]]] = []
        polys: list[list[tuple[float, float]]] = []
        origin = ""
        last_err: Exception | None = None

        # Strategy chain ordered for reliability and precision
        attempts: list[tuple[str, Any]] = []
        if spec.query_type == "nominatim" or (
            spec.query_type == "landmark_polygon" and (spec.osm_id is not None or spec.name)
        ):
            attempts.append(("osm_nominatim", lambda: _query_nominatim(spec)))
            attempts.append(("osm_api_v06", lambda: _query_osm_api_v06(spec)))
            attempts.append(("osm_overpass", lambda: _query_overpass(spec)))
        else:
            attempts.append(("osm_api_v06", lambda: _query_osm_api_v06(spec)))
            attempts.append(("osm_overpass", lambda: _query_overpass(spec)))
            if spec.query_type == "international_border":
                attempts.append(
                    ("natural_earth_10m", lambda: _query_natural_earth_borders(spec, cache_dir))
                )

        for label, fn in attempts:
            try:
                lines, polys = fn()
                if lines or polys:
                    origin = label
                    break
            except Exception as exc:
                last_err = exc
                continue

        if lines or polys:
            cache_file.write_text(
                json.dumps({"origin": origin, "lines": lines, "polygons": polys}, indent=2),
                encoding="utf-8",
            )
            lines, polys = _postprocess_geometry(lines, polys, spec)
            return ResolvedGeometry(
                layer_id=layer_id,
                name=name,
                lines=lines,
                polygons=polys,
                source_note=origin,
            )
        fallback_reason = (
            f"fallback after GIS error ({type(last_err).__name__})"
            if last_err
            else "fallback (empty GIS response)"
        )

    # Graceful inline coordinate fallback
    if spec.fallback_coords:
        pts = list(spec.fallback_coords)
        if spec.fallback_geometry_type == "polygon":
            if pts[0] != pts[-1]:
                pts.append(pts[0])
            lines, polys = _postprocess_geometry([], [pts], spec)
        else:
            lines, polys = _postprocess_geometry([pts], [], spec)
        return ResolvedGeometry(
            layer_id=layer_id,
            name=name,
            lines=lines,
            polygons=polys,
            source_note=fallback_reason,
        )

    raise RuntimeError(
        f"Layer '{layer_id}' could not be fetched from OSM ({fallback_reason}) and has no fallback_coords"
    )

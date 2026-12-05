"""Geometry-only dual-stroke glowing KML 2.2 builder (zero pushpins, zero baked text)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from geo_shorts.kml.gis_fetch import ResolvedGeometry, fetch_osm_layer
from geo_shorts.kml.procedural import generate_procedural_layer
from geo_shorts.schema import EpisodeManifest, KmlLayerSpec, KmlStyleSpec

KML_NS = "http://www.opengis.net/kml/2.2"


def hex_to_kml_aabbggrr(hex_color: str, opacity: float) -> str:
    """Convert CSS `#RRGGBB` + opacity `[0..1]` into KML `aabbggrr` hex string."""
    clean = hex_color.lstrip("#")
    r, g, b = clean[0:2], clean[2:4], clean[4:6]
    a = f"{int(round(max(0.0, min(1.0, opacity)) * 255)):02x}"
    return f"{a}{b}{g}{r}".lower()


def _format_coords(points: list[tuple[float, float]], altitude_m: float) -> str:
    """Format internal `(lat, lon)` tuples into KML `lon,lat,alt` tuples."""
    return " ".join(f"{lon:.7f},{lat:.7f},{altitude_m:.1f}" for lat, lon in points)


def _add_style_elements(doc_el: ET.Element, layer_id: str, style: KmlStyleSpec) -> tuple[str, str]:
    """Emit dual-stroke outer glow/casing + inner crisp KML `<Style>` definitions."""
    outer_id = f"{layer_id}_outer"
    inner_id = f"{layer_id}_inner"

    # Outer glow / casing style (line only, zero fill, zero label)
    if style.glow_enabled:
        st_outer = ET.SubElement(doc_el, "Style", id=outer_id)
        ls_outer = ET.SubElement(st_outer, "LineStyle")
        ET.SubElement(ls_outer, "color").text = hex_to_kml_aabbggrr(style.glow_color, style.glow_opacity)
        ET.SubElement(ls_outer, "width").text = f"{style.line_width * style.glow_width_multiplier:.2f}"
        lbl_o = ET.SubElement(st_outer, "LabelStyle")
        ET.SubElement(lbl_o, "scale").text = "0"

    # Primary inner line + optional polygon fill style
    st_inner = ET.SubElement(doc_el, "Style", id=inner_id)
    ls_inner = ET.SubElement(st_inner, "LineStyle")
    ET.SubElement(ls_inner, "color").text = hex_to_kml_aabbggrr(style.line_color, style.line_opacity)
    ET.SubElement(ls_inner, "width").text = f"{style.line_width:.2f}"

    if style.fill_color is not None:
        ps = ET.SubElement(st_inner, "PolyStyle")
        ET.SubElement(ps, "color").text = hex_to_kml_aabbggrr(style.fill_color, style.fill_opacity)
        ET.SubElement(ps, "fill").text = "1"
        ET.SubElement(ps, "outline").text = "1"
    else:
        ps = ET.SubElement(st_inner, "PolyStyle")
        ET.SubElement(ps, "fill").text = "0"
        ET.SubElement(ps, "outline").text = "1"

    lbl_i = ET.SubElement(st_inner, "LabelStyle")
    ET.SubElement(lbl_i, "scale").text = "0"

    return outer_id, inner_id


def _append_layer_folder(
    doc_el: ET.Element,
    layer_id: str,
    spec: KmlLayerSpec,
    geom: ResolvedGeometry,
) -> None:
    """Append a geometry-only `<Folder>` for one layer to a KML `<Document>`."""
    style = spec.style
    outer_id, inner_id = _add_style_elements(doc_el, layer_id, style)
    folder = ET.SubElement(doc_el, "Folder")
    ET.SubElement(folder, "name").text = spec.name
    if spec.description:
        ET.SubElement(folder, "description").text = spec.description

    alt_mode = "relativeToGround" if style.altitude_m > 0.0 else "clampToGround"
    extrude_flag = "1" if (style.extrude and style.altitude_m > 0.0) else "0"

    # 1. Outer glow/casing pass rendered first so inner crisp line sits cleanly on top
    if style.glow_enabled:
        hole_rings = [h for hlist in geom.polygon_holes for h in hlist]
        stroke_paths = list(geom.lines) + list(geom.polygons) + hole_rings
        for idx, pts in enumerate(stroke_paths, start=1):
            pm = ET.SubElement(folder, "Placemark")
            ET.SubElement(pm, "name").text = f"{layer_id}_casing_{idx}"
            ET.SubElement(pm, "styleUrl").text = f"#{outer_id}"
            ls = ET.SubElement(pm, "LineString")
            ET.SubElement(ls, "tessellate").text = "1"
            ET.SubElement(ls, "extrude").text = extrude_flag
            ET.SubElement(ls, "altitudeMode").text = alt_mode
            ET.SubElement(ls, "coordinates").text = _format_coords(pts, style.altitude_m)

    # 2. Primary crisp lines
    for idx, pts in enumerate(geom.lines, start=1):
        pm = ET.SubElement(folder, "Placemark")
        ET.SubElement(pm, "name").text = f"{layer_id}_line_{idx}"
        ET.SubElement(pm, "styleUrl").text = f"#{inner_id}"
        ls = ET.SubElement(pm, "LineString")
        ET.SubElement(ls, "tessellate").text = "1"
        ET.SubElement(ls, "extrude").text = extrude_flag
        ET.SubElement(ls, "altitudeMode").text = alt_mode
        ET.SubElement(ls, "coordinates").text = _format_coords(pts, style.altitude_m)

    # 3. Shaded polygons (with optional interior holes for counter-enclaves)
    for idx, ring in enumerate(geom.polygons, start=1):
        closed_ring = list(ring)
        if closed_ring[0] != closed_ring[-1]:
            closed_ring.append(closed_ring[0])
        pm = ET.SubElement(folder, "Placemark")
        ET.SubElement(pm, "name").text = f"{layer_id}_poly_{idx}"
        ET.SubElement(pm, "styleUrl").text = f"#{inner_id}"
        poly_el = ET.SubElement(pm, "Polygon")
        ET.SubElement(poly_el, "tessellate").text = "1"
        ET.SubElement(poly_el, "extrude").text = extrude_flag
        ET.SubElement(poly_el, "altitudeMode").text = alt_mode
        outer_b = ET.SubElement(poly_el, "outerBoundaryIs")
        lr = ET.SubElement(outer_b, "LinearRing")
        ET.SubElement(lr, "coordinates").text = _format_coords(closed_ring, style.altitude_m)
        holes = geom.polygon_holes[idx - 1] if idx - 1 < len(geom.polygon_holes) else []
        for hole in holes:
            if len(hole) < 3:
                continue
            h_ring = list(hole)
            if h_ring[0] != h_ring[-1]:
                h_ring.append(h_ring[0])
            inner_b = ET.SubElement(poly_el, "innerBoundaryIs")
            hlr = ET.SubElement(inner_b, "LinearRing")
            ET.SubElement(hlr, "coordinates").text = _format_coords(h_ring, style.altitude_m)


def _write_kml_document(doc_name: str, items: list[tuple[str, KmlLayerSpec, ResolvedGeometry]], out_path: Path) -> Path:
    ET.register_namespace("", KML_NS)
    kml_el = ET.Element(f"{{{KML_NS}}}kml")
    doc_el = ET.SubElement(kml_el, "Document")
    ET.SubElement(doc_el, "name").text = doc_name

    for layer_id, spec, geom in items:
        _append_layer_folder(doc_el, layer_id, spec, geom)

    tree = ET.ElementTree(kml_el)
    ET.indent(tree, space="  ")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    return out_path


def resolve_all_kml_layers(
    manifest: EpisodeManifest,
    cache_dir: Path,
    offline: bool = False,
) -> dict[str, ResolvedGeometry]:
    """Resolve all OSM and procedural layers in topological order (gap_polygon last)."""
    resolved: dict[str, ResolvedGeometry] = {}

    # Pass 1: OSM fetches and independent procedural layers
    deferred: list[tuple[str, KmlLayerSpec]] = []
    for layer_id, spec in manifest.kml_layers.items():
        if spec.source == "osm_fetch":
            assert spec.osm is not None
            resolved[layer_id] = fetch_osm_layer(
                layer_id=layer_id,
                name=spec.name,
                spec=spec.osm,
                cache_dir=cache_dir,
                offline=offline,
            )
        else:
            assert spec.procedural is not None
            if spec.procedural.kind == "gap_polygon" and spec.procedural.top_layer_id:
                deferred.append((layer_id, spec))
            else:
                resolved[layer_id] = generate_procedural_layer(
                    layer_id=layer_id,
                    name=spec.name,
                    spec=spec.procedural,
                    resolved_layers=resolved,
                )

    # Pass 2: Dependent procedural layers (e.g., gap_polygon between OSM border and parallel)
    for layer_id, spec in deferred:
        assert spec.procedural is not None
        resolved[layer_id] = generate_procedural_layer(
            layer_id=layer_id,
            name=spec.name,
            spec=spec.procedural,
            resolved_layers=resolved,
        )

    return resolved


def build_episode_kmls(
    manifest: EpisodeManifest,
    kml_out_dir: Path,
    cache_dir: Path,
    offline: bool = False,
) -> tuple[dict[str, ResolvedGeometry], dict[str, Path], dict[str, Path]]:
    """Resolve and write individual layer `.kml` files and per-scene bundled `.kml` files."""
    resolved = resolve_all_kml_layers(manifest, cache_dir=cache_dir, offline=offline)

    layers_dir = kml_out_dir / "layers"
    scenes_dir = kml_out_dir / "scenes"
    layers_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir.mkdir(parents=True, exist_ok=True)

    layer_paths: dict[str, Path] = {}
    for layer_id, spec in manifest.kml_layers.items():
        out_p = layers_dir / f"{layer_id}.kml"
        _write_kml_document(spec.name, [(layer_id, spec, resolved[layer_id])], out_p)
        layer_paths[layer_id] = out_p

    scene_paths: dict[str, Path] = {}
    for idx, scene in enumerate(manifest.scenes, start=1):
        if not scene.active_kml_layers:
            continue
        bundle_items = [
            (lid, manifest.kml_layers[lid], resolved[lid])
            for lid in scene.active_kml_layers
        ]
        out_p = scenes_dir / f"{idx:02d}_{scene.id}.kml"
        _write_kml_document(f"{manifest.slug} - {scene.name}", bundle_items, out_p)
        scene_paths[scene.id] = out_p

    return resolved, layer_paths, scene_paths

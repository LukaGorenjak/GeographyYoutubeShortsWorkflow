"""Self-contained Leaflet.js 2D verification map (`preview_map.html`) generator."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from geo_shorts.esp.camera_modules import CameraTrack
from geo_shorts.kml.gis_fetch import ResolvedGeometry
from geo_shorts.schema import EpisodeManifest

SCENE_PALETTE = [
    "#00E5FF",
    "#FF9F0A",
    "#30D158",
    "#BF5AF2",
    "#FF375F",
    "#64D2FF",
    "#FFD60A",
    "#FF6961",
]


def generate_preview_map(
    manifest: EpisodeManifest,
    resolved_layers: dict[str, ResolvedGeometry],
    tracks: list[CameraTrack],
    out_path: Path,
) -> Path:
    """Write a zero-server self-contained `preview_map.html` plotting KMLs, camera paths, and Track Points."""
    layers_payload: list[dict[str, Any]] = []
    local_layer_points: list[tuple[float, float]] = []

    for layer_id, geom in resolved_layers.items():
        spec = manifest.kml_layers[layer_id]
        st = spec.style
        layer_pts = [pt for ln in geom.lines for pt in ln] + [pt for pl in geom.polygons for pt in pl]
        is_country = spec.osm is not None and spec.osm.query_type == "country_border"
        if not is_country and layer_pts:
            span_lon = max(p[1] for p in layer_pts) - min(p[1] for p in layer_pts)
            span_lat = max(p[0] for p in layer_pts) - min(p[0] for p in layer_pts)
            if span_lon <= 1.0 and span_lat <= 1.0:
                local_layer_points.extend(layer_pts)
        layers_payload.append(
            {
                "id": layer_id,
                "name": spec.name,
                "source": geom.source_note,
                "line_color": st.line_color,
                "line_opacity": st.line_opacity,
                "line_width": st.line_width,
                "glow_enabled": st.glow_enabled,
                "glow_color": st.glow_color,
                "glow_opacity": st.glow_opacity,
                "glow_width_multiplier": st.glow_width_multiplier,
                "fill_color": st.fill_color,
                "fill_opacity": st.fill_opacity,
                "lines": geom.lines,
                "polygons": geom.polygons,
                "polygon_holes": geom.polygon_holes,
            }
        )

    scenes_payload: list[dict[str, Any]] = []
    focus_points: list[tuple[float, float]] = list(local_layer_points)
    all_camera_points: list[tuple[float, float]] = []
    for idx, (scene, track) in enumerate(zip(manifest.scenes, tracks), start=1):
        cam_pts = [[kf.lat, kf.lon] for kf in track.keyframes]
        all_camera_points.extend((kf.lat, kf.lon) for kf in track.keyframes)
        # Focus bounds on low/medium-altitude targets & track points so continental borders/dives don't blow out zoom
        focus_points.append((track.target_lat, track.target_lon))
        for tp in scene.track_points:
            focus_points.append((tp.lat, tp.lon))
        scenes_payload.append(
            {
                "index": idx,
                "id": scene.id,
                "name": scene.name,
                "module": scene.camera_module,
                "mood": scene.mood,
                "duration_sec": scene.duration_sec,
                "clean_plate": scene.clean_plate_reveal,
                "color": SCENE_PALETTE[(idx - 1) % len(SCENE_PALETTE)],
                "vo": " ".join(scene.vo_lines),
                "target": [track.target_lat, track.target_lon],
                "camera_path": cam_pts,
                "start_alt_m": round(track.keyframes[0].altitude_m, 1),
                "end_alt_m": round(track.keyframes[-1].altitude_m, 1),
                "active_kml_layers": scene.active_kml_layers,
                "track_points": [
                    {
                        "name": tp.name,
                        "lat": tp.lat,
                        "lon": tp.lon,
                        "altitude_m": tp.altitude_m,
                        "label_hint": tp.label_hint,
                    }
                    for tp in scene.track_points
                ],
            }
        )

    if focus_points:
        lats = [p[0] for p in focus_points]
        lons = [p[1] for p in focus_points]
        center = [sum(lats) / len(lats), sum(lons) / len(lons)]
        bounds = [[min(lats), min(lons)], [max(lats), max(lons)]]
    else:
        center = [45.0, -73.35]
        bounds = [[44.99, -73.38], [45.02, -73.32]]

    all_path_pts = focus_points + all_camera_points
    path_bounds = (
        [
            [min(p[0] for p in all_path_pts), min(p[1] for p in all_path_pts)],
            [max(p[0] for p in all_path_pts), max(p[1] for p in all_path_pts)],
        ]
        if all_path_pts
        else bounds
    )

    payload_json = json.dumps(
        {
            "title": manifest.title,
            "slug": manifest.slug,
            "canvas": f"{manifest.width}x{manifest.height} @ {manifest.fps}fps",
            "total_duration_sec": manifest.total_duration_sec,
            "center": center,
            "bounds": bounds,
            "path_bounds": path_bounds,
            "layers": layers_payload,
            "scenes": scenes_payload,
        }
    )

    safe_title = html.escape(manifest.title)
    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>geo-shorts Verification Map — {safe_title}</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: #0b101b; color: #e6edf3; display: flex; height: 100vh; overflow: hidden;
    }}
    #sidebar {{
      width: 350px; min-width: 300px; background: #111827; border-right: 1px solid #243044;
      display: flex; flex-direction: column; overflow-y: auto; padding: 16px; gap: 14px;
    }}
    #map {{ flex: 1; height: 100vh; }}
    h1 {{ font-size: 16px; font-weight: 700; color: #f8fafc; line-height: 1.3; }}
    .meta {{ font-size: 12px; color: #94a3b8; margin-top: 4px; }}
    .section-title {{
      font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em;
      color: #64748b; font-weight: 700; margin-bottom: 6px;
    }}
    .card {{
      background: #172033; border: 1px solid #26334a; border-radius: 8px; padding: 10px;
    }}
    .layer-row {{
      display: flex; align-items: center; gap: 8px; padding: 5px 0; font-size: 12px;
      border-bottom: 1px solid #1f2a40;
    }}
    .layer-row:last-child {{ border-bottom: none; }}
    .swatch {{ width: 14px; height: 6px; border-radius: 2px; flex-shrink: 0; }}
    .layer-src {{ font-size: 10px; color: #64748b; margin-left: auto; }}
    .scene-btn {{
      width: 100%; text-align: left; background: #1c283e; border: 1px solid #2c3c58;
      border-radius: 7px; padding: 8px 10px; color: #e2e8f0; cursor: pointer;
      margin-bottom: 7px; transition: border-color 0.15s, background 0.15s;
    }}
    .scene-btn:hover, .scene-btn.active {{ background: #233352; border-color: #38bdf8; }}
    .scene-hdr {{ display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 12.5px; }}
    .badge {{
      display: inline-block; font-size: 10px; padding: 1px 6px; border-radius: 99px;
      background: #0f172a; color: #94a3b8; margin-left: auto;
    }}
    .scene-sub {{ font-size: 11px; color: #94a3b8; margin-top: 4px; }}
    .scene-vo {{ font-size: 11px; color: #cbd5e1; margin-top: 4px; font-style: italic; }}
    .btn-row {{ display: flex; gap: 8px; }}
    .action-btn {{
      flex: 1; background: #2563eb; border: none; color: #fff; border-radius: 6px;
      padding: 7px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
    }}
    .action-btn.secondary {{ background: #334155; }}
    .tp-label {{
      background: rgba(11, 16, 27, 0.88); color: #f8fafc; border: 1px solid #38bdf8;
      border-radius: 4px; padding: 2px 6px; font-size: 11px; font-weight: 600; white-space: nowrap;
    }}
  </style>
</head>
<body>
  <aside id="sidebar">
    <div>
      <h1 id="ep-title">{safe_title}</h1>
      <div class="meta" id="ep-meta"></div>
    </div>
    <div class="btn-row">
      <button class="action-btn" id="btn-fit">Fit Story Area</button>
      <button class="action-btn secondary" id="btn-all-scenes">Show All Paths</button>
    </div>
    <div class="card">
      <div class="section-title">KML Overlays (Geometry-Only)</div>
      <div id="layer-list"></div>
    </div>
    <div class="card">
      <div class="section-title">Modular Scenes &amp; Camera Vectors</div>
      <div id="scene-list"></div>
    </div>
  </aside>
  <main id="map"></main>

  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const DATA = {payload_json};
    document.getElementById("ep-meta").textContent =
      `${{DATA.slug}} · ${{DATA.canvas}} · ${{DATA.total_duration_sec.toFixed(1)}}s · ${{DATA.scenes.length}} scenes`;

    const satLayer = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}",
      {{ maxZoom: 19, attribution: "Esri World Imagery" }}
    );
    const darkLayer = L.tileLayer(
      "https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}{{r}}.png",
      {{ maxZoom: 19, attribution: "&copy; OpenStreetMap &copy; CARTO" }}
    );
    const osmLayer = L.tileLayer(
      "https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png",
      {{ maxZoom: 19, attribution: "&copy; OpenStreetMap" }}
    );

    const map = L.map("map", {{ center: DATA.center, zoom: 14, layers: [satLayer] }});
    L.control.layers({{ "Satellite (Esri)": satLayer, "Carto Dark": darkLayer, "OpenStreetMap": osmLayer }}).addTo(map);

    const kmlGroups = {{}};
    const layerList = document.getElementById("layer-list");

    DATA.layers.forEach((layer) => {{
      const grp = L.layerGroup().addTo(map);
      kmlGroups[layer.id] = grp;

      layer.polygons.forEach((ring, idx) => {{
        const holes = (layer.polygon_holes && layer.polygon_holes[idx]) || [];
        if (layer.glow_enabled) {{
          L.polyline(ring, {{
            color: layer.glow_color, opacity: layer.glow_opacity, weight: layer.line_width * (layer.glow_width_multiplier || 2.2)
          }}).addTo(grp);
          holes.forEach((h) => {{
            L.polyline(h, {{
              color: layer.glow_color, opacity: layer.glow_opacity, weight: layer.line_width * (layer.glow_width_multiplier || 2.2)
            }}).addTo(grp);
          }});
        }}
        L.polygon([ring, ...holes], {{
          color: layer.line_color,
          opacity: layer.line_opacity,
          weight: layer.line_width,
          fillColor: layer.fill_color || layer.line_color,
          fillOpacity: layer.fill_color ? layer.fill_opacity : 0
        }}).bindPopup(`<b>${{layer.name}}</b><br/>ID: <code>${{layer.id}}</code><br/>Source: ${{layer.source}}`).addTo(grp);
      }});

      layer.lines.forEach((pts) => {{
        if (layer.glow_enabled) {{
          L.polyline(pts, {{
            color: layer.glow_color, opacity: layer.glow_opacity, weight: layer.line_width * (layer.glow_width_multiplier || 2.2)
          }}).addTo(grp);
        }}
        L.polyline(pts, {{
          color: layer.line_color, opacity: layer.line_opacity, weight: layer.line_width
        }}).bindPopup(`<b>${{layer.name}}</b><br/>ID: <code>${{layer.id}}</code><br/>Source: ${{layer.source}}`).addTo(grp);
      }});

      const row = document.createElement("label");
      row.className = "layer-row";
      row.innerHTML = `
        <input type="checkbox" checked data-layer="${{layer.id}}" />
        <span class="swatch" style="background:${{layer.line_color}}"></span>
        <span>${{layer.name}}</span>
        <span class="layer-src">${{layer.source}}</span>
      `;
      row.querySelector("input").addEventListener("change", (ev) => {{
        if (ev.target.checked) grp.addTo(map); else map.removeLayer(grp);
      }});
      layerList.appendChild(row);
    }});

    const sceneGroups = [];
    const seenTPs = new Set();
    const tpGroup = L.layerGroup().addTo(map);
    const sceneList = document.getElementById("scene-list");

    DATA.scenes.forEach((sc) => {{
      const sg = L.layerGroup().addTo(map);
      if (sc.camera_path.length >= 2) {{
        L.polyline(sc.camera_path, {{
          color: sc.color, weight: 3, dashArray: "7 5", opacity: 0.92
        }}).bindPopup(`<b>Scene ${{sc.index}}: ${{sc.name}}</b><br/>Module: <code>${{sc.module}}</code><br/>Alt: ${{sc.start_alt_m}}m &rarr; ${{sc.end_alt_m}}m`).addTo(sg);

        const startPt = sc.camera_path[0];
        const endPt = sc.camera_path[sc.camera_path.length - 1];
        L.circleMarker(startPt, {{
          radius: 6, color: "#0b101b", weight: 2, fillColor: sc.color, fillOpacity: 1
        }}).bindTooltip(`S${{sc.index}} START (${{sc.start_alt_m}}m)`).addTo(sg);
        L.circleMarker(endPt, {{
          radius: 5, color: "#ffffff", weight: 2, fillColor: sc.color, fillOpacity: 1
        }}).bindTooltip(`S${{sc.index}} END (${{sc.end_alt_m}}m)`).addTo(sg);
      }}

      L.circleMarker(sc.target, {{
        radius: 4, color: sc.color, weight: 2, fillOpacity: 0.25
      }}).bindTooltip(`S${{sc.index}} Aim Target`).addTo(sg);

      sc.track_points.forEach((tp) => {{
        const key = `${{tp.name}}|${{tp.lat.toFixed(5)}}|${{tp.lon.toFixed(5)}}`;
        if (seenTPs.has(key)) return;
        seenTPs.add(key);
        const icon = L.divIcon({{
          className: "",
          html: `<div class="tp-label">&#8982; ${{tp.name}}</div>`,
          iconAnchor: [-8, 12]
        }});
        L.circleMarker([tp.lat, tp.lon], {{
          radius: 5, color: "#38bdf8", weight: 2, fillColor: "#ffffff", fillOpacity: 0.95
        }}).bindPopup(`<b>3D Track Point: ${{tp.name}}</b><br/>Lat: ${{tp.lat.toFixed(6)}}<br/>Lon: ${{tp.lon.toFixed(6)}}<br/>Alt: ${{tp.altitude_m}}m<br/>Resolve Hint: ${{tp.label_hint || "—"}}`).addTo(tpGroup);
        L.marker([tp.lat, tp.lon], {{ icon }}).addTo(tpGroup);
      }});

      sceneGroups.push({{ sc, sg }});

      const btn = document.createElement("button");
      btn.className = "scene-btn";
      btn.innerHTML = `
        <div class="scene-hdr">
          <span class="swatch" style="background:${{sc.color}};height:10px;width:10px;border-radius:50%"></span>
          <span>${{sc.index}}. ${{sc.name}}</span>
          <span class="badge">${{sc.duration_sec}}s</span>
        </div>
        <div class="scene-sub">${{sc.module}} · ${{sc.mood}}${{sc.clean_plate ? " · clean plate" : ""}}</div>
        <div class="scene-vo">"${{sc.vo.slice(0, 110)}}${{sc.vo.length > 110 ? "..." : ""}}"</div>
      `;
      btn.addEventListener("click", () => {{
        document.querySelectorAll(".scene-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        sceneGroups.forEach((entry) => {{
          if (entry.sc.id === sc.id) entry.sg.addTo(map);
          else map.removeLayer(entry.sg);
        }});
        const pts = sc.camera_path.concat([sc.target]);
        if (pts.length > 1) map.fitBounds(pts, {{ padding: [50, 50], maxZoom: 16 }});
        else map.setView(sc.target, 15);
      }});
      sceneList.appendChild(btn);
    }});

    function fitStoryBounds() {{
      map.fitBounds(DATA.bounds, {{ padding: [45, 45], maxZoom: 15 }});
    }}
    document.getElementById("btn-fit").addEventListener("click", fitStoryBounds);
    document.getElementById("btn-all-scenes").addEventListener("click", () => {{
      document.querySelectorAll(".scene-btn").forEach((b) => b.classList.remove("active"));
      sceneGroups.forEach((entry) => entry.sg.addTo(map));
      map.fitBounds(DATA.path_bounds || DATA.bounds, {{ padding: [45, 45], maxZoom: 15 }});
    }});
    fitStoryBounds();
  </script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8")
    return out_path

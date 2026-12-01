"""Wikimedia Commons commercial-safe archival image fetcher & ATTRIBUTION.md generator."""

from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from geo_shorts.schema import EpisodeManifest

COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "geo-shorts/0.1.0 (https://github.com/local/geo-shorts; archival-research)"

HTML_TAG_RE = re.compile(r"<[^>]+>")
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")

DISALLOWED_LICENSE_TOKENS = (
    "nc",
    "nd",
    "noncommercial",
    "non-commercial",
    "noderivatives",
    "no-derivatives",
    "fair use",
    "copyrighted",
    "all rights reserved",
)
ALLOWED_LICENSE_TOKENS = (
    "public domain",
    "pd",
    "cc0",
    "cc-zero",
    "cc by",
    "cc-by",
    "usgov",
    "no restrictions",
)


@dataclass
class ArchivalAsset:
    """One verified commercial-safe archival image downloaded from Wikimedia Commons."""

    filename: str
    local_path: Path | None
    commons_title: str
    page_url: str
    image_url: str
    author: str
    license_name: str
    attribution_required: bool
    width: int
    height: int
    query: str
    scene_ids: list[str] = field(default_factory=list)


def _strip_html(raw: str) -> str:
    cleaned = HTML_TAG_RE.sub("", raw or "")
    cleaned = html.unescape(cleaned)
    return " ".join(cleaned.split()).strip()


def is_commercial_safe_license(license_short: str, usage_terms: str = "") -> tuple[bool, bool]:
    """Return `(is_safe, attribution_required)` under YouTube YPP commercial licensing rules.

    Rejects NC (Non-Commercial), ND (NoDerivatives), Fair Use, and unknown licenses.
    Accepts Public Domain, CC0, CC-BY, and CC-BY-SA.
    """
    combined = f"{license_short} {usage_terms}".lower().strip()
    if not combined:
        return (False, True)

    # Check word-level disallowed tokens (e.g. "-nc", " nc ", "noncommercial")
    for tok in DISALLOWED_LICENSE_TOKENS:
        if len(tok) <= 2:
            if re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", combined):
                return (False, True)
        elif tok in combined:
            return (False, True)

    is_allowed = any(
        (re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", combined) if len(tok) <= 2 else tok in combined)
        for tok in ALLOWED_LICENSE_TOKENS
    )
    if not is_allowed:
        return (False, True)

    is_pd_or_cc0 = any(
        k in combined for k in ("public domain", "cc0", "cc-zero", "no restrictions", "usgov")
    ) or bool(re.search(r"(?<![a-z])pd(?![a-z])", combined))
    return (True, not is_pd_or_cc0)


def _search_commons(
    query: str,
    cache_dir: Path,
    limit: int = 8,
    offline: bool = False,
) -> list[dict[str, Any]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{query}|{limit}".encode("utf-8")).hexdigest()[:16]
    cache_file = cache_dir / f"commons_{key}.json"

    if cache_file.is_file():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    if offline:
        return []

    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": 6,  # File: namespace
        "gsrsearch": query,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1600,
    }
    resp = requests.get(
        COMMONS_API_URL,
        params=params,
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    resp.raise_for_status()
    pages = resp.json().get("query", {}).get("pages", {})
    # Preserve relevance order by index
    ordered = sorted(pages.values(), key=lambda p: p.get("index", 999))
    cache_file.write_text(json.dumps(ordered, indent=2), encoding="utf-8")
    return ordered


def _safe_local_filename(commons_title: str, mime: str) -> str:
    stem = commons_title.replace("File:", "").strip()
    stem = SAFE_FILENAME_RE.sub("_", stem).strip("_")
    ext = Path(stem).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".png" if "png" in mime else ".jpg"
        stem = Path(stem).stem + ext
    return stem[:96]


def fetch_archival_media(
    manifest: EpisodeManifest,
    media_out_dir: Path,
    cache_dir: Path,
    max_per_query: int = 2,
    offline: bool = False,
) -> list[ArchivalAsset]:
    """Search and download commercial-safe Wikimedia Commons imagery for all episode scenes."""
    media_out_dir.mkdir(parents=True, exist_ok=True)
    assets_by_title: dict[str, ArchivalAsset] = {}

    for scene in manifest.scenes:
        for query in scene.archival_queries:
            try:
                pages = _search_commons(query, cache_dir=cache_dir, limit=8, offline=offline)
            except Exception:
                continue

            taken = 0
            for page in pages:
                if taken >= max_per_query:
                    break
                title = page.get("title", "")
                if not title:
                    continue
                if title in assets_by_title:
                    if scene.id not in assets_by_title[title].scene_ids:
                        assets_by_title[title].scene_ids.append(scene.id)
                    taken += 1
                    continue

                info_list = page.get("imageinfo", [])
                if not info_list:
                    continue
                info = info_list[0]
                mime = str(info.get("mime", "")).lower()
                if mime not in {"image/jpeg", "image/png", "image/webp", "image/tiff"}:
                    continue

                width = int(info.get("thumbwidth") or info.get("width") or 0)
                height = int(info.get("thumbheight") or info.get("height") or 0)
                if width < 480 or height < 320:
                    continue

                meta = info.get("extmetadata", {})
                lic_short = _strip_html(meta.get("LicenseShortName", {}).get("value", ""))
                usage_terms = _strip_html(meta.get("UsageTerms", {}).get("value", ""))
                is_safe, attr_req = is_commercial_safe_license(lic_short, usage_terms)
                if not is_safe:
                    continue

                author = _strip_html(meta.get("Artist", {}).get("value", "")) or "Unknown / Historical Archive"
                dl_url = info.get("thumburl") or info.get("url")
                page_url = info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}"
                if not dl_url:
                    continue

                fname = _safe_local_filename(title, mime)
                local_path = media_out_dir / fname

                if not local_path.is_file() and not offline:
                    try:
                        img_resp = requests.get(dl_url, headers={"User-Agent": USER_AGENT}, timeout=25)
                        img_resp.raise_for_status()
                        local_path.write_bytes(img_resp.content)
                    except Exception:
                        local_path = None
                elif not local_path.is_file():
                    local_path = None

                assets_by_title[title] = ArchivalAsset(
                    filename=fname,
                    local_path=local_path,
                    commons_title=title,
                    page_url=page_url,
                    image_url=dl_url,
                    author=author,
                    license_name=lic_short or usage_terms or "Public Domain",
                    attribution_required=attr_req,
                    width=width,
                    height=height,
                    query=query,
                    scene_ids=[scene.id],
                )
                taken += 1

    assets = list(assets_by_title.values())
    write_attribution_md(manifest, assets, media_out_dir / "ATTRIBUTION.md")
    return assets


def write_attribution_md(manifest: EpisodeManifest, assets: list[ArchivalAsset], out_path: Path) -> Path:
    """Write complete license, author, source URL, and on-screen credit log."""
    lines = [
        f"# Archival Media Attribution — {manifest.title}",
        "",
        "All files below were filtered strictly for YouTube Partner Program (YPP) commercial safety",
        "(Public Domain, CC0, CC-BY, or CC-BY-SA; all `NC`, `ND`, and fair-use assets excluded).",
        "",
    ]
    if not assets:
        lines.append("_No archival images downloaded (run `geo-shorts build` online without `--skip-media`)._")
    else:
        lines.extend(
            [
                "| File | Matched Scene(s) | Author / Creator | License | On-Screen Credit Needed? | Source |",
                "| :--- | :--- | :--- | :--- | :---: | :--- |",
            ]
        )
        for a in assets:
            scenes_str = ", ".join(f"`{sid}`" for sid in a.scene_ids)
            credit_flag = f"**Yes:** `{a.author} / {a.license_name}`" if a.attribution_required else "No (PD / CC0)"
            status = a.filename if a.local_path and a.local_path.is_file() else f"{a.filename} _(metadata only)_"
            lines.append(
                f"| `{status}` | {scenes_str} | {a.author} | {a.license_name} | {credit_flag} | "
                f"[Wikimedia Commons]({a.page_url}) |"
            )

        lines.extend(
            [
                "",
                "## Copy-Paste YouTube Description Credits",
                "",
            ]
        )
        for a in assets:
            lines.append(f"- {a.commons_title.replace('File:', '')}: {a.author} ({a.license_name}) — {a.page_url}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path

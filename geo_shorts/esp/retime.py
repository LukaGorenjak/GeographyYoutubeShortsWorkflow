"""Scene retiming from `.srt` subtitles or `timings.json` (`geo-shorts retime`)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from geo_shorts.schema import EpisodeManifest

SRT_TIMECODE_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


@dataclass(frozen=True)
class SrtCue:
    index: int
    start_sec: float
    end_sec: float
    text: str


def _tc_to_sec(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600.0 + int(m) * 60.0 + int(s) + int(ms) / 1000.0


def parse_srt(srt_path: Path) -> list[SrtCue]:
    """Parse an `.srt` caption file into ordered `SrtCue` objects."""
    content = srt_path.read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\r?\n\s*\r?\n", content)
    cues: list[SrtCue] = []
    for idx, block in enumerate(blocks, start=1):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        tc_line_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if tc_line_idx is None:
            continue
        m = SRT_TIMECODE_RE.search(lines[tc_line_idx])
        if not m:
            continue
        start_s = _tc_to_sec(*m.groups()[:4])
        end_s = _tc_to_sec(*m.groups()[4:])
        text = " ".join(lines[tc_line_idx + 1 :]).strip()
        cues.append(SrtCue(index=idx, start_sec=start_s, end_sec=end_s, text=text))
    return cues


def _word_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def compute_durations_from_srt(manifest: EpisodeManifest, srt_path: Path) -> dict[str, float]:
    """Align SRT cues to episode scenes and compute exact real voiceover durations per scene.

    Strategy:
    1. If cue count == scene count, map 1-to-1 using sequential boundary spans (`next.start - cur.start`,
       with last scene ending at `last.end`).
    2. Otherwise, align each scene's VO words greedily against the sequential SRT cue stream via
       lexical overlap + proportional word-count fallback so total SRT duration is preserved cleanly.
    """
    cues = parse_srt(srt_path)
    if not cues:
        raise ValueError(f"No valid SRT cues found in {srt_path}")

    n_scenes = len(manifest.scenes)
    if len(cues) == n_scenes:
        durations: dict[str, float] = {}
        for i, scene in enumerate(manifest.scenes):
            t0 = 0.0 if i == 0 else cues[i].start_sec
            t1 = cues[i + 1].start_sec if i + 1 < n_scenes else cues[i].end_sec
            durations[scene.id] = round(max(0.8, t1 - t0), 2)
        return durations

    # Word-stream alignment across multi-cue SRTs (e.g., AutoSubs Whisper 2-4 word caption chunks)
    cue_word_counts = [max(1, len(_word_tokens(c.text))) for c in cues]
    total_srt_words = sum(cue_word_counts)
    scene_word_counts = [max(1, len(_word_tokens(" ".join(s.vo_lines)))) for s in manifest.scenes]
    total_vo_words = sum(scene_word_counts)

    # Walk cues sequentially by cumulative word fraction to locate scene boundary timestamps
    total_end = cues[-1].end_sec
    durations = {}
    cum_vo_words = 0
    prev_end_sec = 0.0

    for idx, (scene, s_words) in enumerate(zip(manifest.scenes, scene_word_counts)):
        cum_vo_words += s_words
        if idx == n_scenes - 1:
            end_sec = total_end
        else:
            target_srt_word = (cum_vo_words / float(total_vo_words)) * total_srt_words
            running = 0
            chosen_end = prev_end_sec + scene.duration_sec
            for c_idx, (cue, cw) in enumerate(zip(cues, cue_word_counts)):
                running += cw
                if running >= target_srt_word:
                    # Place cut cleanly between this cue's end and next cue's start
                    next_start = cues[c_idx + 1].start_sec if c_idx + 1 < len(cues) else cue.end_sec
                    chosen_end = 0.5 * (cue.end_sec + next_start)
                    break
            end_sec = max(prev_end_sec + 0.8, chosen_end)

        durations[scene.id] = round(max(0.8, end_sec - prev_end_sec), 2)
        prev_end_sec = end_sec

    return durations


def load_timings_json(timings_path: Path) -> dict[str, float]:
    """Load scene durations from `timings.json`.

    Accepts either:
    - Object map: `{"hook_dive": 4.2, "parallel_error": 8.5, ...}`
    - List form: `[{"id": "hook_dive", "duration_sec": 4.2}, ...]`
    - Wrapped form: `{"scenes": [...]}` or `{"durations": {...}}`
    """
    raw: Any = json.loads(timings_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        if "durations" in raw and isinstance(raw["durations"], dict):
            raw = raw["durations"]
        elif "scenes" in raw and isinstance(raw["scenes"], list):
            raw = raw["scenes"]

    out: dict[str, float] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = round(float(v), 3)
    elif isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            sid = item.get("id") or item.get("scene_id")
            dur = item.get("duration_sec") if "duration_sec" in item else item.get("duration")
            if sid is not None and dur is not None:
                out[str(sid)] = round(float(dur), 3)
    else:
        raise ValueError(f"Unsupported timings.json structure in {timings_path}")
    return out


def apply_scene_retimes(
    manifest: EpisodeManifest,
    new_durations: dict[str, float],
) -> tuple[EpisodeManifest, list[tuple[str, float, float]]]:
    """Return a new retimed `EpisodeManifest` and a change log `[(scene_id, old_s, new_s)]`."""
    data = manifest.model_dump()
    changes: list[tuple[str, float, float]] = []
    for scene in data["scenes"]:
        sid = scene["id"]
        if sid in new_durations:
            old_d = float(scene["duration_sec"])
            new_d = round(max(0.6, float(new_durations[sid])), 3)
            scene["duration_sec"] = new_d
            if abs(old_d - new_d) > 1e-4:
                changes.append((sid, old_d, new_d))
    return EpisodeManifest.model_validate(data), changes

"""Fast, deterministic chart difficulty estimates for the song select screen."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .chart import load_osu_chart


@dataclass(frozen=True)
class DifficultyInfo:
    level: int
    notes: int
    length_seconds: int
    bpm: int


def _highest_bpm(path: Path) -> float:
    section = ""
    highest = 120.0
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("["):
            section = line
            continue
        if section != "[TimingPoints]" or not line or line.startswith("//"):
            continue
        try:
            beat_length = float(line.split(",", 2)[1])
            if beat_length > 0:
                highest = max(highest, 60000.0 / beat_length)
        except (IndexError, ValueError):
            pass
    return highest


@lru_cache(maxsize=None)
def analyse_chart(path: Path) -> DifficultyInfo:
    """Estimate level from note density, BPM and playable chart length.

    The displayed level is intentionally an estimate; it lets charts from different
    beatmaps be compared without relying on mapper-supplied difficulty names.
    """
    notes = load_osu_chart(path)
    count = len(notes)
    duration_ms = max((note.end_time_ms or note.time_ms for note in notes), default=1000)
    seconds = max(1.0, duration_ms / 1000.0)
    bpm = _highest_bpm(path)
    density = count / seconds
    level = round(0.8 + density * 1.12 + bpm / 130.0 + min(3.0, math.log10(max(1, count)) * 0.55))
    return DifficultyInfo(max(1, min(30, level)), count, round(seconds), round(bpm))


def label_for_level(level: int) -> str:
    if level <= 8:
        return "EASY"
    if level <= 13:
        return "NORMAL"
    if level <= 17:
        return "HARD"
    if level <= 22:
        return "HYPER"
    if level <= 26:
        return "EXTREME"
    return "EXPERT"

"""Runtime constants and the imported four-key song catalog."""

import json
import re
import sys
from pathlib import Path

from .version import VERSION

# PyInstaller exposes bundled assets through _MEIPASS; regular Python keeps
# using the project root.  Both builds therefore resolve the same assets path.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
SONG_ROOT = ROOT / "assets" / "songs"

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 120
GAME_TITLE = "OFFSET"

PLAYFIELD_WIDTH = 360
PLAYFIELD_X = (SCREEN_WIDTH - PLAYFIELD_WIDTH) // 2
PLAYFIELD_RIGHT = PLAYFIELD_X + PLAYFIELD_WIDTH
LANE_WIDTH = PLAYFIELD_WIDTH / 4
JUDGEMENT_Y = 640
APPROACH_TIME_MS = 2200

DIFFICULTIES = (
    ("EASY", (135, 205, 125)),
    ("NORMAL", (105, 210, 210)),
    ("HARD", (55, 125, 235)),
    ("EXTREME", (210, 95, 175)),
)
DIFFICULTY_COLORS = {**dict(DIFFICULTIES), "HYPER": (144, 120, 211), "EXPERT": (188, 116, 186)}


def load_song_catalog():
    manifest = json.loads((SONG_ROOT / "catalog.json").read_text(encoding="utf-8"))
    songs = []
    for entry in manifest:
        folder = SONG_ROOT / entry["id"]
        def path(name): return folder / name if name else None
        charts = tuple(path(name) for name in entry["charts"])
        audio_by_difficulty = tuple(path(name) for name in entry["audio"])
        labels = tuple(entry.get("labels") or (name for name, _ in DIFFICULTIES))
        levels = tuple(entry.get("levels", [0] * len(charts)))
        chart_names = tuple(entry.get("chart_names", labels))
        # Some imported beatmaps contain separate charts/audio for 1.1x, 1.2x,
        # etc.  Keep that relationship in the runtime catalog instead of using
        # a single song audio file for every difficulty.  Maps without an
        # explicit rate are ordinary 1.00x maps.
        declared_rates = entry.get("audio_rates")
        if declared_rates:
            audio_rates = tuple(float(rate) for rate in declared_rates)
        else:
            def chart_rate(name: str) -> float:
                match = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*x\b", name, re.IGNORECASE)
                return float(match.group(1).replace(',', '.')) if match else 1.0
            audio_rates = tuple(chart_rate(name) for name in chart_names)
        if len(audio_rates) != len(charts):
            audio_rates = tuple(1.0 for _ in charts)
        # Title-screen playback should use the unmodified audio when available,
        # even if the original archive listed faster charts first.
        preview_audio = next((audio for audio, rate in zip(audio_by_difficulty, audio_rates) if audio is not None and audio.exists() and abs(rate - 1.0) < .001), None)
        if preview_audio is None:
            # A chart pack without a normal rate may still include its source
            # audio alongside the sped-up files.
            source_audio = entry.get("preview_audio")
            preview_audio = path(source_audio) if source_audio else None
            if preview_audio is None or not preview_audio.exists():
                preview_audio = next((audio for audio in audio_by_difficulty if audio is not None and audio.exists()), None)
        artists = tuple(entry.get("artists_by_difficulty", [entry["artist"]] * len(charts)))
        if len(artists) != len(charts):
            artists = (entry["artist"],) * len(charts)
        # Keep each chart together with its audio and metadata while ordering
        # by the displayed estimated level. Unknown levels follow known ones.
        count = len(charts)
        labels = tuple(labels[i] if i < len(labels) else "HARD" for i in range(count))
        levels = tuple(levels[i] if i < len(levels) else 0 for i in range(count))
        chart_names = tuple(chart_names[i] if i < len(chart_names) else "" for i in range(count))
        audio_by_difficulty = tuple(audio_by_difficulty[i] if i < len(audio_by_difficulty) else None for i in range(count))
        order = sorted(range(count), key=lambda i: (not isinstance(levels[i], (int, float)) or levels[i] <= 0, levels[i] if isinstance(levels[i], (int, float)) and levels[i] > 0 else 0, i))
        charts, audio_by_difficulty, labels, chart_names, levels, audio_rates, artists = (
            tuple(values[i] for i in order)
            for values in (charts, audio_by_difficulty, labels, chart_names, levels, audio_rates, artists)
        )
        songs.append((entry["title"], entry["artist"], preview_audio, charts, path(entry["video"]), path(entry["background"]), audio_by_difficulty, labels, chart_names, levels, audio_rates, artists))
    return tuple(songs)


SONGS = load_song_catalog()
KEYS = ("D", "F", "J", "K")
KEY_CODES = ("d", "f", "j", "k")
WHITE = (245, 245, 245)
BLACK = (0, 0, 0)
BACKGROUND = (15, 18, 24)
EDGE = (144, 148, 147)

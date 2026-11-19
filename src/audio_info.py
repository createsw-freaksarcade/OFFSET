"""Read audio duration without decoding entire songs into memory."""
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=512)
def audio_duration(path: Path | None) -> float:
    if path is None:
        return 0.0
    try:
        from mutagen import File
        audio = File(str(path))
        # Mutagen objects with no metadata tags are falsy even when the audio
        # stream and its duration are valid.
        return max(0.0, float(audio.info.length)) if audio is not None and audio.info is not None else 0.0
    except (ImportError, OSError, ValueError, AttributeError):
        return 0.0


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}" if seconds > 0 else "--:--"

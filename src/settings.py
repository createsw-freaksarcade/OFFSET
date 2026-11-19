from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from .config import ROOT

SETTINGS_PATH = ROOT / "settings.json"


@dataclass
class GameSettings:
    note_speed: float = 3.0
    judgement_offset: int = 0
    music_volume: int = 80
    preview_volume: int = 70
    sfx_volume: int = 80
    background_brightness: int = 35
    circle_size: int = 100
    bar_thickness: int = 100
    preview_note: str = "circle"
    tap_note_style: str = "circle"
    hold_note_style: str = "same"
    judgement_line: int = 89
    key_bindings: list[str] = field(default_factory=lambda: ["d", "f", "j", "k"])
    input_poll_rate: int = 8000

    @classmethod
    def load(cls) -> "GameSettings":
        if not SETTINGS_PATH.exists():
            return cls()
        try:
            raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            valid = {name: raw[name] for name in cls.__dataclass_fields__ if name in raw}
            return cls(**valid)
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            return cls()

    def save(self) -> None:
        SETTINGS_PATH.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

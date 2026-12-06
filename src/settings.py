from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from .user_data import user_file

SETTINGS_PATH = user_file("settings.json")

# These keys either belong to Windows or are reserved for navigation and
# emergency controls in OFFSET.  Keeping them out of lane bindings prevents a
# note press from opening a system menu or making the pause/back action
# unavailable.
RESERVED_BINDING_KEYS = frozenset({
    "escape", "tab", "return", "enter", "backspace", "delete", "insert",
    "home", "end", "page up", "page down", "print screen", "scroll lock",
    "pause", "break", "caps lock", "numlock", "num lock", "menu", "help",
    "left shift", "right shift", "left ctrl", "right ctrl", "left alt",
    "right alt", "left meta", "right meta", "left super", "right super",
    "left gui", "right gui", "mode", "power",
})


def is_allowed_binding(key: str) -> bool:
    """Return whether *key* is safe to use as one of the four lanes."""
    normalized = key.strip().casefold()
    if not normalized or normalized in RESERVED_BINDING_KEYS:
        return False
    return not (normalized.startswith("f") and normalized[1:].isdigit())


def normalize_key_bindings(bindings: object) -> list[str]:
    """Keep valid unique bindings and fill invalid saved values with defaults."""
    defaults = ["d", "f", "j", "k"]
    if not isinstance(bindings, list):
        return defaults
    normalized: list[str] = []
    used: set[str] = set()
    for index in range(4):
        candidate = bindings[index].strip().casefold() if index < len(bindings) and isinstance(bindings[index], str) else ""
        if not is_allowed_binding(candidate) or candidate in used:
            candidate = next(key for key in defaults if key not in used)
        normalized.append(candidate)
        used.add(candidate)
    return normalized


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
            valid["key_bindings"] = normalize_key_bindings(valid.get("key_bindings"))
            return cls(**valid)
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            return cls()

    def save(self) -> None:
        SETTINGS_PATH.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

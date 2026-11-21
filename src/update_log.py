"""Read the repository update log for the in-game update screen."""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
CHANGELOG = ROOT / "CHANGELOG.md"
HEADING = re.compile(r"^##\s+([^—\n]+?)(?:\s+—\s+(.*))?$", re.M)


def load_update_log() -> list[dict]:
    """Return newest-first versions and their categorized change items."""
    try:
        source = CHANGELOG.read_text(encoding="utf-8")
    except OSError:
        return []
    matches = list(HEADING.finditer(source))
    entries = []
    for index, match in enumerate(matches):
        body = source[match.end(): matches[index + 1].start() if index + 1 < len(matches) else len(source)]
        groups: list[tuple[str, list[str]]] = []
        current_title = "변경"
        current_items: list[str] = []
        for line in body.splitlines():
            if line.startswith("### "):
                if current_items:
                    groups.append((current_title, current_items))
                current_title, current_items = line[4:].strip(), []
            elif line.startswith("- "):
                current_items.append(line[2:].strip())
        if current_items:
            groups.append((current_title, current_items))
        entries.append({"version": match.group(1).strip(), "date": (match.group(2) or "").strip(), "groups": groups})
    return entries

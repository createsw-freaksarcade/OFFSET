"""Sort catalog charts and assign difficulty labels from actual chart data."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.difficulty import analyse_chart, label_for_level  # noqa: E402


def main() -> None:
    manifest = ROOT / "assets" / "songs" / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    for song in catalog:
        folder = ROOT / "assets" / "songs" / song["id"]
        entries = []
        for chart_name, audio_name in zip(song["charts"], song["audio"]):
            info = analyse_chart(folder / chart_name)
            entries.append((info.level, chart_name.casefold(), chart_name, audio_name, info))
        entries.sort()
        song["charts"] = [item[2] for item in entries]
        song["audio"] = [item[3] for item in entries]
        song["chart_names"] = [Path(item[2]).stem.rsplit("[", 1)[-1].rstrip("]") for item in entries]
        song["labels"] = [label_for_level(item[0]) for item in entries]
        song["levels"] = [item[0] for item in entries]
        song["difficulty_info"] = [{"notes": item[4].notes, "bpm": item[4].bpm, "length": item[4].length_seconds} for item in entries]
    manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {len(catalog)} songs")


if __name__ == "__main__":
    main()

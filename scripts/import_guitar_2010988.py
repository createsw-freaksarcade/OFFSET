"""Merge the supplied Guitar to Kodoku to Aoi Hoshi 4-key charts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import import_osz_batch as importer
from src.difficulty import analyse_chart, label_for_level

manifest = ROOT / "assets" / "songs" / "catalog.json"
before = json.loads(manifest.read_text(encoding="utf-8"))
previous = {song["id"]: len(song["charts"]) for song in before}
importer.DOWNLOADS = Path(r"C:/Users/park7/OneDrive/Desktop")
importer.ARCHIVES = ("2010988 kessoku band - Guitar to Kodoku to Aoi Hoshi.zip",)
importer.main()
catalog = json.loads(manifest.read_text(encoding="utf-8"))
for song in catalog:
    start = previous.get(song["id"], 0)
    if len(song["charts"]) <= start:
        continue
    levels = song.setdefault("levels", [])
    details = song.setdefault("difficulty_info", [])
    for index in range(start, len(song["charts"])):
        info = analyse_chart(ROOT / "assets" / "songs" / song["id"] / song["charts"][index])
        while len(levels) <= index: levels.append(0)
        while len(details) <= index: details.append({})
        levels[index] = info.level
        details[index] = {"notes": info.notes, "bpm": info.bpm, "length": info.length_seconds}
        song["labels"][index] = label_for_level(info.level)
manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

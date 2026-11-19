"""Import the user's local 4-key Unknown Mother-Goose beatmap."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import import_osz_batch as importer
from src.difficulty import analyse_chart, label_for_level

source = Path(r"C:/Users/park7/AppData/Local/osu!/Songs/2555160 Cliche - Unknown Mother-Goose")
manifest = ROOT / "assets" / "songs" / "catalog.json"
with tempfile.TemporaryDirectory(prefix="offset_unknown_") as temp:
    archive_path = Path(temp) / "2555160 Unknown Mother-Goose.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in source.iterdir():
            if item.is_file() and item.suffix.casefold() in {".osu", ".mp3", ".ogg", ".wav", ".jpg", ".jpeg", ".png", ".webp"}:
                archive.write(item, item.name)
    importer.ARCHIVES = (str(archive_path),)
    importer.main()

catalog = json.loads(manifest.read_text(encoding="utf-8"))
song = next(s for s in catalog if s["id"] == "2555160")
entries = []
for chart, audio, name in zip(song["charts"], song["audio"], song["chart_names"]):
    info = analyse_chart(ROOT / "assets" / "songs" / song["id"] / chart)
    entries.append((info.level, chart, audio, name, info))
entries.sort(key=lambda item: item[0])
song["charts"] = [item[1] for item in entries]
song["audio"] = [item[2] for item in entries]
song["chart_names"] = [item[3] for item in entries]
song["labels"] = [label_for_level(item[0]) for item in entries]
song["levels"] = [item[0] for item in entries]
song["difficulty_info"] = [{"notes": item[4].notes, "bpm": item[4].bpm, "length": item[4].length_seconds} for item in entries]
manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

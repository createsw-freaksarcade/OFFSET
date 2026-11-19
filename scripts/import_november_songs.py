"""Import the four user-supplied beatmap sets without regenerating charts."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import import_osz_batch as importer
from src.difficulty import analyse_chart, label_for_level

desktop = Path(r"C:/Users/park7/OneDrive/Desktop")
names = [
    "2397175 Shiki - KAISER (Reloaded) - Feat Kasane Teto.zip",
    "1894409 kessoku band - Guitar to Kodoku to Aoi Hoshi.zip",
    "2630640 Aokumo Rin - Maid My Way.zip",
]
folder = desktop / "2371748 TEARS OF TRAGEDY - Prison Of Abyss"
manifest = ROOT / "assets" / "songs" / "catalog.json"
before = json.loads(manifest.read_text(encoding="utf-8"))
existing = {s["id"]: tuple(s["charts"]) for s in before}
with tempfile.TemporaryDirectory(prefix="offset_song_import_") as temp:
    archive_path = Path(temp) / "2371748 Prison Of Abyss.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in folder.iterdir():
            if item.is_file(): archive.write(item, item.name)
    # Reuse the established importer and its deduplication logic.
    importer.DOWNLOADS = desktop
    importer.ARCHIVES = tuple(names + [str(archive_path)])
    importer.main()

catalog = json.loads(manifest.read_text(encoding="utf-8"))
for song in catalog:
    prior = existing.get(song["id"], ())
    if tuple(song["charts"]) == prior:
        continue
    old_levels = song.get("levels", [])
    old_info = song.get("difficulty_info", [])
    for i, chart in enumerate(song["charts"]):
        if i < len(prior) and i < len(old_levels) and i < len(old_info):
            continue
        info = analyse_chart(ROOT / "assets" / "songs" / song["id"] / chart)
        while len(old_levels) <= i: old_levels.append(0)
        while len(old_info) <= i: old_info.append({})
        old_levels[i] = info.level
        old_info[i] = {"notes": info.notes, "bpm": info.bpm, "length": info.length_seconds}
        song["labels"][i] = label_for_level(info.level)
    song["levels"] = old_levels
    song["difficulty_info"] = old_info
manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

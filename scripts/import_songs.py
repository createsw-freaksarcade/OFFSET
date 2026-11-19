"""Replace the game catalog with the supplied osu!mania four-key songs."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "assets" / "songs"
STAGE = ROOT / "assets" / "song_import_stage"
OSU_SONGS = Path(r"C:/Users/park7/AppData/Local/osu!/Songs")
SOURCES = ("173612 ", "2472360 ", "639647 ", "476221 ", "2624899 ", "2631705 ", "2325543 ")
TETO_ZIP = Path(r"C:/Users/park7/OneDrive/Desktop/2489547 Kasane Teto - Teto the 31st (FT Kasane Teto).zip")


def field(data: str, name: str) -> str:
    match = re.search(r"^" + re.escape(name) + r"\s*:\s*(.+)$", data, re.M)
    return match.group(1).strip() if match else ""


def event_media(data: str, event_type: str) -> str | None:
    section = data.split("[Events]", 1)[-1].split("[", 1)[0]
    for line in section.splitlines():
        parts = line.strip().split(",", 2)
        if len(parts) == 3 and parts[0].strip().lower() == event_type.lower():
            return parts[2].split(",", 1)[0].strip().strip('"')
    return None


def safe_target(path: Path) -> None:
    if not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError(f"Target outside workspace: {path}")


def main() -> None:
    safe_target(SONGS)
    safe_target(STAGE)
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    sources = [next(OSU_SONGS.glob(prefix + "*")) for prefix in SOURCES] + [TETO_ZIP]
    catalog = []
    for source in sources:
        if source.is_dir():
            names = {p.relative_to(source).as_posix(): p for p in source.rglob("*") if p.is_file()}
            def read(name: str) -> bytes: return names[name].read_bytes()
        else:
            archive = zipfile.ZipFile(source)
            names = {name: name for name in archive.namelist() if not name.endswith("/")}
            def read(name: str) -> bytes: return archive.read(name)
        charts = []
        for name in names:
            if not name.lower().endswith(".osu"):
                continue
            data = read(name).decode("utf-8-sig", "replace")
            if field(data, "Mode") != "3" or float(field(data, "CircleSize") or 0) != 4:
                continue
            objects = data.split("[HitObjects]", 1)[-1]
            note_count = sum(bool(line) and line[0].isdigit() for line in objects.splitlines())
            charts.append((float(field(data, "OverallDifficulty") or 0), note_count, name, data))
        if not charts:
            print(f"SKIP (no four-key chart): {source.name}")
            if source.is_file(): archive.close()
            continue
        charts.sort(key=lambda item: (item[0], item[1]))
        if len(charts) >= 4:
            chosen = [charts[round(index * (len(charts) - 1) / 3)] for index in range(4)]
            slots = (0, 1, 2, 3)
        else:
            chosen = charts
            slots = tuple(range(4 - len(charts), 4))
        folder = STAGE / source.name.split(" ", 1)[0]
        folder.mkdir()
        chart_paths: list[str | None] = [None] * 4
        audio_paths: list[str | None] = [None] * 4
        first_data = chosen[0][3]
        source_names = {Path(name).name.lower(): name for name in names}

        def copy_media(reference: str | None) -> str | None:
            if not reference:
                return None
            actual = source_names.get(Path(reference).name.lower())
            if actual is None:
                return None
            destination = folder / Path(actual).name
            if not destination.exists():
                destination.write_bytes(read(actual))
            return destination.name

        for slot, (_, count, name, data) in zip(slots, chosen):
            target = folder / Path(name).name
            target.write_bytes(read(name))
            chart_paths[slot] = target.name
            audio_paths[slot] = copy_media(field(data, "AudioFilename"))
            print(f"  {('EASY', 'NORMAL', 'HARD', 'EXTREME')[slot]:7} {field(data, 'Version')}: {count} notes")
        media_names = list(names)
        background = copy_media(event_media(first_data, "0"))
        video = copy_media(event_media(first_data, "1") or event_media(first_data, "Video"))
        if background is None:
            background = copy_media(next((name for name in media_names if Path(name).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")), None))
        if video is None:
            video = copy_media(next((name for name in media_names if Path(name).suffix.lower() in (".avi", ".mp4", ".mkv")), None))
        if any(audio is None for audio in (audio_paths[slot] for slot in slots)):
            raise ValueError(f"Missing chart audio in {source}")
        catalog.append({"id": folder.name, "title": field(first_data, "Title"), "artist": field(first_data, "Artist"), "charts": chart_paths, "audio": audio_paths, "background": background, "video": video})
        print(f"ADD {field(first_data, 'Title')}: image={background}, video={video}")
        if source.is_file(): archive.close()
    (STAGE / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    if len(catalog) != 7:
        raise ValueError(f"Expected seven four-key songs, found {len(catalog)}")
    backup = ROOT / "assets" / "song_import_old"
    safe_target(backup)
    if backup.exists():
        shutil.rmtree(backup)
    if SONGS.exists():
        SONGS.rename(backup)
    STAGE.rename(SONGS)
    if backup.exists():
        shutil.rmtree(backup)
    print(f"Imported {len(catalog)} songs")


if __name__ == "__main__":
    main()

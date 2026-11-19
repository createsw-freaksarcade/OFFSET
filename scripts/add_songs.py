"""Add the two supplied four-key beatmaps to the existing catalog."""

import json
import zipfile
from pathlib import Path

from import_songs import OSU_SONGS, SONGS, event_media, field, safe_target


def add_zip(prefix: str, catalog: list[dict]) -> None:
    source = next(OSU_SONGS.glob(prefix + "*.zip"))
    song_id = prefix
    if any(item["id"] == song_id for item in catalog):
        print(f"Already imported: {source.name}")
        return
    folder = SONGS / song_id
    safe_target(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        names = archive.namelist()
        by_basename = {Path(name).name.lower(): name for name in names}
        charts = []
        for name in names:
            if not name.lower().endswith(".osu"):
                continue
            data = archive.read(name).decode("utf-8-sig", "replace")
            if field(data, "Mode") != "3" or float(field(data, "CircleSize") or 0) != 4:
                continue
            notes = sum(bool(line) and line[0].isdigit() for line in data.split("[HitObjects]", 1)[-1].splitlines())
            charts.append((float(field(data, "OverallDifficulty") or 0), notes, name, data))
        if len(charts) < 4:
            raise ValueError(f"Expected four-key charts in {source}")
        charts.sort(key=lambda item: (item[0], item[1]))
        chosen = [charts[round(index * (len(charts) - 1) / 3)] for index in range(4)]

        def copy_media(reference: str | None) -> str | None:
            if not reference:
                return None
            actual = by_basename.get(Path(reference).name.lower())
            if actual is None:
                return None
            target = folder / Path(actual).name
            if not target.exists():
                target.write_bytes(archive.read(actual))
            return target.name

        chart_paths = []
        audio_paths = []
        for _, notes, name, data in chosen:
            target = folder / Path(name).name
            target.write_bytes(archive.read(name))
            chart_paths.append(target.name)
            audio_paths.append(copy_media(field(data, "AudioFilename")))
            print(field(data, "Version"), notes, "notes")
        first = chosen[0][3]
        background = copy_media(event_media(first, "0"))
        video = copy_media(event_media(first, "Video") or event_media(first, "1"))
        if not background or not all(audio_paths):
            raise ValueError(f"Missing background or audio in {source}")
        catalog.append({"id": song_id, "title": field(first, "Title"), "artist": field(first, "Artist"), "charts": chart_paths, "audio": audio_paths, "background": background, "video": video})
        print("Added", field(first, "Title"), "video", video)


def main() -> None:
    manifest = SONGS / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    for prefix in ("2361526", "2416410"):
        add_zip(prefix, catalog)
    manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

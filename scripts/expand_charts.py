"""Import every supplied original four-key chart."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from import_songs import OSU_SONGS, SONGS, TETO_ZIP, field


LABELS = {
    1: ("EXTREME",),
    2: ("HARD", "EXTREME"),
    4: ("EASY", "NORMAL", "HARD", "EXTREME"),
    5: ("EASY", "NORMAL", "HARD", "HYPER", "EXTREME"),
    6: ("EASY", "NORMAL", "HARD", "HYPER", "EXPERT", "EXTREME"),
}


def main() -> None:
    manifest = SONGS / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    for song in catalog:
        song_id = song["id"]
        source = TETO_ZIP if song_id == "2489547" else next(OSU_SONGS.glob(song_id + " *"))
        archive = zipfile.ZipFile(source) if source.is_file() else None
        names = archive.namelist() if archive else [p.relative_to(source).as_posix() for p in source.rglob("*.osu")]
        charts = []
        for name in names:
            if not name.lower().endswith(".osu"):
                continue
            data = (archive.read(name) if archive else (source / name).read_bytes()).decode("utf-8-sig", "replace")
            if field(data, "Mode") != "3" or float(field(data, "CircleSize") or 0) != 4:
                continue
            count = sum(line[:1].isdigit() for line in data.split("[HitObjects]", 1)[-1].splitlines())
            charts.append((float(field(data, "OverallDifficulty") or 0), count, name, data))
        if archive:
            archive.close()
        charts.sort(key=lambda item: (item[0], item[1]))
        if not charts:
            raise ValueError(f"No four-key charts: {source}")
        if len(charts) > 6:
            labels = tuple(["EASY", "NORMAL", "HARD"] + [f"HYPER {i+1}" for i in range(len(charts)-4)] + ["EXTREME"])
        else:
            labels = LABELS[len(charts)]
        folder = SONGS / song_id
        existing = {name: audio for name, audio in zip(song["charts"], song["audio"]) if name and audio}
        fallback_audio = next(audio for audio in song["audio"] if audio)
        selected = []
        for _, _, name, data in charts:
            target = folder / Path(name).name
            if not target.exists():
                target.write_text(data, encoding="utf-8-sig")
            audio_name = Path(field(data, "AudioFilename")).name
            if not (folder / audio_name).exists():
                audio_name = existing.get(target.name, fallback_audio)
            selected.append((target.name, audio_name, field(data, "Version"), False))
        song["charts"] = [item[0] for item in selected]
        song["audio"] = [item[1] for item in selected]
        song["chart_names"] = [item[2] for item in selected]
        song["labels"] = labels
        song.pop("generated", None)
        print(f"{song_id} {song['title']}: {len(selected)} original charts")
    manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

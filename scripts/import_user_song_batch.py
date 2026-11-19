"""Append the user's supplied osu!mania ZIP files to the local song catalog."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "assets" / "songs"
DESKTOP = Path(r"C:/Users/park7/OneDrive/Desktop")

ZIP_NAMES = (
    "2613662 StelLive Universe - Heart Score.zip",
    "1277503 Umeboshi Chazuke - Panic! Pop'n! Picnic! (2019 REMASTER).zip",
    "1667815 Street - Phi.zip",
    "1744186 cosMo@BousouP feat Hatsune Miku - Machinegun Poem Doll.zip",
    "1840509 boa - Duvet.zip",
    "1894825 kessoku band - Guitar to Kodoku to Aoi Hoshi.zip",
    "1925721 Ludicin - Fallen Symphony.zip",
    "2105540 Christell - Dubidubidu (Cut Ver).zip",
    "2124747 goreshit - fake ass bitches (Cut Ver).zip",
    "2136188 Laur - SYSTEM ERROR.zip",
    "2143210 Mitsukiyo - Dive into Summer.zip",
    "2161669 Hechizeros Band x Koji Kondo - El Sonidito x Athletic Theme.zip",
    "2168317 DECO_27 - The Vampire feat Hatsune Miku.zip",
    "2175251 DECO_27 - Rabbit Hole feat Hatsune Miku.zip",
    "2181733 a crowd of rebellion - Nex_us.zip",
    "2192542 katagiri - #WE_STILL_LOVE_PERFUME.zip",
    "2200258 Kashii Moimi feat KAFU - Cat Loving (kageminori bootleg).zip",
    "2229950 Yoshino - Konton Boogie.zip",
    "2254087 Zachz Winner - doodle.zip",
    "2266951 Ludicin - Everlasting Eternity.zip",
    "2273820 SAWTOWNE - M@GICAL_CURE! LOVE _3 SHOT!.zip",
    "2278375 32ki feat Hatsune Miku & Kasane Teto - Obsolete Meat.zip",
    "2299124 DECO_27 - Monitoring feat Hatsune Miku.zip",
    "2321063 Ave Mujica - Masuerade Rhapsody Reuest.zip",
    "2365717 GAVORN, TRXSHBXY, Scythermane - GARAMARARAM FUNK.zip",
    "2367084 Mrs GREEN APPLE - Ao to Natsu (katagiri Bootleg) (Sped Up & Cut Ver).zip",
    "2368620 beatMARIO x MARON - Chou Night of Knights.zip",
    "2420331 hiroki - Which one.zip",
    "2473741 Kenshi Yonezu - IRIS OUT.zip",
    "2513917 Camellia - Hello (BPM) 2023.zip",
    "2528018 Laur - Calamity of the Mystic Garden _ Doom.zip",
    "2554830 De Lux - Cool Up.zip",
    "2555216 Airi Kanna - I'm invincible.zip",
)

LABELS = ("EASY", "NORMAL", "HARD", "HYPER", "EXTREME", "EXPERT")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")


def field(data: str, name: str) -> str:
    result = re.search(rf"^{re.escape(name)}\s*:\s*(.+)$", data, re.M)
    return result.group(1).strip() if result else ""


def event_background(data: str) -> str | None:
    events = data.split("[Events]", 1)
    if len(events) < 2:
        return None
    for line in events[1].splitlines():
        parts = line.strip().split(",", 2)
        if len(parts) == 3 and parts[0].strip() in {"0", "Background"}:
            return parts[2].split(",", 1)[0].strip().strip('"')
    return None


def copy_member(archive: zipfile.ZipFile, members: dict[str, str], reference: str | None, target: Path) -> str | None:
    if not reference:
        return None
    member = members.get(Path(reference).name.lower())
    if member is None:
        return None
    output = target / Path(member).name
    if not output.exists():
        output.write_bytes(archive.read(member))
    return output.name


def choose_charts(charts):
    charts.sort(key=lambda item: (item[0], item[1], item[2].lower()))
    if len(charts) <= len(LABELS):
        return charts
    return [charts[round(index * (len(charts) - 1) / (len(LABELS) - 1))] for index in range(len(LABELS))]


def import_archive(source: Path, catalog: list[dict]) -> str:
    song_id = source.name.split(" ", 1)[0]
    if any(item["id"] == song_id for item in catalog):
        return f"SKIP existing {song_id}"
    with zipfile.ZipFile(source) as archive:
        members = {Path(name).name.lower(): name for name in archive.namelist() if not name.endswith("/")}
        charts = []
        for name in archive.namelist():
            if not name.lower().endswith(".osu"):
                continue
            data = archive.read(name).decode("utf-8-sig", "replace")
            if field(data, "Mode") != "3" or round(float(field(data, "CircleSize") or 0)) != 4:
                continue
            count = sum(line[:1].isdigit() for line in data.split("[HitObjects]", 1)[-1].splitlines())
            charts.append((float(field(data, "OverallDifficulty") or 0), count, name, data))
        if not charts:
            return f"SKIP no 4K chart {source.name}"
        selected = choose_charts(charts)
        folder = SONGS / song_id
        folder.mkdir(parents=True, exist_ok=False)
        chart_names, audio_names = [], []
        for _, _, name, data in selected:
            chart_name = Path(name).name
            (folder / chart_name).write_bytes(archive.read(name))
            chart_names.append(chart_name)
            audio = copy_member(archive, members, field(data, "AudioFilename"), folder)
            if audio is None:
                raise ValueError(f"missing audio for {source.name}")
            audio_names.append(audio)
        first_data = selected[0][3]
        background = copy_member(archive, members, event_background(first_data), folder)
        if background is None:
            image = next((name for name in members.values() if Path(name).suffix.lower() in IMAGE_SUFFIXES), None)
            background = copy_member(archive, members, image, folder)
        if background is None:
            raise ValueError(f"missing background image for {source.name}")
        catalog.append({
            "id": song_id,
            "title": field(first_data, "Title"),
            "artist": field(first_data, "Artist"),
            "charts": chart_names,
            "audio": audio_names,
            "background": background,
            "video": None,
            "chart_names": [field(data, "Version") for _, _, _, data in selected],
            "labels": list(LABELS[:len(selected)]),
        })
        return f"ADD {song_id}: {field(first_data, 'Title')} ({len(selected)} 4K charts)"


def main() -> None:
    manifest = SONGS / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    report = []
    for name in ZIP_NAMES:
        source = DESKTOP / name
        if not source.exists():
            report.append(f"MISSING {name}")
            continue
        try:
            report.append(import_archive(source, catalog))
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            report.append(f"ERROR {name}: {error}")
    manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    print(f"TOTAL {len(catalog)} songs")


if __name__ == "__main__":
    main()

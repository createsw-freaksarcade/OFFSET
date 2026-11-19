"""Import supplied .osz files, merging charts that belong to the same song."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "assets" / "songs"
DOWNLOADS = Path(r"C:/Users/park7/Downloads")
ARCHIVES = (
    "2524611 ZXKAI, slxughter - NO BATIDAO.osz", "1818450 HAKOS BAELZ - PLAY DICE!.osz",
    "2513899 Shu feat. Amau Syrup - Tono! Goranshin!.osz", "2438960 Aitsuki Nakuru - Ai no Zanshi.osz",
    "2543663 Maro Note - UNA ALARM.osz", "2574711 Kaga Sumire - Lead Control.osz",
    "2597846 Otonose Kanade - You & aIzu.osz", "2510087 9Lana - BALALAIKA.osz",
    "2595229 9lana - BALALAIKA.osz", "2058416 Ado - Show.osz", "2090452 Ado - unravel.osz",
    "1864902 Ado - God-ish.osz", "1507514 Ado - USSEEWA.osz", "1706026 Coda - JoJo Openings ! [4k PACK].osz",
    "932914 Orangestar - Mikansei Time Limiter.osz", "1751800 Orangestar - Surges feat. Kase & Loin.osz",
    "2312875 W&W - OIIA OIIA (spinning cat).osz", "2045217 Maxwell The Cat - Cat spinning.osz",
    "2157900 The Kiffness x Lonely Cat - Sometimes I'm Alone (Singing Cat).osz", "986700 NYAN CAT - NYAN CAT.osz",
    "1917603 Maxwell The Cat - Maxwell The Cat.osz", "2515207 TAK - PPPP feat. Hatsune Miku, Kasane Teto.osz",
    "2434762 Parry Gripp - Raining Tacos.osz",
)
IMAGES = (".jpg", ".jpeg", ".png", ".webp")


def field(data: str, name: str) -> str:
    match = re.search(rf"^{re.escape(name)}\s*:\s*(.+)$", data, re.M)
    return match.group(1).strip() if match else ""


def key(title: str, artist: str) -> str:
    return re.sub(r"[^\w]+", "", f"{title}{artist}".casefold())


def background(data: str) -> str | None:
    part = data.split("[Events]", 1)
    if len(part) < 2:
        return None
    for line in part[1].splitlines():
        bits = line.strip().split(",", 2)
        if len(bits) == 3 and bits[0].strip() in {"0", "Background"}:
            return bits[2].split(",", 1)[0].strip().strip('"')
    return None


def member_for(members: dict[str, str], name: str | None) -> str | None:
    return members.get(Path(name).name.casefold()) if name else None


def write_member(archive: zipfile.ZipFile, member: str, folder: Path, prefix: str) -> str:
    suffix = Path(member).suffix
    target = folder / f"{prefix}_{hashlib.sha1(member.encode()).hexdigest()[:8]}{suffix}"
    if not target.exists():
        target.write_bytes(archive.read(member))
    return target.name


def extract_charts(archive: zipfile.ZipFile):
    result = []
    for name in archive.namelist():
        if not name.lower().endswith(".osu"):
            continue
        raw = archive.read(name)
        data = raw.decode("utf-8-sig", "replace")
        try:
            is_4k = field(data, "Mode") == "3" and round(float(field(data, "CircleSize") or 0)) == 4
        except ValueError:
            is_4k = False
        if is_4k:
            result.append((name, raw, data))
    return result


def main() -> None:
    manifest = SONGS / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    by_key = {key(song["title"], song["artist"]): song for song in catalog}
    report = []
    for archive_name in ARCHIVES:
        source = DOWNLOADS / archive_name
        if not source.exists():
            report.append(f"MISSING {archive_name}")
            continue
        try:
            with zipfile.ZipFile(source) as archive:
                charts = extract_charts(archive)
                if not charts:
                    report.append(f"SKIP no 4K chart: {archive_name}")
                    continue
                first_data = charts[0][2]
                song_key = key(field(first_data, "Title"), field(first_data, "Artist"))
                song = by_key.get(song_key)
                archive_id = Path(archive_name).name.split(" ", 1)[0]
                if song is None:
                    song = {"id": archive_id, "title": field(first_data, "Title"), "artist": field(first_data, "Artist"), "charts": [], "audio": [], "background": None, "video": None, "chart_names": [], "labels": []}
                    catalog.append(song)
                    by_key[song_key] = song
                folder = SONGS / song["id"]
                folder.mkdir(parents=True, exist_ok=True)
                members = {Path(name).name.casefold(): name for name in archive.namelist() if not name.endswith("/")}
                existing_hashes = {hashlib.sha1((folder / chart).read_bytes()).hexdigest() for chart in song["charts"] if (folder / chart).exists()}
                added = 0
                for index, (chart_member, raw, data) in enumerate(charts):
                    digest = hashlib.sha1(raw).hexdigest()
                    if digest in existing_hashes:
                        continue
                    audio_member = member_for(members, field(data, "AudioFilename"))
                    if audio_member is None:
                        continue
                    prefix = f"{archive_id}_{index}"
                    chart_name = write_member(archive, chart_member, folder, prefix)
                    audio_name = write_member(archive, audio_member, folder, f"{archive_id}_audio")
                    song["charts"].append(chart_name)
                    song["audio"].append(audio_name)
                    song["chart_names"].append(field(data, "Version"))
                    song["labels"].append("HARD")
                    existing_hashes.add(digest)
                    added += 1
                if song["background"] is None:
                    candidate = member_for(members, background(first_data))
                    if candidate is None:
                        candidate = next((name for name in members.values() if Path(name).suffix.casefold() in IMAGES), None)
                    if candidate:
                        song["background"] = write_member(archive, candidate, folder, f"{archive_id}_background")
                if not song["background"]:
                    raise ValueError("background image missing")
                report.append(f"{'MERGE' if added and song['id'] != archive_id else 'ADD'} {archive_id}: {song['title']} (+{added} 4K charts)")
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            report.append(f"ERROR {archive_name}: {error}")
    manifest.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    print(f"TOTAL {len(catalog)} songs")


if __name__ == "__main__":
    main()

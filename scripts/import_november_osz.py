"""Import the supplied osu!mania archives, merging duplicate song entries."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "assets" / "songs"
DOWNLOADS = Path(r"C:/Users/park7/Downloads")
ARCHIVES = (
    "838465 Umeboshi Chazuke - Bison Charge.osz",
    "400078 Kurokotei - Galaxy Collapse.osz",
    "277421 Lindsey Stirling - Senbonzakura.osz",
    "2558979 Akane Lize - Festa!.osz",
    "2555177 Aokumo Rin - Rumor.osz",
    "2637990 Cogane Rang - Horang Pungnyuga.osz",
    "2555261 Yuzuha Riko - Yuusha.osz",
    "2595298 Airi Kanna - The Last Flower (Acoustic Ver.).osz",
    "2558358 StelLive Cliche - Shooting Star.osz",
    "2597490 imase - NIGHT DANCER (Cut Ver.).osz",
    "2340442 DECO_27 - Telepathy feat. Hatsune Miku.osz",
    "1213119 kemu feat. IA - Six trillion years and overnight story.osz",
    "301331 Orangestar feat.IA - Asu no Yozora Shoukaihan.osz",
    "2403602 9Lana - Loveit.osz",
    "2547173 9Lana - Propose.osz",
    "741355 Various Artists - Lemon's Panty Shots Selections.osz",
    "2555047 Aiobahn +81 - DEMON'S SHOT (Trailer Version).osz",
    "2641761 Aiobahn +81 - DEMON'S SHOT feat. DEMONDICE (cut ver.).osz",
    "1350665 Orangestar - DAYBREAK FRONTLINE (feat.IA).osz",
    "618423 IA - DAYBREAK FRONTLINE.osz",
    "2585848 MIMI feat. KAFU - Hanataba.osz",
    "1749622 Hoshimachi Suisei - Stellar Stellar (Rabbit House Remix).osz",
    "1660001 Hoshimachi Suisei - Stellar Stellar.osz",
    "2060770 Hoshimachi Suisei - Stellar Stellar.osz",
    "2122907 Hoshimachi Suisei - phony.osz",
    "2402920 BilliumMoto - Stained Satin.osz",
    "2628599 milet - Sunny (TV Size).osz",
    "999747 Thaehan - Yuujou.osz",
    "934901 Corechan - Gabe is running in the 90's.osz",
    "2322717 Yoshida Yasei - Override.osz",
    "1980711 Plum - R.osz",
    "2242394 Plum - R.osz",
    "2364677 Plum - R.osz",
    "1917656 Plum - R.osz",
    "1436873 t+pazolite - Cheatreal.osz",
    "1808461 inabakumori - Lost Umbrella.osz",
    "790025 Kagamine Rin - Lost One's Weeping.osz",
    "2032437 Orangestar - DAYBREAK FRONTLINE ver. Rap.osz",
    "1742708 Viichan - Daybreak Frontline (Cover).osz",
)
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def field(chart: str, name: str) -> str:
    match = re.search(rf"^{re.escape(name)}\s*:\s*(.+)$", chart, re.M)
    return match.group(1).strip() if match else ""


def song_key(title: str, artist: str) -> str:
    return re.sub(r"[^\w]+", "", f"{title}{artist}".casefold())


def member_for(members: dict[str, str], name: str | None) -> str | None:
    return members.get(Path(name).name.casefold()) if name else None


def background_name(chart: str) -> str | None:
    events = chart.split("[Events]", 1)
    if len(events) != 2:
        return None
    for line in events[1].splitlines():
        values = line.strip().split(",", 2)
        if len(values) == 3 and values[0].strip() in {"0", "Background"}:
            return values[2].split(",", 1)[0].strip().strip('"')
    return None


def four_key_charts(archive: zipfile.ZipFile):
    charts = []
    for member in archive.namelist():
        if not member.lower().endswith(".osu"):
            continue
        raw = archive.read(member)
        text = raw.decode("utf-8-sig", "replace")
        try:
            is_four_key = field(text, "Mode") == "3" and round(float(field(text, "CircleSize") or 0)) == 4
        except ValueError:
            is_four_key = False
        if is_four_key:
            charts.append((member, raw, text))
    return charts


def copy_member(archive: zipfile.ZipFile, member: str, destination: Path, prefix: str) -> str:
    suffix = Path(member).suffix
    name = f"{prefix}_{hashlib.sha1(member.encode()).hexdigest()[:8]}{suffix}"
    target = destination / name
    if not target.exists():
        target.write_bytes(archive.read(member))
    return name


def main() -> None:
    catalog_path = SONGS / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    by_key = {song_key(item["title"], item["artist"]): item for item in catalog}
    report = []

    for archive_name in ARCHIVES:
        source = DOWNLOADS / archive_name
        if not source.exists():
            report.append(f"MISSING {archive_name}")
            continue
        try:
            with zipfile.ZipFile(source) as archive:
                charts = four_key_charts(archive)
                if not charts:
                    report.append(f"SKIP no 4K chart: {archive_name}")
                    continue
                first = charts[0][2]
                title, artist = field(first, "Title"), field(first, "Artist")
                key = song_key(title, artist)
                song = by_key.get(key)
                archive_id = archive_name.split(" ", 1)[0]
                created = song is None
                if created:
                    song = {"id": archive_id, "title": title, "artist": artist, "charts": [], "audio": [], "background": None, "video": None, "chart_names": [], "labels": []}
                    catalog.append(song)
                    by_key[key] = song
                folder = SONGS / song["id"]
                folder.mkdir(parents=True, exist_ok=True)
                members = {Path(member).name.casefold(): member for member in archive.namelist() if not member.endswith("/")}
                existing_hashes = {hashlib.sha1((folder / name).read_bytes()).hexdigest() for name in song["charts"] if (folder / name).exists()}
                added = 0
                for index, (chart_member, raw, chart) in enumerate(charts):
                    digest = hashlib.sha1(raw).hexdigest()
                    if digest in existing_hashes:
                        continue
                    audio = member_for(members, field(chart, "AudioFilename"))
                    if audio is None:
                        continue
                    prefix = f"{archive_id}_{index}"
                    song["charts"].append(copy_member(archive, chart_member, folder, prefix))
                    song["audio"].append(copy_member(archive, audio, folder, f"{archive_id}_audio"))
                    song["chart_names"].append(field(chart, "Version") or f"Chart {index + 1}")
                    song["labels"].append("HARD")
                    existing_hashes.add(digest)
                    added += 1
                if song["background"] is None:
                    image = member_for(members, background_name(first))
                    image = image or next((member for member in members.values() if Path(member).suffix.casefold() in IMAGE_SUFFIXES), None)
                    if image:
                        song["background"] = copy_member(archive, image, folder, f"{archive_id}_background")
                report.append(f"{'ADD' if created else 'MERGE'} {archive_id}: {title} (+{added} 4K charts)")
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            report.append(f"ERROR {archive_name}: {error}")

    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    print(f"TOTAL {len(catalog)} songs")


if __name__ == "__main__":
    main()

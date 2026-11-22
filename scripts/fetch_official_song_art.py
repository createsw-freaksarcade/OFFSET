"""Fetch official YouTube artwork for catalog songs.

The downloaded image replaces only the runtime background/thumbnail reference.
The original beatmap background remains in the song directory as ``map_background``
metadata, so no supplied asset is deleted.

Usage:
    python scripts/fetch_official_song_art.py
    python scripts/fetch_official_song_art.py --ids 2558979 400078
    python scripts/fetch_official_song_art.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import requests
from PIL import Image


ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "assets" / "songs" / "catalog.json"
SONGS = ROOT / "assets" / "songs"
YTDLP = [sys.executable, "-m", "yt_dlp"]

# Some localized titles do not surface in an English search. These are checked
# official release pages or official artist uploads, kept here deliberately so
# they remain reproducible when artwork is refreshed.
MANUAL_ART = {
    "2558358": {
        "thumbnail": "https://i.ytimg.com/vi/XR81lQrRceg/maxresdefault.jpg",
        "url": "https://www.youtube.com/watch?v=XR81lQrRceg",
        "title": "스텔라이브 (StelLive) Cliché | '유성우'",
        "uploader": "스텔라이브 STELLIVE OFFICIAL",
    },
    "2641761": {
        "thumbnail": "https://is1-ssl.mzstatic.com/image/thumb/Music211/v4/20/a5/ab/20a5ab13-7ae3-4e34-aa40-5eb6e9c421c5/ANTCD-A0000021126.jpg/1200x630wp-60.jpg",
        "url": "https://music.apple.com/us/album/demons-shot-single/6813022242",
        "title": "DEMON'S SHOT - Single",
        "uploader": "Aiobahn +81 & DEMONDICE",
    },
}


def compact(value: str) -> str:
    return re.sub(r"[^a-z0-9가-힣ぁ-んァ-ン一-龥]", "", value.casefold())


def title_variants(value: str) -> set[str]:
    """Allow harmless catalog decorations without accepting another song."""
    lowered = value.casefold()
    base = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", lowered)
    base = re.sub(r"\bfeat\.?\s+.*$", " ", base)
    base = re.sub(r"\b(?:cut\s*ver(?:sion)?|tv\s*size|cover|4k\s*pack)\b", " ", base)
    options = {compact(value), compact(base)}
    return {item for item in options if len(item) >= 5}


def artist_variants(value: str) -> set[str]:
    """Return meaningful credited-artist fragments for source verification."""
    lowered = value.casefold()
    parts = re.split(r"\s*(?:feat\.?|featuring|,|&|\+| x )\s*", lowered)
    values = {compact(lowered), *(compact(part) for part in parts)}
    return {item for item in values if len(item) >= 4 and item not in {"variousartists"}}


def candidates(title: str, artist: str) -> list[dict[str, str]]:
    # Keep the artist and title only. Appending English marketing terms makes
    # YouTube skip many Korean/Japanese cover uploads from the actual artist.
    query = f"{artist} {title}"
    command = [
        *YTDLP, "--no-playlist", "--skip-download", "--quiet", "--no-warnings", "--encoding", "utf-8",
        "--print", "%(id)s\t%(title)s\t%(uploader)s\t%(thumbnail)s\t%(webpage_url)s\t%(view_count)s",
        f"ytsearch12:{query}",
    ]
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(command, text=True, encoding="utf-8", errors="replace", capture_output=True, check=False, env=environment)
    if result.returncode:
        raise RuntimeError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "YouTube search failed")
    rows = []
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) != 6 or not fields[3].startswith("http"):
            continue
        row = dict(zip(("id", "title", "uploader", "thumbnail", "url", "views"), fields))
        try:
            row["views"] = int(row["views"] or 0)
        except ValueError:
            row["views"] = 0
        rows.append(row)
    return rows


def choose(rows: list[dict[str, str]], title: str, artist: str) -> dict[str, str] | None:
    title_keys, artist_keys = title_variants(title), artist_variants(artist)
    title_matches = [row for row in rows if any(key in compact(row["title"]) for key in title_keys)]
    if not title_matches:
        return None
    verified = [row for row in title_matches if any(key in compact(f"{row['title']} {row['uploader']}") for key in artist_keys)]
    # A known credited artist must appear in the source metadata. This avoids
    # replacing a song with a popular but unrelated cover or reupload.
    if artist_keys and not verified:
        return None
    candidates = verified or title_matches
    def score(row: dict[str, str]) -> tuple[int, int, int]:
        haystack = compact(f"{row['title']} {row['uploader']}")
        # Once the exact title test above passes, popularity is the primary
        # signal. It reliably promotes original uploads over tiny reuploads.
        return (
            int(row.get("views", 0)),
            1 if any(key in haystack for key in artist_keys) else 0,
            1 if "official" in row["title"].casefold() else 0,
        )
    return max(candidates, key=score, default=None)


def save_image(url: str, target: Path) -> None:
    response = requests.get(url, timeout=30, headers={"User-Agent": "OFFSET artwork fetcher/1.0"})
    response.raise_for_status()
    temporary = target.with_suffix(".download")
    temporary.write_bytes(response.content)
    try:
        with Image.open(temporary) as image:
            image = image.convert("RGB")
            image.thumbnail((1920, 1080), Image.Resampling.LANCZOS)
            image.save(target, "JPEG", quality=95, subsampling=0, optimize=True)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", nargs="*", help="Only process these beatmap-set IDs.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="Refetch songs that already have an official image.")
    args = parser.parse_args()
    wanted = set(args.ids or ())
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    changed = 0
    for number, song in enumerate(catalog, 1):
        song_id = str(song["id"])
        if wanted and song_id not in wanted:
            continue
        target = SONGS / song_id / f"{song_id}_official_cover.jpg"
        if song.get("official_art") and target.exists() and not args.replace:
            continue
        try:
            chosen = MANUAL_ART.get(song_id) or choose(candidates(song["title"], song["artist"]), song["title"], song["artist"])
            if chosen is None:
                raise RuntimeError("No usable YouTube thumbnail")
            print(f"[{number}/{len(catalog)}] {song['title']} ← {chosen['title']} ({chosen['uploader']})")
            if args.dry_run:
                continue
            if "map_background" not in song:
                song["map_background"] = song.get("background")
            save_image(chosen["thumbnail"], target)
            song["background"] = target.name
            song["official_art"] = {"video_url": chosen["url"], "video_title": chosen["title"], "channel": chosen["uploader"]}
            changed += 1
            # Persist each success: a long network batch may be interrupted.
            CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as error:
            print(f"SKIP {song_id} {song['title']}: {error}", file=sys.stderr)
    if changed:
        CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {changed} songs")


if __name__ == "__main__":
    main()

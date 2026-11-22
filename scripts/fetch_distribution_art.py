"""Use official music-distribution artwork instead of video thumbnails.

Only Apple Music/iTunes catalog matches are used. Gameplay videos, rhythm-game
uploads, fan covers and reaction thumbnails are intentionally never queried.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from fetch_official_song_art import CATALOG, SONGS, save_image, title_variants


API = "https://itunes.apple.com/search"


def compact(value: str) -> str:
    return re.sub(r"[^a-z0-9가-힣ぁ-んァ-ン一-龥]", "", value.casefold())


def artwork_url(url: str) -> str:
    return re.sub(r"/\d+x\d+bb\.(?:jpg|png)$", "/1200x1200bb.jpg", url)


def primary_artist(value: str) -> str:
    """The original/cover artist, excluding featured vocalists.

    A featured singer alone is deliberately not enough to validate artwork:
    it is how unrelated covers were being accepted before.
    """
    main = re.split(r"\s*(?:feat\.?|featuring|,|&|\+| x )\s*", value.casefold(), maxsplit=1)[0]
    return compact(main)


def get_json(params: dict) -> dict:
    """Request gently; iTunes rate-limits broad concurrent catalog searches."""
    last_error = None
    for attempt in range(4):
        try:
            response = requests.get(API, params=params, timeout=20, headers={"User-Agent": "OFFSET official-art verifier/1.0"})
            if response.status_code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as error:
            last_error = error
            if attempt < 3:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(str(last_error or "official catalog request failed"))


def find_song(song: dict) -> dict | None:
    params = {"term": f"{song['artist']} {song['title']}", "media": "music", "entity": "song", "limit": 25, "country": "US"}
    payload = get_json(params)
    titles = title_variants(song["title"])
    expected_artist = primary_artist(song["artist"])
    # A result must have the same normalised track title and its credited
    # primary artist must contain the catalog's primary artist.  We prefer a
    # false negative (keep the mapper background) over a false positive.
    matches = [
        item for item in payload.get("results", [])
        if compact(item.get("trackName", "")) in titles
        and item.get("artworkUrl100")
        and expected_artist
        and expected_artist in compact(item.get("artistName", ""))
    ]
    if not matches:
        return None
    matches.sort(key=lambda item: item.get("trackTimeMillis", 0), reverse=True)
    return matches[0]


def fetch(song: dict, dry_run: bool = False) -> tuple[str, dict | None, str | None]:
    try:
        item = find_song(song)
        if item is None:
            return str(song["id"]), None, "no official distribution match"
        if not dry_run:
            target = SONGS / song["id"] / f"{song['id']}_official_cover.jpg"
            save_image(artwork_url(item["artworkUrl100"]), target)
        return str(song["id"]), item, None
    except Exception as error:
        return str(song["id"]), None, str(error)


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply only exact official-distribution song artwork matches.")
    parser.add_argument("--ids", nargs="*", help="Only check these beatmap-set IDs.")
    parser.add_argument("--workers", type=int, default=2, help="Concurrent official catalog lookups (default: 2).")
    parser.add_argument("--dry-run", action="store_true", help="Verify sources without writing images or catalog entries.")
    args = parser.parse_args()
    full_catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    wanted = set(args.ids or ())
    catalog = [song for song in full_catalog if not wanted or str(song["id"]) in wanted]
    by_id = {str(song["id"]): song for song in catalog}
    updated = skipped = 0
    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, 3))) as pool:
        futures = {pool.submit(fetch, song, args.dry_run): song for song in catalog}
        for future in as_completed(futures):
            song_id, item, error = future.result()
            song = by_id[song_id]
            if item is None:
                skipped += 1
                print(f"SKIP {song['title']}: {error}")
                continue
            if args.dry_run:
                print(f"OK {song['title']} ← {item.get('artistName', '')} / {item.get('collectionName', '')}")
                continue
            song["background"] = f"{song_id}_official_cover.jpg"
            song["official_art"] = {
                "source": "Apple Music / iTunes",
                "url": item.get("trackViewUrl", ""),
                "source_title": item.get("trackName", ""),
                "source_artist": item.get("artistName", ""),
                "collection": item.get("collectionName", ""),
            }
            CATALOG.write_text(json.dumps(full_catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            updated += 1
            print(f"OK {song['title']} ← {item.get('artistName', '')}")
    print(f"Finished: {updated} verified official distribution covers, {skipped} retained mapper backgrounds.")


if __name__ == "__main__":
    main()

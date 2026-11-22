"""Fetch missing official song artwork concurrently and safely update the catalog."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from fetch_official_song_art import CATALOG, MANUAL_ART, SONGS, candidates, choose, save_image


def fetch(song: dict, replace: bool = False) -> tuple[str, dict | None, str | None]:
    song_id = str(song["id"])
    try:
        chosen = choose(candidates(song["title"], song["artist"]), song["title"], song["artist"])
        if chosen is None:
            chosen = MANUAL_ART.get(song_id)
        if chosen is None:
            return song_id, None, "no exact title match"
        target = SONGS / song_id / f"{song_id}_official_cover.jpg"
        save_image(chosen["thumbnail"], target)
        return song_id, chosen, None
    except Exception as error:
        return song_id, None, str(error)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--replace", action="store_true", help="Re-evaluate existing artwork by view count.")
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    missing = list(catalog) if args.replace else [song for song in catalog if not song.get("official_art")]
    by_id = {str(song["id"]): song for song in catalog}
    print(f"Searching artwork for {len(missing)} songs with {args.workers} workers.")
    updated = skipped = 0
    with ThreadPoolExecutor(max_workers=max(1, min(8, args.workers))) as pool:
        futures = {pool.submit(fetch, song, args.replace): song for song in missing}
        for future in as_completed(futures):
            song_id, chosen, error = future.result()
            song = by_id[song_id]
            if chosen is None:
                skipped += 1
                print(f"SKIP {song['title']}: {error}")
                continue
            if "map_background" not in song:
                song["map_background"] = song.get("background")
            song["background"] = f"{song_id}_official_cover.jpg"
            song["official_art"] = {"video_url": chosen["url"], "video_title": chosen["title"], "channel": chosen["uploader"], "views": int(chosen.get("views", 0))}
            CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            updated += 1
            print(f"OK {song['title']} ({updated}/{len(missing)})")
    print(f"Finished: {updated} updated, {skipped} skipped.")


if __name__ == "__main__":
    main()

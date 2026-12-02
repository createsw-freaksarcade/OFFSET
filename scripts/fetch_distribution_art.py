"""Apply exact credited song artwork and create a YouTube review list otherwise."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from fetch_official_song_art import CATALOG, SONGS, save_image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ITUNES_API = "https://itunes.apple.com/search"
YTDLP = [sys.executable, "-m", "yt_dlp"]


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFC", value).casefold()
    return " ".join(value.split())


def compact(value: str) -> str:
    return re.sub(r"[^a-z0-9가-힣ぁ-んァ-ン一-龥]", "", normalize(value))


def request_json(url: str, params: dict) -> dict:
    last_error = "request failed"
    for attempt in range(4):
        try:
            response = requests.get(url, params=params, timeout=25, headers={"User-Agent": "OFFSET artwork verifier/1.0"})
            if response.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as error:
            last_error = str(error)
            if isinstance(error, requests.HTTPError) and error.response is not None and error.response.status_code in (403, 404):
                break
            if attempt < 3:
                time.sleep(attempt + 1)
    raise RuntimeError(last_error)


def musicbrainz_candidates(song: dict) -> list[dict]:
    """Get exact credited releases and front covers from MusicBrainz/CAA."""
    query = f'recording:"{song["title"]}" AND artist:"{song["artist"]}"'
    payload = request_json("https://musicbrainz.org/ws/2/recording/", {
        "query": query, "fmt": "json", "limit": 10,
    })
    exact = []
    for recording in payload.get("recordings", []):
        if normalize(recording.get("title", "")) != normalize(song["title"]):
            continue
        credits = recording.get("artist-credit", [])
        names = [credit.get("artist", {}).get("name", "") for credit in credits if isinstance(credit, dict)]
        if normalize(" ".join(names)) != normalize(song["artist"]):
            continue
        for release in recording.get("releases", []):
            if release.get("status") not in (None, "Official"):
                continue
            mbid = release.get("id")
            if not mbid:
                continue
            try:
                art = request_json(f"https://coverartarchive.org/release/{mbid}", {})
            except RuntimeError:
                continue
            for cover in art.get("images", []):
                if cover.get("front") and cover.get("image"):
                    exact.append({
                        "title": recording["title"], "artist": " ".join(names),
                        "url": cover["image"], "release": release.get("title", ""),
                        "source_url": f"https://musicbrainz.org/release/{mbid}",
                    })
                    break
    return exact


def exact_distribution_match(song: dict) -> dict | None:
    try:
        payload = request_json(ITUNES_API, {
            "term": f"{song['artist']} {song['title']}", "media": "music", "entity": "song", "limit": 50, "country": "US",
        })
        expected_title, expected_artist = normalize(song["title"]), normalize(song["artist"])
        matches = [item for item in payload.get("results", [])
            if normalize(item.get("trackName", "")) == expected_title
            and normalize(item.get("artistName", "")) == expected_artist
            and item.get("artworkUrl100")]
        if len(matches) == 1:
            return {"artworkUrl100": matches[0]["artworkUrl100"], "trackViewUrl": matches[0].get("trackViewUrl", ""),
                    "trackName": matches[0]["trackName"], "artistName": matches[0]["artistName"],
                    "collectionName": matches[0].get("collectionName", ""), "source": "Apple Music / iTunes"}
    except RuntimeError:
        pass
    try:
        matches = musicbrainz_candidates(song)
    except RuntimeError:
        return None
    if len(matches) == 1:
        item = matches[0]
        return {"artworkUrl100": item["url"], "trackViewUrl": item["source_url"],
                "trackName": item["title"], "artistName": item["artist"],
                "collectionName": item["release"], "source": "MusicBrainz / Cover Art Archive"}
    return None


def youtube_candidates(song: dict) -> list[dict]:
    query = f"{song['artist']} {song['title']}"
    command = [*YTDLP, "--no-playlist", "--skip-download", "--quiet", "--no-warnings",
        "--print", "%(id)s\t%(title)s\t%(uploader)s\t%(thumbnail)s\t%(webpage_url)s",
        f"ytsearch15:{query}"]
    result = subprocess.run(command, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-300:] or "YouTube search failed")
    rows = []
    expected_title = compact(song["title"])
    expected_artist = compact(song["artist"])
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) != 5:
            continue
        video_id, title, uploader, thumbnail, url = fields
        title_key, uploader_key = compact(title), compact(uploader)
        if expected_title and expected_title in title_key and expected_artist and expected_artist in compact(title + " " + uploader):
            rows.append({"id": video_id, "title": title, "uploader": uploader, "thumbnail": thumbnail,
                         "url": url or f"https://www.youtube.com/watch?v={video_id}",
                         "channel_match": expected_artist in uploader_key})
    return rows


def apply_image(song: dict, item: dict, source: str, dry_run: bool) -> None:
    song_id = str(song["id"])
    filename = f"{song_id}_official_cover.jpg"
    if not dry_run:
        image_url = item["artworkUrl100"]
        image_url = re.sub(r"/\d+x\d+bb\.(?:jpg|png)$", "/1200x1200bb.jpg", image_url)
        save_image(image_url, SONGS / song_id / filename)
        song["map_background"] = song.get("map_background", song.get("background"))
        song["background"] = filename
        song["official_art"] = {
        "source": source,
            "url": item.get("trackViewUrl", ""),
            "source_title": item.get("trackName", ""),
            "source_artist": item.get("artistName", ""),
            "collection": item.get("collectionName", ""),
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", nargs="*")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    songs = json.loads(CATALOG.read_text(encoding="utf-8"))
    wanted = set(args.ids or [])
    todo = [song for song in songs if not wanted or str(song["id"]) in wanted]
    applied = 0
    review = []
    for index, song in enumerate(todo, 1):
        print(f"[{index}/{len(todo)}] {song['artist']} — {song['title']}", flush=True)
        try:
            match = exact_distribution_match(song)
            if match:
                apply_image(song, match, match.get("source", "Apple Music / iTunes"), args.dry_run)
                applied += 1
                print(f"  적용: {match['trackName']} / {match['artistName']}", flush=True)
            else:
                candidates = youtube_candidates(song)
                # Only a unique title+artist candidate uploaded by a channel
                # whose name also identifies the artist is safe to auto-use.
                trusted = [row for row in candidates if row["channel_match"]]
                if len(trusted) == 1:
                    item = {"artworkUrl100": trusted[0]["thumbnail"], "trackViewUrl": trusted[0]["url"],
                            "trackName": trusted[0]["title"], "artistName": trusted[0]["uploader"], "collectionName": "YouTube"}
                    apply_image(song, item, "YouTube artist channel", args.dry_run)
                    applied += 1
                    print(f"  적용: {trusted[0]['title']} / {trusted[0]['uploader']}", flush=True)
                else:
                    review.append({"id": str(song["id"]), "artist": song["artist"], "title": song["title"],
                                   "candidates": candidates[:5]})
                    print(f"  보류: 영상 후보 {len(candidates)}개", flush=True)
        except Exception as error:
            review.append({"id": str(song["id"]), "artist": song["artist"], "title": song["title"],
                           "candidates": [], "error": str(error)})
            print(f"  검색 실패, 보류 목록에 기록: {error}", flush=True)
        if not args.dry_run:
            CATALOG.write_text(json.dumps(songs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_review(review)
    write_review(review)
    print(f"완료: 이미지 {applied}곡 적용, {len(review)}곡은 링크 검토 목록에 기록했습니다.", flush=True)


def write_review(review: list[dict]) -> None:
    report_path = CATALOG.parents[2] / "artwork-review.md"
    lines = ["# 이미지 검토가 필요한 곡", "", "후보 영상은 제목과 유튜브 업로더 이름을 함께 확인해 주세요.", ""]
    for song in review:
        lines.append(f"## {song['artist']} — {song['title']} ({song['id']})")
        if song.get("error"):
            lines.append(f"검색 실패: {song['error']}")
        if not song["candidates"]:
            lines.append("영상 후보가 없습니다.")
        for row in song["candidates"]:
            lines.append(f"- [{row['title']} — 업로더: {row['uploader']}]({row['url']})")
        lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Build the public song metadata from the current local song library."""
import base64
import io
import json
from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageOps
from .audio_info import audio_duration
from .difficulty import _highest_bpm


@lru_cache(maxsize=2048)
def chart_bpm(path, size, modified):
    return round(_highest_bpm(path))


@lru_cache(maxsize=512)
def cover_data(path, size, modified):
    try:
        with Image.open(path) as source:
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), (128, 128), method=Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            image.save(buffer, format='WEBP', quality=65)
            return 'data:image/webp;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')
    except (OSError, ValueError):
        return None


def catalog_snapshot(song_root: Path):
    manifest = json.loads((song_root / 'catalog.json').read_text(encoding='utf-8-sig'))
    if not isinstance(manifest, list):
        raise ValueError('잘못된 곡 목록입니다.')
    songs = []
    for entry in manifest:
        song_id = str(entry['id'])
        folder = (song_root / song_id).resolve()
        if folder.parent != song_root.resolve() or not folder.is_dir():
            continue
        charts = []
        for i, filename in enumerate(entry.get('charts', [])):
            chart = (folder / filename).resolve()
            if chart.parent != folder or not chart.is_file():
                continue
            def item(key, default):
                values = entry.get(key) or []
                return values[i] if i < len(values) else default
            audio_name = item('audio', None)
            audio = (folder / audio_name).resolve() if audio_name else None
            if audio and (audio.parent != folder or not audio.is_file()):
                continue
            chart_stat = chart.stat()
            charts.append({'id': filename, 'label': item('labels', '4K'), 'level': item('levels', 0),
                           'name': item('chart_names', filename), 'bpm': chart_bpm(chart, chart_stat.st_size, chart_stat.st_mtime_ns),
                           'length': round(audio_duration(audio))})
        if not charts:
            continue
        charts.sort(key=lambda c: (not isinstance(c['level'], (int, float)) or c['level'] <= 0, c['level'] if isinstance(c['level'], (int, float)) and c['level'] > 0 else 0))
        song = {'id': song_id, 'title': entry['title'], 'artist': entry['artist'], 'charts': charts}
        background = entry.get('background')
        if background:
            image_path = (folder / background).resolve()
            if image_path.parent == folder and image_path.is_file():
                info = image_path.stat()
                cover = cover_data(image_path, info.st_size, info.st_mtime_ns)
                if cover:
                    song['cover'] = cover
        songs.append(song)
    return songs


def sync_catalog(song_root, stop_event):
    """Publish this machine's library, retrying failures without blocking gameplay."""
    import hashlib
    import requests
    from .online_ranking import URL, _authenticate, _lock, load_profile
    from .user_data import user_file
    from .runtime import is_release
    if not is_release():
        return
    marker = user_file('stel_note_catalog_sync_owner.json')
    if not marker.is_file():
        return
    try:
        enabled = json.loads(marker.read_text(encoding='utf-8')).get('enabled') is True
    except (OSError, ValueError, AttributeError):
        return
    if not enabled:
        return
    last_digest = None
    while not stop_event.is_set():
        try:
            songs = catalog_snapshot(song_root)
            data = json.dumps(songs, ensure_ascii=False, separators=(',', ':'))
            digest = hashlib.sha256(data.encode('utf-8')).digest()
            if digest != last_digest:
                with _lock:
                    profile = load_profile()
                    if not profile.get('user_id') or not profile.get('refresh_token'):
                        raise ValueError('동기화 소유자 로그인이 필요합니다.')
                    headers = _authenticate(profile)
                    headers['Prefer'] = 'resolution=merge-duplicates,return=minimal'
                    response = requests.post(URL + '/rest/v1/offset_catalog?on_conflict=id',
                                             headers=headers, json={'id': 1, 'owner_id': profile['user_id'],
                                                                    'songs': songs}, timeout=20)
                    response.raise_for_status()
                last_digest = digest
        except (OSError, ValueError, KeyError, TypeError, requests.RequestException):
            pass
        stop_event.wait(5)

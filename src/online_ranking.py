"""Upload eligible best scores without blocking gameplay."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import requests
from .user_data import user_file
from .runtime import is_release

URL = 'https://noukuqrrnlafywugdesz.supabase.co'
KEY = 'sb_publishable_MhsmDFU2pbx_toUSfVUmBA_EButB8q2'
PROFILE = user_file('profile.json')
_lock = threading.Lock()


def load_profile():
    try:
        data = json.loads(PROFILE.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_profile(data):
    tmp = PROFILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(PROFILE)


def _authenticate(profile):
    headers = {'apikey': KEY, 'Content-Type': 'application/json'}
    refresh = profile.get('refresh_token')
    if refresh:
        response = requests.post(URL + '/auth/v1/token?grant_type=refresh_token', headers=headers,
                                 json={'refresh_token': refresh}, timeout=10)
    else:
        response = requests.post(URL + '/auth/v1/signup', headers=headers, json={}, timeout=10)
    response.raise_for_status()
    token = response.json()
    profile.update(refresh_token=token['refresh_token'], user_id=token['user']['id'])
    save_profile(profile)
    headers['Authorization'] = 'Bearer ' + token['access_token']
    return headers


def player_level(experience):
    return max(1, int(experience) // 1000 + 1)


def mode_details(modes):
    labels = []
    multiplier = 1.0
    if modes.auto:
        labels.append('AUTO')
        multiplier *= .25
    if modes.perfect_only:
        labels.append('PERFECT ONLY')
        multiplier *= 1.15
    if modes.no_miss:
        labels.append('NO MISS')
        multiplier *= 1.10
    if modes.pixel:
        labels.append('PIXEL')
        multiplier *= 1.15
    if modes.judgment != 'NORMAL':
        labels.append(modes.judgment)
        multiplier *= 1.20 if modes.judgment == 'HARD' else .70
    if modes.arrangement != 'NORMAL':
        labels.append(modes.arrangement)
        multiplier *= 1.10 if modes.arrangement == 'MAX RANDOM' else 1.05
    return ', '.join(labels), multiplier


def award_experience(chart_level, modes):
    labels, multiplier = mode_details(modes)
    level = max(1, int(chart_level or 1))
    gained = max(1, round(level * 10 * multiplier))
    with _lock:
        profile = load_profile()
        previous = max(0, int(profile.get('experience', 0)))
        current = previous + gained
        # Level 10, 20, 30, ... each award one ticket, including multi-level jumps.
        tickets = player_level(current) // 10 - player_level(previous) // 10
        profile['experience'] = current
        profile['nickname_tickets'] = max(0, int(profile.get('nickname_tickets', 0))) + tickets
        save_profile(profile)
    return gained, player_level(current), tickets, labels


def register_nickname(name, profile, change=False):
    if not is_release():
        with _lock:
            current = load_profile()
            if change:
                if int(current.get('nickname_tickets', 0)) < 1:
                    raise ValueError('변경권이 없습니다.')
                if name.strip().casefold() == current.get('nickname', '').strip().casefold():
                    raise ValueError('현재 닉네임과 같습니다.')
                current['nickname_tickets'] -= 1
            current['nickname'] = name
            current['nickname_registered'] = True
            save_profile(current)
            return True
    with _lock:
        current = load_profile()
        current.update({key: profile[key] for key in ('refresh_token', 'user_id') if key in profile and key not in current})
        if change:
            if int(current.get('nickname_tickets', 0)) < 1:
                raise ValueError('변경권이 없습니다.')
            if name.strip().casefold() == current.get('nickname', '').strip().casefold():
                raise ValueError('현재 닉네임과 같습니다.')
        headers = _authenticate(current)
        headers['Prefer'] = 'resolution=merge-duplicates,return=minimal'
        response = requests.post(URL + '/rest/v1/offset_profiles?on_conflict=user_id', headers=headers,
                                 json={'user_id': current['user_id'], 'nickname': name}, timeout=10)
        if response.status_code == 409:
            return False
        response.raise_for_status()
        current['nickname'] = name
        current['nickname_registered'] = True
        if change:
            current['nickname_tickets'] = int(current['nickname_tickets']) - 1
        save_profile(current)
        return True


def upload_score(chart: Path, score: int, accuracy: float, combo: int, modes: str = ""):
    if not is_release():
        return
    def worker():
        with _lock:
            try:
                profile = load_profile()
                nickname = profile.get('nickname')
                if not nickname:
                    return
                headers = _authenticate(profile)
                headers['Prefer'] = 'resolution=merge-duplicates,return=minimal'
                response = requests.post(URL + '/rest/v1/offset_profiles?on_conflict=user_id', headers=headers,
                                         json={'user_id': profile['user_id'], 'nickname': nickname}, timeout=10)
                response.raise_for_status()
                params = {'user_id': 'eq.' + profile['user_id'], 'song_id': 'eq.' + chart.parent.name,
                          'chart_id': 'eq.' + chart.name, 'select': 'score,accuracy'}
                old = requests.get(URL + '/rest/v1/offset_scores', headers=headers, params=params, timeout=10)
                old.raise_for_status()
                rows = old.json()
                if rows and (rows[0]['score'], float(rows[0]['accuracy'])) >= (score, accuracy):
                    return
                payload = {'user_id': profile['user_id'], 'song_id': chart.parent.name, 'chart_id': chart.name,
                           'score': score, 'accuracy': round(accuracy, 3), 'max_combo': combo, 'modes': modes}
                response = requests.post(URL + '/rest/v1/offset_scores?on_conflict=user_id,song_id,chart_id',
                                         headers=headers, json=payload, timeout=10)
                response.raise_for_status()
            except (requests.RequestException, ValueError, KeyError, OSError):
                return
    threading.Thread(target=worker, daemon=True).start()


def fetch_ranking(chart: Path):
    """Return the top scores for the selected original chart."""
    headers = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY}
    params = {'song_id': 'eq.' + chart.parent.name, 'chart_id': 'eq.' + chart.name,
              'select': 'score,accuracy,max_combo,modes,offset_profiles(nickname)',
              'order': 'score.desc,accuracy.desc,played_at.asc', 'limit': 100}
    response = requests.get(URL + '/rest/v1/offset_scores', headers=headers, params=params, timeout=8)
    response.raise_for_status()
    return response.json()

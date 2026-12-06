"""Upload eligible best scores without blocking gameplay."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import requests
from .user_data import user_file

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


def register_nickname(name, profile):
    headers = _authenticate(profile)
    headers['Prefer'] = 'resolution=merge-duplicates,return=minimal'
    response = requests.post(URL + '/rest/v1/offset_profiles?on_conflict=user_id', headers=headers,
                             json={'user_id': profile['user_id'], 'nickname': name}, timeout=10)
    if response.status_code == 409:
        return False
    response.raise_for_status()
    profile['nickname'] = name
    profile['nickname_registered'] = True
    save_profile(profile)
    return True


def choose_nickname():
    profile = load_profile()
    if profile.get('nickname') and profile.get('nickname_registered'):
        return True
    import tkinter as tk
    from tkinter import messagebox, simpledialog
    root = tk.Tk()
    root.withdraw()
    try:
        initial = profile.get('nickname', '')
        while True:
            name = simpledialog.askstring('OFFSET 닉네임', '랭킹에 표시할 닉네임을 입력해 주세요. (1~20자)',
                                          initialvalue=initial, parent=root)
            if name is None:
                return False
            name = name.strip()
            if not 1 <= len(name) <= 20:
                messagebox.showerror('닉네임 확인', '닉네임은 1~20자로 입력해 주세요.', parent=root)
                initial = name
                continue
            try:
                if register_nickname(name, profile):
                    return True
                messagebox.showerror('닉네임 확인', '이미 사용 중인 닉네임입니다. 다른 이름을 입력해 주세요.', parent=root)
            except (requests.RequestException, ValueError, KeyError, OSError):
                messagebox.showerror('연결 오류', '닉네임을 등록하지 못했습니다. 인터넷 연결을 확인해 주세요.', parent=root)
            initial = name
    finally:
        root.destroy()


def upload_score(chart: Path, score: int, accuracy: float, combo: int):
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
                           'score': score, 'accuracy': round(accuracy, 3), 'max_combo': combo}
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
              'select': 'score,accuracy,max_combo,offset_profiles(nickname)',
              'order': 'score.desc,accuracy.desc,played_at.asc', 'limit': 100}
    response = requests.get(URL + '/rest/v1/offset_scores', headers=headers, params=params, timeout=8)
    response.raise_for_status()
    return response.json()

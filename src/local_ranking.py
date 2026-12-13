"""Local ranking and player progression."""
import json
import threading
from .user_data import user_file

PROFILE = user_file('local_profile.json')
LEGACY_PROFILE = user_file('profile.json')
LEADERBOARD = user_file('local_leaderboard.json')
_lock = threading.Lock()

def load_profile():
    try:
        if not PROFILE.exists() and LEGACY_PROFILE.exists():
            previous = json.loads(LEGACY_PROFILE.read_text(encoding='utf-8'))
            if isinstance(previous, dict):
                copied = {key: previous[key] for key in ('nickname', 'nickname_registered', 'experience', 'nickname_tickets') if key in previous}
                save_profile(copied)
        data = json.loads(PROFILE.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_profile(data):
    tmp = PROFILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(PROFILE)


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


def award_play(modes, seconds):
    """Count completed manual plays; preserve existing tickets and profile data."""
    labels, _ = mode_details(modes)
    with _lock:
        profile = load_profile()
        count = max(0, int(profile.get('completed_plays', 0))) + 1
        tickets = 1 if count % 10 == 0 else 0
        profile['completed_plays'] = count
        profile['play_seconds'] = max(0, int(profile.get('play_seconds', 0))) + max(0, int(seconds))
        profile['nickname_tickets'] = max(0, int(profile.get('nickname_tickets', 0))) + tickets
        save_profile(profile)
    return count, tickets, labels


def register_nickname(name, profile, change=False):
    with _lock:
        current = load_profile()
        if change:
            if int(current.get('nickname_tickets', 0)) < 1:
                raise ValueError('변경권이 없습니다.')
            if name.strip().casefold() == current.get('nickname', '').strip().casefold():
                raise ValueError('현재 닉네임과 같습니다.')
            current['nickname_tickets'] = int(current['nickname_tickets']) - 1
        if not change and not current.get('nickname_registered') and not current.get('initial_ticket_granted'):
            current['nickname_tickets'] = max(0, int(current.get('nickname_tickets', 0))) + 1
            current['initial_ticket_granted'] = True
        current['nickname'] = name
        current['nickname_registered'] = True
        save_profile(current)
        return True


def _read_ranking():
    try:
        data = json.loads(LEADERBOARD.read_text(encoding='utf8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_local_score(chart, score, accuracy, combo, modes=''):
    with _lock:
        data = _read_ranking()
        key = chart.parent.name + '/' + chart.name
        rows = data.get(key, [])
        rows.append({'score': score, 'accuracy': round(accuracy, 3), 'max_combo': combo,
                     'modes': modes, 'offset_profiles': {'nickname': load_profile().get('nickname') or '플레이어'}})
        rows.sort(key=lambda row: (-row['score'], -row['accuracy']))
        data[key] = rows[:100]
        pending = LEADERBOARD.with_suffix('.tmp')
        pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
        pending.replace(LEADERBOARD)


def fetch_ranking(chart):
    with _lock:
        rows = _read_ranking().get(chart.parent.name + '/' + chart.name, [])
        if rows:
            return rows
        # Show the existing personal best for players who used older versions.
        from .config import SONGS
        from .records import load_record
        for index, song in enumerate(SONGS):
            if chart in song[3]:
                difficulty = song[7][song[3].index(chart)]
                record = load_record(f'{index}:{difficulty}')
                if record.score > 0:
                    return [{'score': record.score, 'accuracy': record.accuracy,
                             'max_combo': record.best_combo, 'modes': '',
                             'offset_profiles': {'nickname': load_profile().get('nickname') or '플레이어'}}]
                break
        return []

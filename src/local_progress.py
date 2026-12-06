"""Local player experience, stored independently of online services."""
import json
import threading
from .user_data import user_file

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
        tickets = 0
        profile['experience'] = current
        save_profile(profile)
    return gained, player_level(current), tickets, labels

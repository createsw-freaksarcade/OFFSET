from __future__ import annotations

import json
import shutil
import time
from dataclasses import asdict, dataclass

from .user_data import user_file

RECORD_PATH = user_file("local_records.json")
PREVIOUS_RECORD_PATH = user_file("records.json")
if not RECORD_PATH.exists() and PREVIOUS_RECORD_PATH.exists():
    try:
        with PREVIOUS_RECORD_PATH.open("rb") as source, RECORD_PATH.open("xb") as destination:
            shutil.copyfileobj(source, destination)
    except FileExistsError:
        pass
FAVORITES_PATH = user_file("favorites.json")


@dataclass
class SongRecord:
    score: int = 0
    accuracy: float = 0.0
    best_combo: int = 0
    full_combo: bool = False
    last_played: int = 0


def _read_all() -> dict[str, dict]:
    if not RECORD_PATH.exists():
        return {}
    try:
        raw = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
        # Migrate the old one-record format without discarding a prior score.
        if "score" in raw:
            return {"이지": raw}
        return raw if isinstance(raw, dict) else {}
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return {}


def load_record(difficulty: str) -> SongRecord:
    try:
        return SongRecord(**_read_all().get(difficulty, {}))
    except TypeError:
        return SongRecord()


def load_all_records() -> dict[str, SongRecord]:
    return {difficulty: SongRecord(**data) for difficulty, data in _read_all().items() if isinstance(data, dict)}


def save_record(difficulty: str, result: SongRecord) -> SongRecord:
    all_records = _read_all()
    current = SongRecord(**all_records.get(difficulty, {}))
    best = SongRecord(
        score=max(current.score, result.score), accuracy=max(current.accuracy, result.accuracy),
        best_combo=max(current.best_combo, result.best_combo), full_combo=current.full_combo or result.full_combo,
        last_played=round(time.time()),
    )
    all_records[difficulty] = asdict(best)
    RECORD_PATH.write_text(json.dumps(all_records, ensure_ascii=False, indent=2), encoding="utf-8")
    return best


def load_favorites() -> set[str]:
    try:
        raw = json.loads(FAVORITES_PATH.read_text(encoding="utf-8")) if FAVORITES_PATH.exists() else []
        favorites = set(raw) if isinstance(raw, list) else set()
        # Artist credits are corrected as better source/cover information is
        # found.  Keep existing favorites intact when a display credit changes.
        aliases = {
            "teto the 31st (ft kasane teto)\u241fkasane teto": "teto the 31st (ft kasane teto)\u241fhallo cel feat. kasane teto & ui",
            "jojo openings ! [4k pack]\u241fcoda": "jojo openings ! [4k pack]\u241fvarious artists",
            "dkbk feat. tenko shibuki\u241ftak": "dkbk feat. tenko shibuki\u241ftak feat. tenko shibuki",
            "cherry pop feat. hatsune miku\u241fdeco*27": "cherry pop feat. hatsune miku\u241fdeco*27 feat. hatsune miku",
            "heart score\u241fstellive universe": "heart score\u241fstellive",
            "duvet\u241fboa": "duvet\u241fbôa",
            "the vampire feat. hatsune miku\u241fdeco*27": "the vampire feat. hatsune miku\u241fdeco*27 feat. hatsune miku",
            "rabbit hole feat. hatsune miku\u241fdeco*27": "rabbit hole feat. hatsune miku\u241fdeco*27 feat. hatsune miku",
            "cat loving (kageminori bootleg)\u241fkashii moimi feat. kafu": "cat loving (kageminori bootleg)\u241fkageminori (kashii moimi feat. kafu)",
            "m@gical*cure! love <3 shot!\u241fsawtowne": "m@gical*cure! love <3 shot!\u241fsawtowne feat. hatsune miku",
            "monitoring feat. hatsune miku\u241fdeco*27": "monitoring feat. hatsune miku\u241fdeco*27 feat. hatsune miku",
            "ao to natsu (katagiri bootleg) (sped up & cut ver.)\u241fmrs. green apple": "ao to natsu (katagiri bootleg) (sped up & cut ver.)\u241fkatagiri (mrs. green apple bootleg)",
            "nyan cat\u241fnyan cat": "nyan cat\u241fdaniwellp feat. momone momo",
            "cat spinning\u241fmaxwell the cat": "cat spinning\u241fweebl",
            "maxwell the cat\u241fmaxwell the cat": "maxwell the cat\u241fweebl",
            "pppp feat. hatsune miku, kasane teto\u241ftak": "pppp feat. hatsune miku, kasane teto\u241ftak feat. hatsune miku & kasane teto",
            "kaiser (reloaded) - feat. kasane teto\u241fshiki": "kaiser (reloaded) - feat. kasane teto\u241fshiki. feat. kasane teto",
        }
        for old, new in aliases.items():
            if old in favorites:
                favorites.remove(old)
                favorites.add(new)
        return favorites
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return set()


def toggle_favorite(song_key: str) -> set[str]:
    favorites = load_favorites()
    if song_key in favorites:
        favorites.remove(song_key)
    else:
        favorites.add(song_key)
    FAVORITES_PATH.write_text(json.dumps(sorted(favorites), ensure_ascii=False, indent=2), encoding="utf-8")
    return favorites

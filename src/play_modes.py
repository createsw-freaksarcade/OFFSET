"""Play modifiers and hold-safe four-lane randomization."""
from dataclasses import dataclass, replace
import random


@dataclass
class PlayModes:
    auto: bool = False
    perfect_only: bool = False
    no_miss: bool = False
    pixel: bool = False
    judgment: str = "NORMAL"
    arrangement: str = "NORMAL"


def arrange_chart(notes, mode, rng=None):
    if mode == "NORMAL":
        return list(notes)
    rng = rng or random
    permutation = list(range(4))
    rng.shuffle(permutation)
    if mode == "RANDOM":
        return [replace(note, lane=permutation[note.lane]) for note in notes]
    result = []
    active = {}  # original lane -> (end, randomized lane)
    index = 0
    while index < len(notes):
        now = notes[index].time_ms
        active = {lane: hold for lane, hold in active.items() if hold[0] >= now}
        end = index
        while end < len(notes) and notes[end].time_ms == now:
            end += 1
        group = notes[index:end]
        used = {hold[1] for hold in active.values()}
        available = [lane for lane in range(4) if lane not in used]
        rng.shuffle(available)
        assigned = {}
        for note in group:
            if note.lane in assigned:
                lane = assigned[note.lane]
            elif note.lane in active:
                lane = active[note.lane][1]
                assigned[note.lane] = lane
            elif available:
                lane = available.pop()
                assigned[note.lane] = lane
            else:
                # Preserve existing impossible overlaps rather than dropping notes.
                lane = permutation[note.lane]
                assigned[note.lane] = lane
            result.append(replace(note, lane=lane))
            if note.end_time_ms and note.end_time_ms > now:
                active[note.lane] = (note.end_time_ms, lane)
        index = end
    return result

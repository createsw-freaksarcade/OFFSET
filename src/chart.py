from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ChartNote:
    time_ms: int
    lane: int
    is_bar: bool
    end_time_ms: int | None = None


def count_chart_features(notes: list[ChartNote]) -> tuple[int, int]:
    """Count holds; keep the second value for the existing UI interface."""
    holds = sum(1 for note in notes if note.end_time_ms is not None and note.end_time_ms > note.time_ms)
    return holds, 0


def load_osu_chart(path: Path) -> list[ChartNote]:
    """Read osu!mania four-key notes and hold end times."""
    notes: list[ChartNote] = []
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    slider_multiplier = 1.4
    timing_points: list[tuple[int, float, float]] = [(0, 500.0, 1.0)]
    section = ""
    for raw_line in lines:
        line = raw_line.strip()
        if line.startswith("["):
            section = line
            continue
        if section == "[Difficulty]" and line.startswith("SliderMultiplier:"):
            try: slider_multiplier = float(line.split(":", 1)[1])
            except ValueError: pass
        elif section == "[TimingPoints]" and line:
            fields = line.split(",")
            try:
                time, beat = int(float(fields[0])), float(fields[1])
                if beat > 0:
                    timing_points.append((time, beat, 1.0))
                else:
                    timing_points.append((time, 0.0, -100.0 / beat))
            except (ValueError, IndexError):
                pass

    def slider_duration(time_ms: int, repeats: int, length: float) -> int:
        beat_length, sv = 500.0, 1.0
        for point_time, point_beat, point_sv in timing_points:
            if point_time > time_ms:
                break
            if point_beat > 0:
                beat_length = point_beat
            sv = point_sv
        return max(120, round(length / (100 * slider_multiplier * sv) * beat_length * repeats))

    in_hit_objects = False
    for raw_line in lines:
        line = raw_line.strip()
        if line == "[HitObjects]":
            in_hit_objects = True
            continue
        if in_hit_objects and line.startswith("["):
            break
        if not in_hit_objects or not line:
            continue

        fields = line.split(",")
        if len(fields) < 5:
            continue
        try:
            x, time_ms, object_type = int(fields[0]), int(fields[2]), int(fields[3])
        except ValueError:
            continue

        if object_type & 8:
            continue
        lane = min(3, int(x / 512 * 4))
        is_slider = bool(object_type & 2)
        end_time = None
        if object_type & 128 and len(fields) > 5:
            try:
                end_time = int(fields[5].split(":", 1)[0])
            except ValueError:
                pass
        if is_slider and len(fields) > 8:
            try:
                end_time = time_ms + slider_duration(time_ms, int(fields[6]), float(fields[7]))
            except ValueError:
                end_time = time_ms + 600
        notes.append(ChartNote(time_ms, lane, is_slider, end_time))
    return sorted(notes, key=lambda note: note.time_ms)


def make_extreme_chart(notes: list[ChartNote]) -> list[ChartNote]:
    """Create a denser four-key EXTREME chart from the hardest supplied chart."""
    extreme = list(notes)
    for index, note in enumerate(notes):
        if index % 2 == 0:
            extreme.append(ChartNote(note.time_ms + 95, (note.lane + 2) % 4, not note.is_bar, None))
    return sorted(extreme, key=lambda note: note.time_ms)

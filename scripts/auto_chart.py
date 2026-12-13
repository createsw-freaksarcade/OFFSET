"""Generate playable 4-key osu!mania charts from an audio file."""
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path
import zipfile
import tempfile

import numpy as np

if __package__:
    from .rhythm_analysis import analyze
else:
    from rhythm_analysis import analyze


@dataclass(frozen=True)
class Difficulty:
    subdivision: int
    strength_quantile: float
    minimum_beats: float
    chord_quantile: float
    hold_beats: float


DIFFICULTIES = {
    "EASY": Difficulty(1, .36, .82, .98, 1.25),
    "NORMAL": Difficulty(2, .32, .46, .89, 1.0),
    "HARD": Difficulty(2, .22, .34, .78, .85),
    "EXTREME": Difficulty(4, .17, .23, .66, .70),
    "INSANE": Difficulty(4, .10, .17, .57, .60),
    "MAXIMUM": Difficulty(8, .05, .11, .49, .50),
}


def arrange(rhythm, difficulty, chords=True, trills=True):
    """Select real musical events, then voice them over four collision-free lanes."""
    settings = DIFFICULTIES[difficulty]
    times = np.array([a.time for a in rhythm.attacks])
    strength = np.array([a.strength for a in rhythm.attacks])
    beats = rhythm.beats
    indices = np.clip(np.searchsorted(beats, times, side='right') - 1, 0, len(beats)-2)
    periods = beats[indices+1] - beats[indices]
    phase = (times - beats[indices]) / periods
    parts = settings.subdivision
    grid = np.rint(phase * parts) / parts
    distance = abs(phase-grid) * periods
    if parts > 1:
        # A triplet grid is eligible only where adjacent attacks support ternary rhythm.
        ternary = max(3, parts // 2 * 3)
        trip = np.rint(phase * ternary) / ternary
        trip_error = abs(phase-trip) * periods
        evidence = (trip_error < .020) & (distance > np.minimum(.026, periods / parts * .18))
        left = np.searchsorted(times, times - periods * 1.4)
        right = np.searchsorted(times, times + periods * 1.4)
        counts = np.r_[0, np.cumsum(evidence)]
        use = (counts[right] - counts[left] >= 2) & (trip_error < distance)
        grid[use] = trip[use]
        distance[use] = trip_error[use]
    on_grid = distance <= np.minimum(.036, periods / parts * .25)
    # Tight attacks snap to the measured pulse. Swung or expressive hits keep their timing.
    snapped = np.where(distance <= np.minimum(.018, periods / parts * .16),
                       beats[indices] + grid * periods, times).clip(0, rhythm.duration)
    cutoff = np.quantile(strength, settings.strength_quantile)
    regular_floor = .72 * np.median(strength)
    priority = strength * (1 + .50 * on_grid + .25 * (np.abs(phase-np.rint(phase)) < .08))
    selected = []
    taken = []
    for i in np.argsort(-priority, kind='stable'):
        hit = rhythm.attacks[i]
        if strength[i] < cutoff and not (on_grid[i] and (strength[i] >= regular_floor or hit.release-hit.time > .28)):
            continue
        if not on_grid[i] and difficulty in ('EASY', 'NORMAL') and rhythm.confidence > .22:
            continue
        t = snapped[i]
        gap = max(.048, periods[i] * settings.minimum_beats)
        pos = bisect_left(taken, t)
        if pos and t-taken[pos-1] < gap or pos < len(taken) and taken[pos]-t < gap:
            continue
        selected.insert(pos, i)
        taken.insert(pos, t)
    if not selected:
        raise ValueError("노트를 생성하지 못했습니다.")
    registers = [hit.register for hit in rhythm.attacks if hit.register >= 0]
    boundaries = np.quantile(registers, [.25, .5, .75]) if registers else []
    chord_floor = np.quantile([hit.accent for hit in rhythm.attacks], settings.chord_quantile)
    notes = []
    free = [-1.] * 4
    previous = -1
    trill_end = 0
    trill_lanes = ()
    for k, i in enumerate(selected):
        hit, t, period = rhythm.attacks[i], taken[k], periods[i]
        choices = [lane for lane in range(4) if free[lane] <= t]
        if not choices:
            continue
        preferred = (int(np.searchsorted(boundaries, hit.register)) if hit.register >= 0
                     else (0, 2, 1, 3)[k % 4])
        def lane_cost(lane):
            return (lane == previous, abs(lane - preferred), free[lane], lane)
        choices.sort(key=lane_cost)
        if trills and difficulty != 'EASY' and k >= trill_end and k+3 < len(selected):
            gaps = np.diff(taken[k:k+4])
            if gaps.max() <= min(.26, period*.58) and gaps.max() <= gaps.min()*1.22 and len(choices) >= 2:
                trill_lanes = (choices[0], max(choices[1:], key=lambda lane: abs(lane-choices[0])))
                trill_end = k+4
        lane = choices[0]
        in_trill = k < trill_end
        if in_trill and trill_lanes[(k-trill_end) % 2] in choices:
            lane = trill_lanes[(k-trill_end) % 2]
        end = t
        if not in_trill and hit.release-hit.time >= max(.25, period * settings.hold_beats):
            end = min(rhythm.duration, hit.release)
        notes.append((t, lane, end-t))
        free[lane] = end + .030
        previous = lane
        if chords and not in_trill and hit.layers > 1 and hit.accent >= chord_floor and len(choices) >= 2:
            second = max((n for n in choices if n != lane), key=lambda n: (abs(n-lane), -free[n]))
            notes.append((t, second, 0.))
            free[second] = t + .030
    return notes


def generate(audio, title, artist, difficulty, output, chords=True, trills=True, video=None):
    audio = Path(audio)
    output = Path(output)
    video = Path(video) if video else None
    if output.resolve() == audio.resolve():
        raise ValueError("음원과 OSZ를 서로 다른 파일에 저장해 주세요.")
    if video and not video.is_file():
        raise ValueError("선택한 배경 영상을 찾을 수 없습니다.")
    rhythm = analyze(audio)
    notes = arrange(rhythm, difficulty, chords, trills)
    lines = ["osu file format v14", "", "[General]", f"AudioFilename: {audio.name}", "Mode: 3",
             "", "[Metadata]", f"Title:{title}", f"Artist:{artist}", "Creator:OFFSET Auto",
             f"Version:{difficulty}", "", "[Difficulty]", "CircleSize:4", "OverallDifficulty:8",
             "", "[TimingPoints]"]
    for (time, period), meter in zip(rhythm.timing, rhythm.meters):
        lines.append(f"{round(time*1000)},{period*1000:.6f},{meter},2,1,70,1,0")
    if video:
        lines.extend(["", "[Events]", f'Video,0,"{video.name}"'])
    lines.extend(["", "[HitObjects]"])
    for t, lane, duration in notes:
        x, start = 64 + lane * 128, round(t * 1000)
        if duration:
            lines.append(f"{x},192,{start},128,0,{round((t+duration)*1000)}:0:0:0:0:")
        else:
            lines.append(f"{x},192,{start},1,0,0:0:0:0:")
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(audio, audio.name)
            if video:
                # Video codecs are already compressed; storing avoids a long,
                # wasteful deflate pass when exporting large background clips.
                archive.write(video, video.name, compress_type=zipfile.ZIP_STORED)
            archive.writestr(f"{difficulty}.osu", "\n".join(lines) + "\n")
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    return rhythm.bpm, len(notes)


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import threading
    import time
    import pygame
    import bisect
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    from src.chart import load_osu_chart

    root = tk.Tk()
    root.title("OFFSET 자동 채보")
    root.geometry("980x690")
    frame = ttk.Frame(root, padding=24)
    frame.pack(side="left", fill="both", expand=True)
    panel = ttk.Frame(root, padding=16)
    panel.pack(side="right", fill="y")
    canvas = tk.Canvas(panel, width=320, height=540, bg="#101820", highlightthickness=0)
    canvas.pack()
    preview = {"notes": [], "times": [], "started": None, "audio": None, "paused": False, "position": 0.0}
    temp = tempfile.TemporaryDirectory(prefix="offset_preview_")
    pygame.mixer.init()
    speed = tk.DoubleVar(value=3.0)
    note_style = tk.StringVar(value="바")
    path = tk.StringVar()
    video_path = tk.StringVar()
    title = tk.StringVar()
    artist = tk.StringVar(value="Unknown")
    difficulty = tk.StringVar(value="NORMAL")
    chord_option = tk.BooleanVar(value=True)
    trill_option = tk.BooleanVar(value=True)
    status = tk.StringVar(value="음원을 선택하고 곡 정보를 입력하세요.")
    ttk.Label(frame, text="OFFSET  /  자동 채보", font=("맑은 고딕", 18, "bold")).pack(anchor="w", pady=(0, 16))
    def choose():
        selected = filedialog.askopenfilename(filetypes=[("음원", "*.wav *.ogg *.flac *.mp3")])
        if selected:
            path.set(selected)
            title.set(Path(selected).stem)
    ttk.Button(frame, text="음원 선택", command=choose).pack(anchor="w")
    ttk.Label(frame, textvariable=path, wraplength=540).pack(anchor="w")
    def choose_video():
        selected = filedialog.askopenfilename(filetypes=[
            ("배경 영상", "*.mp4 *.avi *.mkv *.webm *.mov *.wmv *.mpg *.mpeg"),
            ("모든 파일", "*.*"),
        ])
        if selected:
            video_path.set(selected)
    video_row = ttk.Frame(frame)
    video_row.pack(fill="x", pady=5)
    ttk.Button(video_row, text="배경 영상 선택 (선택 사항)", command=choose_video).pack(side="left")
    ttk.Label(video_row, textvariable=video_path, wraplength=390).pack(side="left", padx=8)
    for name, variable in (("곡 제목", title), ("아티스트", artist)):
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=5)
        ttk.Label(row, text=name, width=12).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
    row = ttk.Frame(frame)
    row.pack(fill="x", pady=5)
    ttk.Label(row, text="난이도", width=12).pack(side="left")
    ttk.Combobox(row, textvariable=difficulty, values=tuple(DIFFICULTIES), state="readonly").pack(side="left")
    ttk.Checkbutton(frame, text="동타 생성", variable=chord_option).pack(anchor="w")
    ttk.Checkbutton(frame, text="트릴 생성", variable=trill_option).pack(anchor="w")
    ttk.Label(frame, textvariable=status, wraplength=530).pack(anchor="w", pady=12)
    def run_generation(save):
        if not path.get() or not title.get().strip() or not artist.get().strip():
            messagebox.showerror("입력 확인", "음원과 제목, 아티스트를 입력하세요.")
            return
        target = (filedialog.asksaveasfilename(defaultextension=".osz", filetypes=[("osu!mania", "*.osz")])
                  if save else str(Path(temp.name) / "preview.osz"))
        if not target:
            return
        button.config(state="disabled")
        preview_button.config(state="disabled")
        status.set("음원과 박자를 분석하고 있습니다.")
        values = path.get(), title.get(), artist.get(), difficulty.get(), target, chord_option.get(), trill_option.get(), video_path.get() or None
        def worker():
            try:
                bpm, count = generate(*values)
                with zipfile.ZipFile(target) as archive:
                    data = archive.read(values[3] + ".osu")
                chart = Path(temp.name) / "preview.osu"
                chart.write_bytes(data)
                notes = load_osu_chart(chart)
                rhythm = analyze(values[0])
                tempi = [60 / p for _, p in rhythm.timing]
                label = f"BPM {bpm:.1f}" if max(tempi)-min(tempi) < 1 else f"BPM {min(tempi):.1f}~{max(tempi):.1f}"
                source = "원본 채보 타이밍" if rhythm.reference else "음원 분석"
                if not rhythm.reference and rhythm.confidence < .20:
                    source += " · 기준 박자 확인 권장"
                result = (source + " · " + label, count, notes, values[0], save)
                error = None
            except Exception as exc:
                result, error = None, str(exc)
            root.after(0, lambda: done(result, error))
        def done(result, error):
            button.config(state="normal")
            preview_button.config(state="normal")
            if error:
                status.set("생성 실패 · " + error)
                return
            summary, count, notes, audio, saved = result
            status.set(f"{summary} · 노트 {count}개" + (" · OSZ 저장 완료" if saved else " · 미리보기 재생 중"))
            preview.update(notes=notes, times=[n.time_ms for n in notes], audio=audio,
                           ends=np.maximum.accumulate([n.end_time_ms or n.time_ms for n in notes]))
            play()
        threading.Thread(target=worker, daemon=True).start()

    def play():
        if not preview["notes"]:
            return
        try:
            pygame.mixer.music.load(preview["audio"])
            pygame.mixer.music.play()
            preview.update(started=time.perf_counter(), paused=False, position=0.0)
            pause_button.config(text="일시정지")
        except pygame.error as error:
            status.set("재생 실패 · " + str(error))

    def toggle_pause():
        if preview["started"] is None:
            return
        if preview["paused"]:
            pygame.mixer.music.unpause()
            preview["started"] = time.perf_counter() - preview["position"] / 1000
            preview["paused"] = False
            pause_button.config(text="일시정지")
        else:
            preview["position"] = (time.perf_counter() - preview["started"]) * 1000
            pygame.mixer.music.pause()
            preview["paused"] = True
            pause_button.config(text="계속 재생")

    def stop():
        pygame.mixer.music.stop()
        preview.update(started=None, paused=False, position=0.0)
        pause_button.config(text="일시정지")

    def draw_preview():
        canvas.delete("all")
        canvas.create_rectangle(0,0,320,540,fill="#0b1015",outline="")
        canvas.create_line(0,485,320,485,fill="#9bbbd3",width=2)
        if preview["started"] is not None:
            now = preview["position"] if preview["paused"] else (time.perf_counter() - preview["started"])*1000
            pixels_per_ms = .25 * max(.5, speed.get()) / 3
            start = bisect.bisect_left(preview["ends"], now-35/pixels_per_ms) if preview["notes"] else 0
            end = bisect.bisect_right(preview["times"], now+500/pixels_per_ms)
            for note in preview["notes"][start:end]:
                y = 485-(note.time_ms-now)*pixels_per_ms
                if note.end_time_ms:
                    top = 485-(note.end_time_ms-now)*pixels_per_ms
                    canvas.create_rectangle(note.lane*80+8,top,note.lane*80+72,y,fill="#b0cadb",outline="")
                if -30 <= y <= 520:
                    if note_style.get() == "서클":
                        canvas.create_oval(note.lane*80+8,y-32,note.lane*80+72,y+32,fill="white",outline="")
                    else:
                        canvas.create_rectangle(note.lane*80+8,y-7,note.lane*80+72,y+7,fill="white",outline="")
        for lane in range(4):
            if note_style.get() == "서클":
                canvas.create_oval(lane*80+8,453,lane*80+72,517,outline="#b8dae8",width=2)
            else:
                canvas.create_rectangle(lane*80+8,478,lane*80+72,492,outline="#b8dae8",width=2)
        root.after(16,draw_preview)

    preview_button = ttk.Button(frame, text="생성 후 미리보기", command=lambda: run_generation(False))
    preview_button.pack(anchor="w", pady=4)
    button = ttk.Button(frame, text="생성하고 OSZ 저장", command=lambda: run_generation(True))
    button.pack(anchor="w", pady=4)
    controls = ttk.Frame(panel)
    controls.pack(fill="x", pady=5)
    ttk.Button(controls, text="처음부터", command=play).pack(side="left")
    pause_button = ttk.Button(controls, text="일시정지", command=toggle_pause)
    pause_button.pack(side="left", padx=4)
    ttk.Button(controls, text="정지", command=stop).pack(side="left")
    options = ttk.Frame(panel)
    options.pack(fill="x")
    ttk.Label(options, text="노트 속도").pack(side="left")
    ttk.Spinbox(options, from_=.5, to=40.0, increment=.1, width=5, textvariable=speed, state="readonly", format="%.1f").pack(side="left", padx=5)
    ttk.Combobox(options, textvariable=note_style, values=("바","서클"), width=6, state="readonly").pack(side="left", padx=5)
    def close():
        pygame.mixer.music.stop()
        temp.cleanup()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    draw_preview()
    root.mainloop()


if __name__ == "__main__":
    main()

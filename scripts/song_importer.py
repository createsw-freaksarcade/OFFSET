"""Import user-selected osu!mania archives into OFFSET."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

ROOT = Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
SONGS = ROOT / "assets" / "songs"
CATALOG = SONGS / "catalog.json"
sys.path.insert(0, str(ROOT))
from scripts.import_osz_batch import background, extract_charts, field
from src.difficulty import analyse_chart, label_for_level
from scripts.bms_convert import convert_bms


def event_media(data: str, event_type: str) -> str | None:
    section = data.split("[Events]", 1)
    if len(section) < 2:
        return None
    for line in section[1].splitlines():
        parts = line.strip().split(",", 2)
        if len(parts) == 3 and parts[0].strip().casefold() == event_type.casefold():
            return parts[2].split(",", 1)[0].strip().strip('"')
    return None


def import_archive(source: Path, song_root: Path = SONGS) -> str:
    manifest = song_root / "catalog.json"
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    with zipfile.ZipFile(source) as archive:
        charts = extract_charts(archive)
        charts = [chart for chart in charts if float(field(chart[2], 'CircleSize') or 0) == 4]
        if not charts:
            return f"건너뜀 · 4키 채보 없음 · {source.name}"
        first = charts[0][2]
        title, artist = field(first, "Title"), field(first, "Artist")
        if not title or not artist:
            raise ValueError("곡 제목 또는 아티스트 정보가 없습니다")
        same = lambda value: " ".join(value.casefold().split())
        song = next((s for s in catalog if same(s['title']) == same(title) and same(s['artist']) == same(artist)), None)
        created = song is None
        archive_id = re.match(r"\d+", source.stem)
        safe_id = archive_id.group() if archive_id else hashlib.sha256(str(source).encode()).hexdigest()[:16]
        if created:
            if (song_root / safe_id).exists() or any(str(s['id']) == safe_id for s in catalog):
                safe_id = f"{safe_id}_{hashlib.sha256(str(source).encode()).hexdigest()[:8]}"
            song = {"id": safe_id, "title": title, "artist": artist, "charts": [], "audio": [], "background": None, "video": None, "chart_names": [], "labels": [], "levels": [], "difficulty_info": []}
        folder = song_root / str(song['id'])
        folder.mkdir(parents=True, exist_ok=True)
        members = {Path(name.replace('\\', '/')).name.casefold(): name for name in archive.namelist() if not name.endswith('/')}
        def resolve(name):
            return members.get(Path((name or '').replace('\\', '/')).name.casefold())
        def copy(member, prefix):
            raw = archive.read(member)
            name = f"{prefix}_{hashlib.sha256(raw).hexdigest()[:16]}{Path(member).suffix.lower()}"
            target = folder / name
            if not target.exists():
                target.write_bytes(raw)
            return name
        existing = {hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in song['charts'] if (folder / name).exists()}
        for key, fallback in (("chart_names", ""), ("labels", "HARD"), ("levels", 0), ("difficulty_info", None)):
            song.setdefault(key, [fallback] * len(song['charts']))
        old_count = len(song['charts'])
        for member, raw, data in charts:
            if same(field(data, 'Title')) != same(title) or same(field(data, 'Artist')) != same(artist):
                continue
            digest = hashlib.sha256(raw).hexdigest()
            audio = resolve(field(data, 'AudioFilename'))
            if digest in existing or not audio:
                continue
            chart_name = copy(member, "chart")
            audio_name = copy(audio, "audio")
            info = analyse_chart(folder / chart_name)
            song['charts'].append(chart_name)
            song['audio'].append(audio_name)
            song['chart_names'].append(field(data, 'Version') or '4K')
            song['labels'].append(label_for_level(info.level))
            song['levels'].append(info.level)
            song['difficulty_info'].append({"notes": info.notes, "bpm": info.bpm, "length": info.length_seconds})
            for key, default in (("audio_rates", 1.0), ("artists_by_difficulty", artist)):
                if key in song:
                    song[key].append(default)
            existing.add(digest)
        added = len(song['charts']) - old_count
        media_changed = False
        if not song.get('background'):
            image = resolve(background(first)) or next((name for name in members.values() if Path(name).suffix.casefold() in {'.jpg', '.jpeg', '.png', '.webp'}), None)
            if image:
                song['background'] = copy(image, 'background')
                media_changed = True
        if not song.get('video'):
            for _, _, chart_data in charts:
                video_reference = event_media(chart_data, '1') or event_media(chart_data, 'Video')
                video_member = resolve(video_reference)
                if video_member and Path(video_member).suffix.casefold() in {'.mp4', '.avi', '.mkv', '.webm', '.mov', '.wmv', '.mpg', '.mpeg'}:
                    song['video'] = copy(video_member, 'video')
                    media_changed = True
                    break
        if not added and not media_changed:
            return f"건너뜀 · 추가할 채보 없음 · {title}"
        if created:
            catalog.append(song)
        temp = manifest.with_suffix('.json.tmp')
        temp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(temp, manifest)
        if added:
            return f"{'추가' if created else '난이도 합침'} · {title} — {artist} · 4키 {added}개"
        return f"미디어 추가 · {title} — {artist} · 배경 영상/이미지 연결"


def import_chart(source: Path, bms_audio: Path | None = None, song_root: Path = SONGS) -> str:
    """Package a standalone chart and referenced media through the same importer."""
    if source.suffix.lower() in {'.bms', '.bme', '.bml'}:
        if bms_audio is None:
            raise ValueError('BMS에 사용할 완성 음원 파일을 선택해야 합니다')
        chart_bytes = convert_bms(source, bms_audio.name)
        audio = bms_audio
    else:
        chart_bytes = source.read_bytes()
        chart_text = chart_bytes.decode('utf-8-sig', 'replace')
        reference = field(chart_text, 'AudioFilename').replace('\\', '/')
        audio = (source.parent / reference).resolve()
        if not audio.is_relative_to(source.parent.resolve()) or not audio.is_file():
            raise ValueError('채보와 같은 폴더에서 지정된 음원 파일을 찾을 수 없습니다')
    with tempfile.TemporaryDirectory(prefix='offset_import_') as temporary:
        archive_path = Path(temporary) / (hashlib.sha256(source.read_bytes()).hexdigest()[:16] + '.osz')
        with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(source.stem + '.osu', chart_bytes)
            archive.write(audio, audio.name)
            if source.suffix.lower() == '.osu':
                chart_text = chart_bytes.decode('utf-8-sig', 'replace')
                image_name = background(chart_text)
                image = (source.parent / image_name.replace('\\', '/')).resolve() if image_name else None
                if image and image.is_relative_to(source.parent.resolve()) and image.is_file():
                    archive.write(image, image.name)
                video_name = event_media(chart_text, '1') or event_media(chart_text, 'Video')
                video = (source.parent / video_name.replace('\\', '/')).resolve() if video_name else None
                if video and video.is_relative_to(source.parent.resolve()) and video.is_file():
                    archive.write(video, video.name)
        return import_archive(archive_path, song_root)


def choose_for_game(song_root: Path) -> bool:
    """Choose charts and report each result in the native Windows dialog."""
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        paths = filedialog.askopenfilenames(parent=root, title="4키 곡 추가",
                    filetypes=[("osu!mania · BMS 채보", "*.osu *.osz *.zip *.bms *.bme *.bml")])
        if not paths:
            return False
        results = []
        for name in paths:
            path = Path(name)
            try:
                if path.suffix.lower() in {".osz", ".zip"}:
                    result = import_archive(path, song_root)
                else:
                    audio = None
                    if path.suffix.lower() in {".bms", ".bme", ".bml"}:
                        selected = filedialog.askopenfilename(parent=root,
                            title=f"{path.name} · 완성 음원 선택", initialdir=str(path.parent),
                            filetypes=[("음원", "*.mp3 *.ogg *.wav *.flac")])
                        if not selected:
                            results.append(f"건너뜀 · 음원 선택 취소 · {path.name}")
                            continue
                        audio = Path(selected)
                    result = import_chart(path, audio, song_root)
                results.append(result)
            except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as error:
                results.append(f"오류 · {path.name} · {error}")
        messagebox.showinfo("곡 추가 결과", "\n".join(results), parent=root)
        return True
    finally:
        root.destroy()


class SongImporter:
    def __init__(self, root):
        self.root = root
        root.title("OFFSET 곡 추가")
        root.geometry("820x560")
        root.configure(bg="#11151a")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background="#161b22", foreground="#e9edf2", font=("맑은 고딕", 10))
        style.configure("TFrame", background="#161b22")
        style.configure("TLabel", background="#161b22", foreground="#e9edf2")
        style.configure("TButton", padding=(15, 10), background="#a9d3ea", foreground="#101820")
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="OFFSET  /  곡 추가", font=("맑은 고딕", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="4키 .osu / .osz / .zip / .bms / .bme / .bml 채보를 추가합니다.").pack(anchor="w", pady=(8, 20))
        self.button = ttk.Button(frame, text="곡 파일 선택", command=self.choose)
        self.button.pack(anchor="w")
        self.status = ttk.Label(frame, text="여러 파일을 한 번에 선택할 수 있습니다.")
        self.status.pack(anchor="w", pady=12)
        self.log = tk.Text(frame, bg="#10151b", fg="#e9edf2", relief="flat", wrap="word", font=("맑은 고딕", 10))
        self.log.pack(fill="both", expand=True)

    def choose(self):
        paths = filedialog.askopenfilenames(filetypes=[("채보 파일", "*.osu *.osz *.zip *.bms *.bme *.bml")])
        if not paths:
            return
        audio_paths = {}
        for path in paths:
            if Path(path).suffix.lower() in {'.bms', '.bme', '.bml'}:
                audio = filedialog.askopenfilename(title=f"{Path(path).name}의 완성 음원 선택", initialdir=str(Path(path).parent), filetypes=[("음원", "*.mp3 *.ogg *.wav *.flac")])
                if audio:
                    audio_paths[path] = Path(audio)
        self.button.configure(state="disabled")
        def run():
            for path in paths:
                try:
                    source = Path(path)
                    if source.suffix.lower() in {'.osz', '.zip'}:
                        result = import_archive(source)
                    elif source.suffix.lower() in {'.bms', '.bme', '.bml'} and path not in audio_paths:
                        result = f"건너뜀 · 음원 선택 취소 · {source.name}"
                    else:
                        result = import_chart(source, audio_paths.get(path))
                except (OSError, ValueError, zipfile.BadZipFile, KeyError) as error:
                    result = f"오류 · {Path(path).name} · {error}"
                self.root.after(0, lambda text=result: self.log.insert("end", text + "\n"))
            self.root.after(0, self.finished)
        threading.Thread(target=run, daemon=True).start()

    def finished(self):
        self.button.configure(state="normal")
        self.status.configure(text="완료. 게임이 실행 중이면 다시 시작하세요.")
        self.log.see("end")


if __name__ == "__main__":
    window = tk.Tk()
    SongImporter(window)
    window.mainloop()

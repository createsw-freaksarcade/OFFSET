"""Review song artwork manually. Run with: python scripts/artwork_picker.py"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import threading
import unicodedata
import urllib.parse
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import requests
from PIL import Image, ImageOps, ImageTk

ROOT = Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
CATALOG = ROOT / "assets" / "songs" / "catalog.json"
SONGS = CATALOG.parent


def candidate_score(song, candidate):
    def compact(value):
        return re.sub(r"[^\w가-힣]", "", unicodedata.normalize("NFKC", value).casefold())

    title = compact(song["title"])
    artist = compact(song["artist"])
    video_title = compact(candidate["title"])
    channel = compact(candidate["channel"])
    score = (80 if title and title in video_title else 0)
    score += 50 if artist and artist in video_title else 0
    score += 65 if artist and artist in channel else 0
    score += 10 if "official" in video_title or "official" in channel else 0
    for marker in ("cover", "remix", "instrumental", "inst", "live", "nightcore", "spedup", "gameplay"):
        if marker in video_title and marker not in title:
            score -= 70
    return score


class ArtworkPicker:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.songs = json.loads(CATALOG.read_text(encoding="utf-8"))
        self.results = []
        self.selected_song_id = None
        self.search_generation = 0
        self.preview_image = None
        self.song_images = []
        self.candidate_images = []
        self.search_cache = {}
        root.title("OFFSET 곡 이미지 선택")
        root.geometry("1280x760")
        root.minsize(900, 580)
        root.configure(bg="#101318")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background="#161b22", foreground="#e9edf2", font=("맑은 고딕", 10))
        style.configure("TFrame", background="#161b22")
        style.configure("TLabel", background="#161b22", foreground="#e9edf2")
        style.configure("Muted.TLabel", foreground="#a5b2bf")
        style.configure("TButton", padding=(14, 8), background="#242d38", foreground="#eef2f6", bordercolor="#515d69")
        style.map("TButton", background=[("active", "#374a5a")])
        style.configure("Accent.TButton", background="#a9d3ea", foreground="#101820")
        style.map("Accent.TButton", background=[("active", "#c6e7f7")])
        style.configure("TEntry", fieldbackground="#0f141a", foreground="#edf2f6", insertcolor="#edf2f6")
        style.configure("Artwork.Treeview", background="#161b22", fieldbackground="#161b22", foreground="#e9edf2", rowheight=58, borderwidth=0)
        style.configure("Artwork.Treeview.Heading", background="#20262e", foreground="#e9edf2", relief="flat")
        style.map("Artwork.Treeview", background=[("selected", "#304a5e")], foreground=[("selected", "#ffffff")])
        title = ttk.Frame(root, padding=(20, 15))
        title.pack(fill="x")
        ttk.Label(title, text="OFFSET  /  곡 이미지 선택", font=("맑은 고딕", 17, "bold")).pack(anchor="w")
        ttk.Label(title, text="곡과 업로더를 확인하고 원하는 이미지를 적용하세요", style="Muted.TLabel").pack(anchor="w", pady=(3, 0))
        pane = ttk.Panedwindow(root, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        left = ttk.Frame(pane, padding=12)
        right = ttk.Frame(pane, padding=12)
        pane.add(left, weight=1)
        pane.add(right, weight=3)
        ttk.Label(left, text="곡 목록", font=("맑은 고딕", 12, "bold")).pack(anchor="w", pady=(0, 8))
        self.filter = tk.StringVar()
        self.filter.trace_add("write", lambda *_: self.refresh_songs())
        ttk.Entry(left, textvariable=self.filter).pack(fill="x")
        song_panel = ttk.Frame(left)
        song_panel.pack(fill="both", expand=True, pady=6)
        self.song_list = ttk.Treeview(song_panel, columns=("artist",), show="tree headings", selectmode="browse", style="Artwork.Treeview")
        self.song_list.heading("#0", text="곡명")
        self.song_list.heading("artist", text="아티스트")
        self.song_list.column("#0", width=190, minwidth=120)
        self.song_list.column("artist", width=120, minwidth=80)
        song_scroll = ttk.Scrollbar(song_panel, orient="vertical", command=self.song_list.yview)
        self.song_list.configure(yscrollcommand=song_scroll.set)
        song_scroll.pack(side="right", fill="y")
        self.song_list.pack(side="left", fill="both", expand=True)
        self.song_list.bind("<<TreeviewSelect>>", self.song_selected)
        self.heading = ttk.Label(right, text="곡을 선택하세요", font=("맑은 고딕", 15, "bold"))
        self.heading.pack(anchor="w")
        self.applied_label = ttk.Label(right, text="", style="Muted.TLabel")
        self.applied_label.pack(anchor="w", pady=(3, 0))
        ttk.Separator(right).pack(fill="x", pady=(8, 4))
        controls = ttk.Frame(right)
        controls.pack(fill="x", pady=6)
        ttk.Button(controls, text="유튜브 후보 검색", command=self.search).pack(side="left")
        ttk.Button(controls, text="영상 열기", command=self.open_video).pack(side="left", padx=5)
        ttk.Button(controls, text="이미지 파일 선택", command=self.choose_file).pack(side="left")
        self.status = ttk.Label(right, text="제목과 업로더를 확인한 후 이미지를 적용하세요.")
        self.status.pack(anchor="w")
        candidate_panel = ttk.Frame(right)
        candidate_panel.pack(fill="x", pady=6)
        self.candidate_list = ttk.Treeview(candidate_panel, columns=("channel",), show="tree headings", height=4, selectmode="browse", style="Artwork.Treeview")
        self.candidate_list.heading("#0", text="검색 결과 · 정확도순")
        self.candidate_list.heading("channel", text="업로더")
        self.candidate_list.column("#0", width=470)
        self.candidate_list.column("channel", width=180)
        candidate_scroll = ttk.Scrollbar(candidate_panel, orient="vertical", command=self.candidate_list.yview)
        self.candidate_list.configure(yscrollcommand=candidate_scroll.set)
        candidate_scroll.pack(side="right", fill="y")
        self.candidate_list.pack(side="left", fill="x", expand=True)
        self.candidate_list.bind("<<TreeviewSelect>>", self.candidate_selected)
        ttk.Separator(right).pack(fill="x", pady=(8, 5))
        ttk.Label(right, text="선택한 이미지 미리보기", font=("맑은 고딕", 11, "bold")).pack(anchor="w")
        self.preview = ttk.Label(right, anchor="center", text="이미지 미리보기")
        self.preview.pack(fill="both", expand=True, pady=8)
        ttk.Button(right, text="✓  선택한 이미지 적용", style="Accent.TButton", command=self.apply_candidate).pack(pady=6, anchor="e")
        self.refresh_songs()

    def refresh_songs(self):
        query = self.filter.get().casefold()
        self.visible = [song for song in self.songs if query in f"{song['title']} {song['artist']}".casefold()]
        self.song_list.delete(*self.song_list.get_children())
        self.song_images = []
        for index, song in enumerate(self.visible):
            applied = song.get("official_art", {}).get("source", "").startswith("사용자가 선택한")
            try:
                with Image.open(SONGS / str(song["id"]) / song["background"]) as image:
                    thumb = ImageOps.fit(image.convert("RGB"), (48, 48), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(thumb)
                self.song_images.append(photo)
            except (OSError, ValueError):
                photo = ""
            self.song_list.insert("", "end", iid=str(index), text=f"{'✓ ' if applied else ''}{song['title']}", values=(song['artist'],), image=photo)

    def song_selected(self, _event=None):
        selection = self.song_list.selection()
        if not selection:
            return
        self.search_generation += 1
        song = self.visible[int(selection[0])]
        self.selected_song_id = str(song["id"])
        self.heading.configure(text=f"{song['title']} — {song['artist']}")
        applied = song.get("official_art", {}).get("source", "").startswith("사용자가 선택한")
        self.applied_label.configure(text="✓ 적용했음" if applied else "아직 직접 적용하지 않음")
        self.results = []
        self.candidate_list.delete(*self.candidate_list.get_children())
        self.show_image(SONGS / self.selected_song_id / song["background"])

    def show_image(self, source):
        try:
            image = Image.open(source).convert("RGB")
            image.thumbnail((640, 340), Image.Resampling.LANCZOS)
            self.preview_image = ImageTk.PhotoImage(image)
            self.preview.configure(image=self.preview_image, text="")
        except (OSError, ValueError) as error:
            self.preview.configure(image="", text=f"이미지를 불러올 수 없습니다: {error}")

    def search(self):
        song = self.current_song()
        if song is None:
            return
        self.search_generation += 1
        generation = self.search_generation
        cache_key = (song['artist'], song['title'])
        if cache_key in self.search_cache:
            self.set_results(generation, self.search_cache[cache_key], None)
            return
        self.status.configure(text="유튜브에서 후보를 검색하고 있습니다…")
        def worker():
            query = f"{song['artist']} {song['title']} official"
            try:
                import yt_dlp
                with yt_dlp.YoutubeDL({"extract_flat": True, "quiet": True, "no_warnings": True, "socket_timeout": 15}) as downloader:
                    entries = downloader.extract_info(f"ytsearch12:{query}", download=False).get("entries", [])
                rows = [{"title": e.get("title") or "제목 없음", "channel": e.get("channel") or e.get("uploader") or "알 수 없음", "url": f"https://www.youtube.com/watch?v={e['id']}", "thumbnail": f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg"} for e in entries if e and e.get("id")]
                rows.sort(key=lambda row: candidate_score(song, row), reverse=True)
                self.search_cache[cache_key] = rows
                self.root.after(0, lambda: self.set_results(generation, rows, None))
            except Exception as error:
                message = str(error)
                self.root.after(0, lambda: self.set_results(generation, [], message))
        threading.Thread(target=worker, daemon=True).start()

    def set_results(self, generation, rows, error):
        if generation != self.search_generation:
            return
        self.results = rows
        self.candidate_list.delete(*self.candidate_list.get_children())
        self.candidate_images = [None] * len(rows)
        for index, row in enumerate(rows):
            self.candidate_list.insert("", "end", iid=str(index), text=row['title'], values=(row['channel'],))
        def load_thumbnail(index, row):
            try:
                response = requests.get(row['thumbnail'], timeout=8)
                response.raise_for_status()
                with Image.open(io.BytesIO(response.content)) as image:
                    thumb = ImageOps.fit(image.convert("RGB"), (80, 45), Image.Resampling.LANCZOS)
                self.root.after(0, lambda: self.set_candidate_thumbnail(generation, index, thumb))
            except (requests.RequestException, OSError, ValueError):
                pass
        def load_thumbnails():
            with ThreadPoolExecutor(max_workers=6) as pool:
                for index, row in enumerate(rows):
                    pool.submit(load_thumbnail, index, row)
        threading.Thread(target=load_thumbnails, daemon=True).start()
        self.status.configure(text=f"검색 실패: {error}" if error else f"후보 {len(rows)}개. 제목과 업로더, 영상 내용을 확인하세요.")

    def set_candidate_thumbnail(self, generation, index, image):
        if generation != self.search_generation or not self.candidate_list.exists(str(index)):
            return
        self.candidate_images[index] = ImageTk.PhotoImage(image)
        self.candidate_list.item(str(index), image=self.candidate_images[index])

    def candidate_selected(self, _event=None):
        row = self.current_candidate()
        if not row or not row["thumbnail"]:
            return
        generation = self.search_generation
        candidate_url = row["url"]
        def worker():
            try:
                response = requests.get(row["thumbnail"], timeout=20)
                response.raise_for_status()
                data = response.content
                def show():
                    current = self.current_candidate()
                    if generation == self.search_generation and current and current["url"] == candidate_url:
                        self.show_image(io.BytesIO(data))
                self.root.after(0, show)
            except requests.RequestException:
                self.root.after(0, lambda: self.status.configure(text="미리보기를 불러오지 못했습니다. 영상 열기로 확인하세요."))
        threading.Thread(target=worker, daemon=True).start()

    def current_song(self):
        return next((song for song in self.songs if str(song["id"]) == self.selected_song_id), None)

    def current_candidate(self):
        selection = self.candidate_list.selection()
        return self.results[int(selection[0])] if selection and int(selection[0]) < len(self.results) else None

    def open_video(self):
        row = self.current_candidate()
        if row:
            webbrowser.open(row["url"])

    def choose_file(self):
        if not self.current_song():
            return
        path = filedialog.askopenfilename(filetypes=[("이미지", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if path:
            self.save_image(Path(path), {"source": "사용자가 선택한 파일", "source_title": Path(path).name})

    def apply_candidate(self):
        row = self.current_candidate()
        if not row or not row["thumbnail"] or not self.current_song():
            return
        try:
            response = requests.get(row["thumbnail"], timeout=25)
            response.raise_for_status()
            self.save_image(io.BytesIO(response.content), {"source": "사용자가 선택한 YouTube 영상", "url": row["url"], "source_title": row["title"], "source_artist": row["channel"]})
        except requests.RequestException as error:
            messagebox.showerror("다운로드 실패", str(error))

    def save_image(self, source, metadata):
        song = self.current_song()
        if song is None:
            return
        directory = SONGS / str(song["id"])
        target = directory / f"{song['id']}_selected_cover.png"
        temporary = target.with_suffix(".tmp")
        try:
            with Image.open(source) as image:
                ImageOps.exif_transpose(image).convert("RGB").save(temporary, format="PNG")
            os.replace(temporary, target)
            latest = json.loads(CATALOG.read_text(encoding="utf-8"))
            entry = next(item for item in latest if str(item["id"]) == str(song["id"]))
            entry.setdefault("map_background", entry.get("background"))
            entry["background"] = target.name
            entry["official_art"] = metadata
            catalog_tmp = CATALOG.with_suffix(".json.tmp")
            catalog_tmp.write_text(json.dumps(latest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(catalog_tmp, CATALOG)
            self.songs = latest
            self.refresh_songs()
            self.show_image(target)
            self.applied_label.configure(text="✓ 적용했음")
            self.status.configure(text="적용 완료. 게임이 실행 중이면 다시 시작하세요.")
        except (OSError, ValueError, StopIteration) as error:
            messagebox.showerror("저장 실패", str(error))


if __name__ == "__main__":
    app = tk.Tk()
    ArtworkPicker(app)
    app.mainloop()

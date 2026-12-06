"""Interactive music-aware chart creator displayed inside STEL NOTE."""
from bisect import bisect_left, bisect_right
from itertools import accumulate
from pathlib import Path
import tempfile
import time
import zipfile

from .rendering import pygame
from . import gallery
from .audio_info import audio_duration, format_duration
from .chart import load_osu_chart
from .config import SONG_ROOT

R = pygame.Rect
AUDIO = R(335, 138, 345, 41)
TITLE = R(335, 208, 345, 41)
ARTIST = R(335, 278, 345, 41)
COVER = R(37, 319, 180, 42)
DIFFICULTIES = ('EASY', 'NORMAL', 'HARD', 'EXTREME', 'INSANE', 'MAXIMUM')
DIFFS = [R(145+i*87, 408, 82, 39) for i in range(6)]
CHORD = R(152, 502, 130, 40)
TRILL = R(304, 502, 130, 40)
PLAY = R(1065, 215, 65, 48)
STOP = R(1137, 215, 65, 48)
SEEK = R(1017, 180, 210, 24)
SPEED_MINUS = R(1020, 326, 44, 42)
SPEED_PLUS = R(1178, 326, 44, 42)
BAR = R(1020, 430, 98, 42)
CIRCLE = R(1124, 430, 98, 42)
BACK = R(25, 648, 180, 52)
PREVIEW = R(770, 648, 228, 52)
ADD = R(1010, 648, 240, 52)


def choose_file(image=False):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    try:
        filters = [('이미지', '*.png *.jpg *.jpeg *.webp *.bmp')] if image else [('음원', '*.mp3 *.ogg *.wav *.flac')]
        return filedialog.askopenfilename(parent=root, title='사진 선택' if image else '음원 선택', filetypes=filters)
    finally:
        root.destroy()


class ChartCreator:
    def __init__(self, game):
        self.game = game
        self.audio = None
        self.cover = None
        self.title = ''
        self.artist = ''
        self.focus = None
        self.composition = ''
        self.difficulty = 1
        self.chords = True
        self.trills = True
        self.speed = max(.5, game.settings.note_speed)
        self.style = 'circle' if game.settings.tap_note_style == 'circle' else 'bar'
        self.temp = tempfile.TemporaryDirectory(prefix='stel_chart_')
        self.future = None
        self.future_kind = ''
        self.message = '음원과 곡 정보를 입력해 주세요.'
        self.notes = []
        self.times = []
        self.ends = []
        self.start_time = None
        self.position = 0.0
        self.paused = False
        self.preview_audio = None
        self.finished = False
        self.button_rects = [AUDIO, TITLE, ARTIST, COVER, CHORD, TRILL, PLAY, STOP, SEEK,
                             SPEED_MINUS, SPEED_PLUS, BAR, CIRCLE, BACK, PREVIEW, ADD, *DIFFS]

    def close(self):
        if self.future:
            self.message = '작업이 끝날 때까지 기다려 주세요.'
            return
        self.game.music.stop()
        self.game.music.unload()
        pygame.key.stop_text_input()
        self.temp.cleanup()
        self.game.mode = 'songs'
        self.game.preview_started = -1

    def start(self, save):
        if self.future:
            return
        if not self.audio or not self.title.strip() or not self.artist.strip():
            self.message = '음원, 곡 제목, 아티스트를 모두 입력해 주세요.'
            return
        from scripts.auto_chart import generate
        name = Path(self.temp.name) / f'{time.time_ns()}.osz'
        audio, title, artist = self.audio, self.title.strip(), self.artist.strip()
        difficulty, chords, trills, cover = DIFFICULTIES[self.difficulty], self.chords, self.trills, self.cover
        def work():
            bpm, count = generate(audio, title, artist, difficulty, name, chords, trills, cover)
            if save:
                from scripts.song_importer import import_archive
                result = import_archive(name, SONG_ROOT, difficulty_label=difficulty)
                return bpm, count, result
            with zipfile.ZipFile(name) as archive:
                data = archive.read(difficulty + '.osu')
            chart = Path(self.temp.name) / 'preview.osu'
            chart.write_bytes(data)
            return bpm, count, load_osu_chart(chart), audio
        self.game.music.stop()
        self.start_time = None
        self.position = 0
        self.future_kind = 'add' if save else 'preview'
        self.future = self.game.ranking_pool.submit(work)
        self.message = '음원과 박자를 분석하고 있습니다...'

    def update(self):
        if not self.future or not self.future.done():
            return
        try:
            result = self.future.result()
            self.future = None
            if self.future_kind == 'add':
                self.message = result[2]
                self.finished = not self.message.startswith('건너뜀')
                return
            bpm, count, self.notes, self.preview_audio = result
            self.times = [n.time_ms for n in self.notes]
            self.ends = list(accumulate((n.end_time_ms or n.time_ms for n in self.notes), max))
            self.message = f'BPM {bpm:.1f}  ·  노트 {count:,}개'
            self.play(0)
        except Exception as error:
            self.future = None
            self.message = '작업 실패: ' + str(error)

    def play(self, seconds=None):
        if not self.preview_audio:
            return
        if seconds is None and self.paused:
            self.game.music.unpause()
            self.start_time = time.perf_counter() - self.position
            self.paused = False
            return
        seconds = max(0.0, seconds or 0.0)
        self.game.music.load(str(self.preview_audio))
        self.game.music.set_volume(self.game.settings.preview_volume / 100)
        self.game.music.play(start=seconds)
        self.position = seconds
        self.start_time = time.perf_counter() - seconds
        self.paused = False

    def toggle_play(self):
        if self.start_time is None:
            self.play(0)
        elif self.paused:
            self.play()
        else:
            self.position = max(0, time.perf_counter() - self.start_time)
            self.game.music.pause()
            self.paused = True

    def stop(self):
        self.game.music.stop()
        self.start_time = None
        self.position = 0
        self.paused = False

    def event(self, event):
        if event.type == pygame.TEXTEDITING and self.focus:
            self.composition = event.text
        elif event.type == pygame.TEXTINPUT and self.focus:
            setattr(self, self.focus, (getattr(self, self.focus) + event.text.replace('\n','').replace('\r',''))[:120])
            self.composition = ''
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif self.focus and event.key == pygame.K_BACKSPACE and not self.composition:
                setattr(self, self.focus, getattr(self, self.focus)[:-1])
            elif self.focus and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and not self.composition:
                self.focus = None
                pygame.key.stop_text_input()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.game.screen_point(event.pos)
            if self.future:
                return
            if TITLE.collidepoint(point) or ARTIST.collidepoint(point):
                self.focus = 'title' if TITLE.collidepoint(point) else 'artist'
                self.composition = ''
                pygame.key.start_text_input()
                return
            self.focus = None
            self.composition = ''
            pygame.key.stop_text_input()
            if AUDIO.collidepoint(point):
                self.stop()
                name = choose_file()
                if name:
                    self.audio = Path(name)
                    if not self.title:
                        self.title = self.audio.stem[:120]
                    self.notes = []
                    self.preview_audio = None
            elif COVER.collidepoint(point):
                name = choose_file(True)
                if name:
                    self.cover = Path(name)
            elif BACK.collidepoint(point): self.close()
            elif PREVIEW.collidepoint(point): self.start(False)
            elif ADD.collidepoint(point): self.start(True)
            elif PLAY.collidepoint(point): self.toggle_play()
            elif STOP.collidepoint(point): self.stop()
            elif SEEK.collidepoint(point) and self.preview_audio:
                duration = audio_duration(self.preview_audio)
                self.play(duration * max(0, min(1, (point[0]-SEEK.x)/SEEK.w)))
            elif SPEED_MINUS.collidepoint(point): self.speed = max(.5, round(self.speed-.1, 1))
            elif SPEED_PLUS.collidepoint(point): self.speed = min(40., round(self.speed+.1, 1))
            elif BAR.collidepoint(point): self.style = 'bar'
            elif CIRCLE.collidepoint(point): self.style = 'circle'
            elif CHORD.collidepoint(point): self.chords = not self.chords
            elif TRILL.collidepoint(point): self.trills = not self.trills
            else:
                for i, rect in enumerate(DIFFS):
                    if rect.collidepoint(point): self.difficulty = i

    def draw(self, s):
        self.update()
        s.fill(gallery.BG)
        gallery.label(s, 'STEL NOTE   /   자동 채보 제작', 28, 24, 850, 27, gallery.PAPER, True)
        pygame.draw.line(s, gallery.RULE, (28, 76), (1250, 76))
        for panel in (R(18, 86, 682, 535), R(714, 86, 548, 535)):
            pygame.draw.rect(s, (15, 27, 43), panel, border_radius=5)
            pygame.draw.rect(s, gallery.RULE, panel, 1, border_radius=5)
        if self.cover:
            s.blit(gallery.jacket(self.cover, 180, 180), (37, 128))
        else:
            pygame.draw.rect(s, (35, 48, 65), (37, 128, 180, 180))
            gallery.middle(s, '사진 없음', R(37, 128, 180, 180), 18, gallery.QUIET)
        self.button(s, COVER, '사진 선택', active=bool(self.cover))
        for rect, label, value in ((AUDIO, '음원 선택', self.audio.name if self.audio else ''),
                                   (TITLE, '곡 제목', self.title), (ARTIST, '아티스트', self.artist)):
            gallery.label(s, label, 234, rect.y+9, 96, 18, gallery.PAPER, True)
            pygame.draw.rect(s, (26, 39, 56), rect, border_radius=3)
            pygame.draw.rect(s, gallery.ACCENT if self.focus == ('title' if rect == TITLE else 'artist' if rect == ARTIST else None) and self.focus else gallery.RULE, rect, 1, border_radius=3)
            shown = value + (self.composition if (rect == TITLE and self.focus == 'title') or (rect == ARTIST and self.focus == 'artist') else '')
            focused = (rect == TITLE and self.focus == 'title') or (rect == ARTIST and self.focus == 'artist')
            if focused and not self.composition and pygame.time.get_ticks() // 500 % 2 == 0:
                shown += '|'
            gallery.label(s, shown or ('파일을 선택해 주세요' if rect == AUDIO else '입력해 주세요'), rect.x+9, rect.y+11, rect.w-18, 16, gallery.PAPER if shown else gallery.QUIET)
        pygame.draw.line(s, gallery.RULE, (35, 383), (680, 383))
        gallery.label(s, '난이도', 36, 416, 100, 18, gallery.PAPER, True)
        for i, rect in enumerate(DIFFS): self.button(s, rect, DIFFICULTIES[i], i == self.difficulty, 13)
        pygame.draw.line(s, gallery.RULE, (35, 474), (680, 474))
        gallery.label(s, '노트 옵션', 36, 512, 100, 18, gallery.PAPER, True)
        self.button(s, CHORD, '동타  ON' if self.chords else '동타  OFF', self.chords, 14)
        self.button(s, TRILL, '트릴  ON' if self.trills else '트릴  OFF', self.trills, 14)
        gallery.label(s, self.message, 36, 570, 640, 14, gallery.QUIET)
        self.draw_preview(s)
        self.button(s, PLAY, 'Ⅱ' if self.start_time is not None and not self.paused else '▶', False, 20)
        self.button(s, STOP, '■', False, 18)
        length = audio_duration(self.preview_audio)
        if self.start_time is not None and not self.paused:
            self.position = min(length, max(0.0, time.perf_counter()-self.start_time)) if length else max(0.0,time.perf_counter()-self.start_time)
        gallery.label(s, f'{format_duration(self.position)} / {format_duration(length)}', 1020, 147, 205, 14, gallery.QUIET)
        pygame.draw.rect(s, gallery.RULE, (SEEK.x, SEEK.centery, SEEK.w, 3))
        if length: pygame.draw.rect(s, gallery.ACCENT, (SEEK.x, SEEK.centery, round(SEEK.w*min(1,self.position/length)), 3))
        gallery.label(s, '노트 속도', 1020, 291, 200, 17, gallery.PAPER, True)
        self.button(s, SPEED_MINUS, '-'); self.button(s, SPEED_PLUS, '+')
        gallery.middle(s, f'{self.speed:.1f}', R(1065, 326, 112, 42), 20, gallery.PAPER, True)
        gallery.label(s, '노트 모양', 1020, 396, 200, 17, gallery.PAPER, True)
        self.button(s, BAR, '바', self.style == 'bar'); self.button(s, CIRCLE, '서클', self.style == 'circle')
        self.button(s, BACK, '‹   뒤로'); self.button(s, PREVIEW, '▶   미리보기'); self.button(s, ADD, '+   곡으로 추가', True)

    @staticmethod
    def button(s, rect, value, active=False, size=16):
        pygame.draw.rect(s, (73, 110, 151) if active else (28, 41, 58), rect, border_radius=3)
        pygame.draw.rect(s, gallery.ACCENT if active else gallery.RULE, rect, 1, border_radius=3)
        gallery.middle(s, value, rect, size, gallery.PAPER, active)

    def draw_preview(self, s):
        lane = R(735, 100, 260, 481)
        pygame.draw.rect(s, (5, 9, 15), lane)
        pygame.draw.rect(s, gallery.RULE, lane, 1)
        judge = 537
        scale = .25 * self.speed / 3
        now = self.position*1000
        if self.notes and self.start_time is not None:
            first = bisect_left(self.ends, now-120/scale)
            last = bisect_right(self.times, now+500/scale)
            clip = s.get_clip(); s.set_clip(lane)
            for n in self.notes[first:last]:
                y = judge-(n.time_ms-now)*scale
                x = lane.x+n.lane*65+6
                if n.end_time_ms:
                    top = judge-(n.end_time_ms-now)*scale
                    pygame.draw.rect(s, (180, 191, 202), (x, top, 53, max(1, y-top)), border_radius=12 if self.style == 'circle' else 5)
                if -40 < y < 620:
                    if self.style == 'circle': pygame.draw.circle(s, gallery.PAPER, (x+26, round(y)), 26)
                    else: pygame.draw.rect(s, gallery.PAPER, (x, y-7, 53, 14), border_radius=5)
            s.set_clip(clip)
        for i in range(4):
            x=lane.x+i*65+6
            if self.style == 'circle': pygame.draw.circle(s, gallery.ACCENT, (x+26, judge), 26, 2)
            else: pygame.draw.rect(s, gallery.ACCENT, (x, judge-7, 53, 14), 2, border_radius=5)

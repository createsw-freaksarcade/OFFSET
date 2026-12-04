"""In-game four-key chart editor."""
from __future__ import annotations

import array
import json
import math
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from tkinter import Tk, filedialog

import pygame as native

from .audio_info import audio_duration, format_duration
from .chart import ChartNote, load_osu_chart
from .config import ROOT
from .rendering import pygame
from .ui import BLUE, LINE, MUTED, PANEL, draw_background, draw_box, editorial_font, fitted, fitted_centered, text, ui_font


def choose_file(types):
    window = Tk()
    window.withdraw()
    window.attributes('-topmost', True)
    try:
        return filedialog.askopenfilename(parent=window, filetypes=types)
    finally:
        window.destroy()


def guess_timing(path):
    """Estimate tempo and beat phase from onset strength, in a worker thread."""
    sound = native.mixer.Sound(str(path))
    raw = sound.get_raw()
    freq, fmt, channels = native.mixer.get_init()
    if fmt != -16:
        raise ValueError('16비트 오디오 출력이 필요합니다')
    samples = array.array('h')
    samples.frombytes(raw)
    block = max(1, freq // 100)
    energy = []
    stride = block * channels
    for start in range(0, len(samples) - stride, stride):
        energy.append(sum(abs(samples[i]) for i in range(start, start + stride, channels)) / block)
    onset = [0.0] + [max(0.0, energy[i] - energy[i-1]) for i in range(1, len(energy))]
    if len(onset) < 300 or max(onset, default=0) < 1:
        raise ValueError('박자를 감지할 수 없습니다')
    scores = []
    for bpm in range(60, 241):
        lag = round(6000 / bpm)
        score = sum(onset[i] * onset[i-lag] for i in range(lag, len(onset))) / max(1, len(onset)-lag)
        scores.append((score, bpm, lag))
    _, bpm, lag = max(scores)
    phase = max(range(lag), key=lambda phase: sum(onset[phase::lag]))
    return bpm, phase * 10


class ChartEditor:
    def __init__(self, game):
        self.game = game
        self.audio = None
        self.osu = None
        self.notes = []
        self.title = '새 곡'
        self.artist = 'Unknown'
        self.bpm = 120.0
        self.offset = 0
        self.snap = 4
        self.position = 0.0
        self.playing = False
        self.start_at = 0.0
        self.play_started = 0.0
        self.speed = game.settings.note_speed
        self.skin = game.settings.tap_note_style
        self.tool = 'tap'
        self.hold_start = None
        self.undo = []
        self.status = '음악 또는 4키 .osu 파일을 불러오세요.'
        self.detect_result = None
        self.detecting = False

    def open_audio(self):
        name = choose_file([('음악 파일', '*.mp3 *.ogg *.wav *.flac'), ('모든 파일', '*.*')])
        if not name:
            return
        self.stop()
        self.audio = Path(name)
        if self.title == '새 곡':
            self.title = self.audio.stem
        self.status = f'음악: {self.audio.name}'

    def open_chart(self):
        name = choose_file([('osu! 채보', '*.osu')])
        if not name:
            return
        path = Path(name)
        data = path.read_text(encoding='utf-8-sig', errors='replace')
        def field(key):
            return next((line.split(':', 1)[1].strip() for line in data.splitlines() if line.startswith(key + ':')), '')
        try:
            if field('Mode') != '3' or float(field('CircleSize')) != 4:
                self.status = '4키 osu!mania 채보만 불러올 수 있습니다.'
                return
        except ValueError:
            self.status = '채보 정보를 읽지 못했습니다.'
            return
        self.stop()
        self.osu = path
        self.title = field('Title') or path.stem
        self.artist = field('Artist') or 'Unknown'
        self.notes = load_osu_chart(path)
        self.undo.clear()
        self.position = 0
        section = data.split('[TimingPoints]', 1)
        if len(section) > 1:
            for line in section[1].splitlines():
                if line.startswith('['): break
                try:
                    columns = line.split(',')
                    beat = float(columns[1])
                    if beat > 0:
                        self.bpm = 60000 / beat
                        self.offset = round(float(columns[0]))
                        break
                except (ValueError, IndexError):
                    continue
        audio = path.parent / field('AudioFilename')
        self.audio = audio if audio.is_file() else None
        if self.audio is None:
            self.status = '음원이 없습니다. 음악 불러오기를 눌러 선택하세요.'
        else:
            self.status = f'{len(self.notes)}개 노트를 불러왔습니다. 저장은 새 채보로 생성됩니다.'

    def detect(self):
        if not self.audio or self.detecting:
            return
        self.detecting = True
        self.status = 'BPM과 첫 박자를 분석 중입니다…'
        path = self.audio
        def worker():
            try:
                self.detect_result = (path, guess_timing(path), None)
            except Exception as error:
                self.detect_result = (path, None, str(error))
        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        self.game.music.stop()
        self.playing = False

    def toggle_play(self):
        if self.playing:
            self.position = self.now()
            self.stop()
            return
        if not self.audio:
            self.status = '먼저 음악을 선택하세요.'
            return
        try:
            native.mixer.music.load(str(self.audio))
            native.mixer.music.set_volume(self.game.settings.music_volume / 100)
            native.mixer.music.play(start=max(0.0, self.position / 1000))
            self.start_at = self.position
            self.play_started = time.perf_counter()
            self.playing = True
        except native.error as error:
            self.status = f'음악 재생 실패: {error}'

    def now(self):
        return self.start_at + (time.perf_counter() - self.play_started) * 1000 if self.playing else self.position

    def step_ms(self):
        return 60000 / max(1, self.bpm) * 4 / self.snap

    def snap_time(self, value):
        step = self.step_ms()
        return max(0, round(self.offset + round((value-self.offset)/step)*step))

    def save(self):
        if not self.audio or not self.audio.is_file():
            self.status = '저장하려면 음악 파일을 먼저 선택하세요.'
            return
        if not self.notes:
            self.status = '노트를 하나 이상 배치하세요.'
            return
        folder_id = 'editor_' + uuid.uuid4().hex[:12]
        folder = ROOT / 'assets' / 'songs' / folder_id
        try:
            folder.mkdir(parents=True)
            audio_name = 'audio' + self.audio.suffix.lower()
            shutil.copy2(self.audio, folder / audio_name)
            lines = ['osu file format v14', '', '[General]', f'AudioFilename: {audio_name}', 'Mode: 3', '', '[Metadata]',
                     f'Title:{self.title}', f'Artist:{self.artist}', 'Creator:OFFSET', 'Version:EDIT', '', '[Difficulty]',
                     'CircleSize:4', 'OverallDifficulty:8', '', '[TimingPoints]', f'{self.offset},{60000/self.bpm:.8f},4,2,0,100,1,0', '', '[HitObjects]']
            for note in sorted(self.notes, key=lambda item: (item.time_ms, item.lane)):
                x = 64 + note.lane * 128
                if note.end_time_ms:
                    lines.append(f'{x},192,{note.time_ms},128,0,{note.end_time_ms}:0:0:0:0:')
                else:
                    lines.append(f'{x},192,{note.time_ms},1,0,0:0:0:0:')
            chart = folder / 'chart.osu'
            chart.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            from .difficulty import analyse_chart, label_for_level
            info = analyse_chart(chart)
            catalog_path = ROOT / 'assets' / 'songs' / 'catalog.json'
            catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
            catalog.append({'id': folder_id, 'title': self.title, 'artist': self.artist, 'charts': ['chart.osu'],
                            'audio': [audio_name], 'background': None, 'video': None, 'chart_names': ['EDIT'],
                            'labels': [label_for_level(info.level)], 'levels': [info.level],
                            'difficulty_info': [{'notes': info.notes, 'bpm': info.bpm, 'length': info.length_seconds}]})
            temp = catalog_path.with_suffix('.json.tmp')
            temp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            os.replace(temp, catalog_path)
            self.status = '새 채보로 저장했습니다. 게임을 다시 시작하면 곡 선택에 표시됩니다.'
        except (OSError, ValueError) as error:
            self.status = f'저장 실패: {error}'

    def handle(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.stop(); self.game.mode = 'title'; self.game.title_preview_started = -1
            elif event.key == pygame.K_SPACE: self.toggle_play()
            elif event.key == pygame.K_z and event.mod & pygame.KMOD_CTRL and self.undo:
                self.notes = self.undo.pop()
            elif event.key in (pygame.K_UP, pygame.K_DOWN):
                self.position = max(0, self.now() + (-1 if event.key == pygame.K_UP else 1) * self.step_ms())
                if self.playing: self.stop()
            return
        if event.type == pygame.MOUSEWHEEL:
            self.position = max(0, self.now() - event.y * self.step_ms() * 2)
            if self.playing: self.stop()
            return
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) or event.button not in (1, 3):
            return
        x, y = self.game.screen_point(event.pos)
        if event.type == pygame.MOUSEBUTTONUP:
            if self.hold_start is not None:
                lane, start = self.hold_start
                end = self.snap_time(self.now() + (y - 390) * 5)
                self.undo.append(self.notes.copy())
                self.notes.append(ChartNote(min(start, end), lane, False, max(start, end) if start != end else start + round(self.step_ms())))
                self.hold_start = None
            return
        if 310 <= x < 790 and 140 <= y <= 640:
            lane = min(3, (x-310)//120)
            when = self.snap_time(self.now() + (y-390)*5)
            if event.button == 3:
                target = min((note for note in self.notes if note.lane == lane), key=lambda note: abs(note.time_ms-when), default=None)
                if target and abs(target.time_ms-when) <= self.step_ms()/2:
                    self.undo.append(self.notes.copy()); self.notes.remove(target)
            elif self.tool == 'hold': self.hold_start = (lane, when)
            else:
                self.undo.append(self.notes.copy()); self.notes.append(ChartNote(when, lane, False))
            return
        if event.button != 1: return
        if 900 <= x < 1050 and 20 <= y < 58: self.open_audio()
        elif 1060 <= x < 1230 and 20 <= y < 58: self.open_chart()
        elif 30 <= x < 230 and 195 <= y < 230: self.detect()
        elif 30 <= x < 125 and 270 <= y < 305: self.bpm = max(40, self.bpm - 1)
        elif 130 <= x < 230 and 270 <= y < 305: self.bpm = min(300, self.bpm + 1)
        elif 30 <= x < 125 and 320 <= y < 355: self.offset -= 10
        elif 130 <= x < 230 and 320 <= y < 355: self.offset += 10
        elif 30 <= x < 230 and 375 <= y < 410: self.snap = {4:8, 8:16, 16:4}[self.snap]
        elif 830 <= x < 920 and 420 <= y < 455: self.tool = 'tap'
        elif 930 <= x < 1020 and 420 <= y < 455: self.tool = 'hold'
        elif 1040 <= x < 1230 and 420 <= y < 455: self.skin = 'bar' if self.skin == 'circle' else 'circle'
        elif 830 <= x < 1010 and 470 <= y < 505: self.speed = max(.5, round(self.speed-.1, 1))
        elif 1030 <= x < 1230 and 470 <= y < 505: self.speed = min(40, round(self.speed+.1, 1))
        elif 30 <= x < 210 and 660 <= y < 705: self.toggle_play()
        elif 1040 <= x < 1230 and 660 <= y < 705: self.save()

    def draw(self, surface):
        if self.detect_result:
            path, result, error = self.detect_result
            self.detect_result = None; self.detecting = False
            if path == self.audio:
                if error: self.status = f'자동 감지 실패: {error}'
                else:
                    self.bpm, self.offset = result
                    self.status = '추정값입니다. BPM과 첫 박자를 듣고 조정하세요.'
        now = self.now()
        duration = audio_duration(self.audio) * 1000
        if self.playing and duration and now >= duration:
            self.position = duration; self.stop(); now = duration
        draw_background(surface)
        text(surface, 'OFFSET  /  채보 에디터', ui_font(25), 30, 22)
        for rect, label in [((900,20,150,38),'음악 불러오기'),((1060,20,170,38),'.osu 불러오기')]:
            draw_box(surface, rect, PANEL, 2, LINE); fitted_centered(surface,label,ui_font(14),rect[0]+rect[2]//2,39,rect[2]-12)
        fitted(surface, self.title, editorial_font(22), 30, 90, 245)
        fitted(surface, self.artist, ui_font(14), 30, 122, 245, MUTED)
        text(surface, f'BPM  {self.bpm:.1f}', ui_font(16), 30, 160)
        for rect, label in [((30,195,200,35),'BPM / 박자 감지'),((30,270,95,35),'BPM −'),((130,270,100,35),'BPM +'),((30,320,95,35),'오프셋 −'),((130,320,100,35),'오프셋 +'),((30,375,200,35),f'박자 단위 1/{self.snap}')]:
            draw_box(surface, rect, PANEL, 2, LINE); fitted_centered(surface,label,ui_font(12),rect[0]+rect[2]//2,rect[1]+17,rect[2]-8)
        text(surface, f'첫 박자 {self.offset:+d} ms', ui_font(13), 30, 240, MUTED)
        text(surface, f'노트 {len(self.notes)}개', ui_font(14), 30, 440, MUTED)
        lane = pygame.Rect(310, 140, 480, 500)
        pygame.draw.rect(surface, (12,13,14), lane)
        old = surface.get_clip(); surface.set_clip(lane)
        step = self.step_ms()
        first = math.floor((now - 1250 - self.offset) / step)
        for i in range(first, first + int(2500/step) + 3):
            y = round(390 + (self.offset+i*step-now)/5)
            pygame.draw.line(surface, (65,69,70) if i % (self.snap//4 or 1) == 0 else (37,40,41), (310,y),(790,y),1)
        for i in range(5): pygame.draw.line(surface, LINE, (310+i*120,140),(310+i*120,640),1)
        for note in self.notes:
            y = round(390+(note.time_ms-now)/5)
            end = round(390+(note.end_time_ms-now)/5) if note.end_time_ms else y
            if end < 130 or y > 650: continue
            cx = 370 + note.lane*120
            if note.end_time_ms: pygame.draw.rect(surface,(110,130,145),(cx-22,y,44,max(1,end-y)))
            for ny in ((y,end) if note.end_time_ms else (y,)):
                if self.skin == 'circle': pygame.draw.circle(surface,(245,245,240),(cx,ny),12)
                else: pygame.draw.rect(surface,(245,245,240),(cx-42,ny-6,84,12),border_radius=6)
        pygame.draw.line(surface,BLUE,(310,390),(790,390),2)
        surface.set_clip(old)
        for i, key in enumerate(('D','F','J','K')): fitted_centered(surface,key,editorial_font(18),370+i*120,120,100)
        # Compact live gameplay preview uses the same chart and selected skin.
        pygame.draw.rect(surface,(8,9,10),(830,90,400,300))
        for note in self.notes:
            delta = note.time_ms-now
            travel = 2200*3/max(.5,self.speed)
            py = 355 - delta/travel*245
            if not 90 <= py <= 370: continue
            px = 880+note.lane*100
            if note.end_time_ms:
                tail = 355-(note.end_time_ms-now)/travel*245
                pygame.draw.rect(surface,(125,130,133),(px-16,max(90,tail),32,max(1,py-max(90,tail))))
            if self.skin == 'circle': pygame.draw.circle(surface,(245,245,240),(px,round(py)),12)
            else: pygame.draw.rect(surface,(245,245,240),(px-32,round(py)-5,64,10),border_radius=5)
        text(surface,'실시간 프리뷰',ui_font(13),830,68,MUTED)
        for rect,label,active in [((830,420,90,35),'일반',self.tool=='tap'),((930,420,90,35),'롱노트',self.tool=='hold'),((1040,420,190,35),'스킨: 원형' if self.skin=='circle' else '스킨: 바',False),((830,470,180,35),'속도 −',False),((1030,470,200,35),f'속도 +   {self.speed:.1f}',False)]:
            draw_box(surface,rect,BLUE if active else PANEL,2,LINE); fitted_centered(surface,label,ui_font(13),rect[0]+rect[2]//2,rect[1]+17,rect[2]-10,(10,15,18) if active else (240,239,233))
        fitted(surface,'클릭: 노트 · 드래그: 롱노트 · 우클릭: 삭제',ui_font(12),830,530,400,MUTED)
        fitted(surface,'휠: 이동 · Space: 재생 · Ctrl+Z: 되돌리기',ui_font(12),830,555,400,MUTED)
        fitted(surface,self.status,ui_font(12),250,675,760,MUTED)
        for rect,label in [((30,660,180,45),'일시정지' if self.playing else '▶  재생'),((1040,660,190,45),'게임에 저장')]:
            draw_box(surface,rect,BLUE,2); fitted_centered(surface,label,ui_font(15),rect[0]+rect[2]//2,682,rect[2]-10,(10,15,18))

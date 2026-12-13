from __future__ import annotations

import os
import random
import time
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

import pygame as native_pygame

from .rendering import pygame, raw, SCALE

from .chart import load_osu_chart, count_chart_features
from .audio_info import audio_duration
from .play_modes import PlayModes, arrange_chart
from .config import BLACK, DIFFICULTY_COLORS, GAME_TITLE, SONGS, EDGE, FPS, KEYS, SONG_ROOT, load_song_catalog, LANE_WIDTH, PLAYFIELD_RIGHT, PLAYFIELD_X, SCREEN_HEIGHT, SCREEN_WIDTH, WHITE
from .gpu_renderer import GPUCanvas
from .note import FallingNote, _target_sprite, draw_judgement_targets
from .records import SongRecord, load_all_records, load_favorites, load_record, save_record, toggle_favorite
from .settings import GameSettings, is_allowed_binding
from .local_ranking import save_local_score, fetch_ranking, load_profile, register_nickname, award_play
from .song_intro import INTRO_DURATION_MS, SongIntro
from .ui import SETTING_CATEGORIES, SETTING_GROUPS, SmoothFont, draw_pause, draw_play_preview, draw_records, draw_resume_countdown, draw_updates, fitted_centered, fitted, text, editorial_font, rendered_text, rank_for_accuracy
from .update_log import load_update_log
from .video_background import VideoBackground


from . import gallery
from .gallery import result as draw_result


class SafeMusic:
    """Keeps the game playable when Windows audio or an MP3 decoder fails."""
    def __init__(self, music=None): self.music = music
    def _call(self, name, *args, default=None, **kwargs):
        if self.music is None: return default
        try: return getattr(self.music, name)(*args, **kwargs)
        except pygame.error: return default
    def stop(self): return self._call("stop")
    def pause(self): return self._call("pause")
    def unpause(self): return self._call("unpause")
    def load(self, path): return self._call("load", path)
    def play(self, *args, **kwargs): return self._call("play", *args, **kwargs)
    def set_volume(self, value): return self._call("set_volume", value)
    def get_pos(self): return self._call("get_pos", default=-1)
    def get_busy(self): return bool(self._call("get_busy", default=False))


@dataclass
class ScoreState:
    score: int = 0
    earned_units: float = 0.0
    max_units: int = 1
    combo: int = 0
    best_combo: int = 0
    health: float = 75.0
    depleted: bool = False
    hit_value: int = 0
    total_value: int = 0
    judgement: str = ""
    judgement_time: int = 0
    judgement_delta: int = 0
    combo_broken: bool = False
    counts: dict[str, int] = field(default_factory=lambda: {name: 0 for name in ("X PERFECT", "+ PERFECT", "- PERFECT", "GREAT", "GOOD", "BAD", "MISS")})

    @property
    def accuracy(self) -> float:
        return 100.0 if self.total_value == 0 else self.hit_value / self.total_value * 100


class RhythmGame:
    def __init__(self) -> None:
        pygame.init()
        try:
            pygame.mixer.init()
            self.music = SafeMusic(pygame.mixer.music)
        except pygame.error:
            self.music = SafeMusic()
        self.settings = GameSettings.load()
        self.player_profile = load_profile()
        self.screen = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.gpu: GPUCanvas | None = None
        self.window = self.create_window()
        self.configure_gpu()
        self.scaled_surface: pygame.Surface | None = None
        self.scaled_target = (0, 0)
        pygame.display.set_caption(GAME_TITLE)
        self.clock = pygame.time.Clock()
        self.fonts = {name: SmoothFont(size, bold=name in {"title", "song_title", "score"}) for name, size in {"title": 38, "song_title": 31, "score": 32, "menu": 22, "judge": 25, "combo": 22, "small": 17, "tiny": 14, "nav": 18, "nav_title": 20}.items()}
        self.gallery_search = None
        self.gallery_empty = False
        self.gallery_row = 0.0
        self.gallery_scroll_time = time.perf_counter()
        self.gallery_tiles = gallery.GalleryTiles()
        self.gallery_tiles.warm(song[5] for song in SONGS)
        self.score_header_cache = None
        self.combo_outline_cache: dict[int, pygame.Surface] = {}
        self.fps_label = None
        self.fps_value = -1
        self.fps_sample_time = 0
        self.song_intro = SongIntro()
        self.intro_previous: pygame.Surface | None = None
        self.intro_start = 0
        self.intro_music_active = False
        self.countdown_fade = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.countdown_fade.fill(BLACK)
        self.difficulty_index = 0
        self.difficulty_window = 0.0
        self.difficulty_window_target = 0
        self.song_index = 0
        self.song_filter = "ALL"
        self.filter_tab_position = 0.0
        self.filter_tab_target = 0
        self.reorder_from_indices: tuple[int, ...] | None = None
        self.reorder_old_center = 0.0
        self.reorder_started = 0
        self.favorites = load_favorites()
        self.visible_song_indices = list(range(len(SONGS)))
        self.visible_song_indices = self.alphabetize(self.visible_song_indices)
        self.song_index = self.visible_song_indices[0]
        self.difficulty_index = self.default_difficulty_index()
        self.visual_song_index = 0.0
        self.visual_song_velocity = 0.0
        self.song_target_index = 0
        self.preview_started = -1
        self.preview_pause_until = 0
        self.preview_start_seconds: dict[str, float] = {}
        self.preview_audio_path = None
        # Parse once at startup so difficulty changes never block a rendered frame.
        self.chart_cache = {path: load_osu_chart(path) for song in SONGS for path in song[3] if path is not None}
        self.chart_feature_cache = {path: count_chart_features(notes) for path, notes in self.chart_cache.items()}
        self.chart = self.load_selected_chart()
        self.video = VideoBackground(self.current_song[4], self.screen.get_size(), self.current_song[5])
        self.dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        self.dim_alpha = -1
        self.record: SongRecord = load_record(f"{self.song_index}:{self.difficulty_name}")
        self.transition_frame: pygame.Surface | None = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.transition_frame.fill(BLACK)
        self.transition_started = pygame.time.get_ticks()
        self.mode = "title"
        self.profile_open = False
        self.profile_offset = 0
        self.profile_records = []
        self.nickname_open = False
        self.nickname_change = False
        self.experience_result = None
        self.nickname_text = ""
        self.nickname_composition = ""
        self.nickname_message = ""
        self.nickname_future = None
        self.nickname_profile = None
        self.ranking_open = False
        self.ranking_query = ""
        self.ranking_composition = ""
        self.ranking_search_focus = False
        self.ranking_library = SONGS
        self.ranking_profile = {}
        self.ranking_notice = ""
        self.ranking_filtered = []
        self.ranking_list_offset = 0
        self.ranking_song_index = 0
        self.ranking_chart_index = 0
        self.ranking_rows = []
        self.ranking_error = ""
        self.ranking_offset = 0
        self.ranking_future = None
        self.ranking_pool = ThreadPoolExecutor(max_workers=2)
        self.menu_origin = "title"
        self.title_selection = 0
        self.play_preview_selection = 0
        self.play_preview_page = 0
        self.binding_error = ""
        self.binding_error_until = 0
        self.play_modes = PlayModes()
        self.auto_note_index = 0
        self.title_song_index = random.randrange(len(SONGS))
        self.title_song_changed = pygame.time.get_ticks()
        self.title_preview_started = -1
        self.title_preview_pause_until = 0
        self.title_history = [self.title_song_index]
        self.title_history_index = 0
        self.title_paused = False
        self.title_seek_base = 0.0
        self.title_position = 0.0
        self.title_dragging = False
        self.nav_modes = ["songs", "settings", "updates", "help"]
        self.update_page = 0
        self.running = True
        self.notes: list[FallingNote] = []
        self.note_times: list[int] = []
        self.next_miss_index = 0
        self.active_holds: dict[int, FallingNote] = {}
        self.pressed_lanes: set[int] = set()
        self.score_state = ScoreState()
        self.song_start = 0
        # `pygame.mixer.music.get_pos()` advances in coarse decoder blocks on
        # some MP3/OGG files. Keep a high-resolution presentation clock and
        # only gently reconcile it with that reported audio position.
        self.song_clock_time = 0.0
        self.song_clock_last = time.perf_counter()
        self.countdown_start = 0
        self.countdown_title_image: pygame.Surface | None = None
        self.lead_in_start = 0
        self.chart_end = max((note.end_time_ms or note.time_ms) for note in self.chart) + 2500 if self.chart else 0
        self.setting_category = 1
        self.setting_index = 0
        self.binding_lane: int | None = None
        self.binding_error = ""
        self.binding_error_until = 0
        self.pause_frame: pygame.Surface | None = None
        self.paused_mode = "playing"
        self.pause_started = 0
        self.resume_started = 0
        self.pause_selection = 0
        self.failed = False
        self.immediate_fail_requested = False
        self.death_frame: pygame.Surface | None = None
        self.death_result: pygame.Surface | None = None
        self.death_started = 0
        self.clear_frame: pygame.Surface | None = None
        self.clear_result: pygame.Surface | None = None
        self.clear_started = 0
        self.cursor_hidden = False
        self.pending_press: pygame.event.Event | None = None
        self.press_started = 0
        self.press_rect: pygame.Rect | None = None
        self.hover_rect: pygame.Rect | None = None
        self.hover_strength = 0.0
        self.title_hovered = None

    @property
    def mode(self) -> str:
        return self._mode

    @mode.setter
    def mode(self, value: str) -> None:
        old = getattr(self, "_mode", None)
        if old is not None and old != value and value in {"title", "songs", "play_preview", "settings", "records", "updates", "help"}:
            self.transition_origin = old
            self.transition_frame = self.screen.copy()
            self.transition_started = pygame.time.get_ticks()
        self._mode = value

    def draw_menu_transition(self) -> None:
        if self.transition_frame is None:
            return
        elapsed = pygame.time.get_ticks() - self.transition_started
        if elapsed >= 380:
            self.transition_frame = None
            return
        progress = max(0.0, min(1.0, elapsed / 380))
        eased = 1 - (1 - progress) ** 3
        if self.mode == "songs" and not self.gallery_empty and getattr(self, "transition_origin", "") == "title":
            rect = next((r for pos, _, r in gallery.cells(self) if pos == self.song_target_index), None)
            if rect is None: return
            target = pygame.Rect(round(rect.x*eased), round(rect.y*eased),
                                 round(1280+(rect.w-1280)*eased), round(574+(rect.h-574)*eased))
            self.screen.blit(pygame.transform.smoothscale(self.transition_frame.subsurface((0,0,1280,574)),target.size),target)
            return
        self.transition_frame.set_alpha(round(255 * (1 - eased)))
        self.screen.blit(self.transition_frame, (0, 0))

    def title_button_rect(self, index: int) -> pygame.Rect:
        return gallery.title_rect(index)

    def button_rect(self, event: pygame.event.Event) -> pygame.Rect | None:
        if self.nickname_open:
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
                point = self.screen_point(event.pos)
                return next((rect for rect in (gallery.NICKNAME_INPUT, gallery.NICKNAME_CANCEL, gallery.NICKNAME_CONFIRM) if rect.collidepoint(point)), None)
            return None
        if self.profile_open:
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
                point = self.screen_point(event.pos)
                return next((r for r in (gallery.PROFILE_CLOSE, gallery.PROFILE_RENAME) if r.collidepoint(point)), None)
            return None
        if self.mode == "songs" and self.ranking_open:
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
                point = self.screen_point(event.pos)
                controls = [gallery.RANK_CLOSE, gallery.RANK_SEARCH, gallery.RANK_PREV, gallery.RANK_NEXT, gallery.RANK_RENAME]
                controls += [rect for _, rect in gallery.ranking_chart_controls(self)]
                controls += [pygame.Rect(38, 167+i*58, 330, 54) for i in range(min(8, len(self.ranking_filtered)-self.ranking_list_offset))]
                return next((rect for rect in controls if rect.collidepoint(point)), None)
            return None
        if self.mode == "songs" and self.gallery_search is not None:
            return None
        if self.binding_lane is not None:
            return None
        if event.type == pygame.KEYDOWN:
            if event.key != pygame.K_RETURN:
                return None
            if self.mode == "title": return self.title_button_rect(self.title_selection)
            if self.mode == "songs" and not self.gallery_empty: return gallery.R(1015, 577, 220, 65)
            if self.mode == "play_preview":
                return gallery.preview_row(self.play_preview_selection) if self.play_preview_page == 3 else gallery.PREVIEW_START
            if self.mode == "pause": return pygame.Rect(453, 290 + self.pause_selection * 76, 374, 58)
            if self.mode == "result": return pygame.Rect(503, 632, 347, 58)
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        x, y = self.screen_point(event.pos)
        if self.mode == "title":
            for index in range(4):
                rect = self.title_button_rect(index)
                if rect.collidepoint(x, y): return rect
        if self.mode == "title":
            return next((r for r in [gallery.PROFILE_BUTTON, gallery.SEEK, *gallery.TRANSPORT] if r.collidepoint(x, y)), None)
        if self.mode == "play_preview":
            controls = [gallery.preview_tab(i) for i in range(4)]
            if self.play_preview_page == 0:
                choices = gallery.preview_difficulties(self.difficulty_index, len(self.current_song[3]))
                controls.extend(rect for _, rect in choices)
                if choices and choices[0][0] > 0: controls.append(gallery.PREVIEW_DIFF_PREV)
                if choices and choices[-1][0] < len(self.current_song[3]) - 1: controls.append(gallery.PREVIEW_DIFF_NEXT)
            else:
                controls.extend(gallery.preview_row(i) for i in range(self.play_preview_row_count()))
            controls.append(gallery.PREVIEW_START)
            return next((r for r in controls if r.collidepoint(x,y)), None)
        if self.mode == "songs":
            return next((r for _, r in gallery.gallery_controls(self) if r.collidepoint(x,y)), None)
        if self.mode == "result":
            return next((r for r in (pygame.Rect(503,632,347,58), pygame.Rect(853,632,365,58)) if r.collidepoint(x,y)), None)
        if self.mode == "pause" and 453 <= x <= 827 and 290 <= y <= 500:
            index = (y - 290) // 76
            if index < 3 and y <= 290 + index * 76 + 58:
                return pygame.Rect(453, 290 + index * 76, 374, 58)
        if self.mode == "settings":
            for _, _, rect in gallery.setting_controls(self.setting_category):
                if rect.collidepoint(x,y): return rect
        if self.mode in self.nav_modes and self.mode != "songs":
            return next((r for _,_,r in gallery.nav_controls() if r.collidepoint(x,y)), None)
        return None

    def draw_button_press(self) -> None:
        if self.press_rect is None:
            return
        rect = self.press_rect.clip(pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT))
        if rect.width <= 0 or rect.height <= 0:
            return
        # Transport icons already change state. A stationary accent avoids
        # copying the jacket and displacing a rectangular patch of artwork.
        if self.mode == "title" and (rect in gallery.TRANSPORT or rect == gallery.SEEK):
            return
        if self.mode == "songs" and (rect.colliderect(gallery.GRID) or self.gallery_search is not None):
            return
        width = min(36, rect.w - 4)
        if width > 0:
            y = rect.bottom - 3
            pygame.draw.line(self.screen, gallery.ACCENT, (rect.centerx-width//2,y),
                             (rect.centerx+width//2,y),2)

    def draw_button_hover(self) -> None:
        if self.mode == "title":
            return
        if self.mode not in {"title", "songs", "play_preview", "settings", "records", "updates", "help", "pause", "result"}:
            self.hover_rect = None
            self.hover_strength = 0.0
            return
        pointer = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pygame.mouse.get_pos())
        target = self.button_rect(pointer)
        if target != self.hover_rect:
            self.hover_rect = target
            self.hover_strength = 0.0
        if target is None or target == self.press_rect:
            return
        self.hover_strength = min(1.0, self.hover_strength + max(0.04, self.clock.get_time() / 170))
        if self.mode == "title":
            return
        ease = self.hover_strength * self.hover_strength * (3 - 2 * self.hover_strength)
        rect = target.clip(pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT))
        if rect.width <= 0 or rect.height <= 0:
            return
        # A translucent fill keeps the label stationary and the hit area exact.
        fill = pygame.Surface(rect.size, pygame.SRCALPHA)
        fill.fill((176, 211, 224, round(65 * ease)))
        self.screen.blit(fill, rect.topleft)

    @property
    def difficulty_name(self) -> str:
        return self.current_song[7][self.difficulty_index]

    @property
    def current_song(self): return SONGS[self.song_index]

    @property
    def current_artist(self):
        song = self.current_song
        return song[11][self.difficulty_index] if len(song) > 11 and self.difficulty_index < len(song[11]) else song[1]

    @property
    def current_display_song(self):
        song = self.current_song
        return (song[0], self.current_artist, *song[2:])

    def song_key(self, song=None) -> str:
        title, artist = (song or self.current_song)[:2]
        return f"{title}\u241f{artist}".casefold()

    def title_order(self, index: int) -> tuple[int, str]:
        title = SONGS[index][0].strip().casefold()
        first = title[:1]
        if first.isascii() and first.isalpha():
            group = 0
        elif "가" <= first <= "힣":
            group = 1
        else:
            group = 2
        return group, title

    def alphabetize(self, indices: list[int]) -> list[int]:
        ordered: list[int] = []
        for group in range(3):
            matching = [index for index in indices if self.title_order(index)[0] == group]
            ordered.extend(sorted(matching, key=lambda index: self.title_order(index)[1]))
        return ordered

    def set_song_filter(self, name: str, jump_to_first: bool = False, animate_tabs: bool = False, tab_target: int | None = None, animate_order: bool = False) -> None:
        self.song_filter = name
        filters = ("ALL", "FAVORITE", "RECENT", "DIFFICULTY", "RANK")
        self.filter_tab_target = filters.index(name) if tab_target is None else tab_target
        if not animate_tabs:
            self.filter_tab_position = float(self.filter_tab_target)
        all_records = load_all_records()
        candidates = list(range(len(SONGS)))
        if name == "FAVORITE":
            candidates = [index for index in candidates if self.song_key(SONGS[index]) in self.favorites]
        elif name == "RECENT":
            def last_played(index):
                return max((record.last_played for name, record in all_records.items() if name.startswith(f"{index}:")), default=0)
            candidates = [index for index in candidates if last_played(index)]
            candidates.sort(key=last_played, reverse=True)
        elif name == "DIFFICULTY":
            candidates.sort(key=lambda index: (-max(SONGS[index][9], default=0), self.song_key(SONGS[index])))
        elif name == "RANK":
            def best_rank(index):
                return max((record.accuracy for key, record in all_records.items() if key.startswith(f"{index}:")), default=0.0)
            candidates.sort(key=lambda index: (-best_rank(index), self.song_key(SONGS[index])))
        if name in {"ALL", "FAVORITE"}:
            candidates = self.alphabetize(candidates)
        # Empty favorite/recent lists remain usable and avoid a dead song select.
        self.gallery_empty = not candidates
        if not candidates:
            candidates = list(range(len(SONGS)))
            candidates = self.alphabetize(candidates)
        self.visible_song_indices = candidates
        if jump_to_first:
            position = 0
            self.song_index = self.visible_song_indices[0]
            self.difficulty_index = min(self.difficulty_index, len(self.current_song[3]) - 1)
            self.select_difficulty(self.difficulty_index)
        else:
            try:
                position = self.visible_song_indices.index(self.song_index)
            except ValueError:
                position = 0
                self.song_index = self.visible_song_indices[0]
                self.difficulty_index = min(self.difficulty_index, len(self.current_song[3]) - 1)
                self.select_difficulty(self.difficulty_index)
        self.song_target_index = position
        self.gallery_row = position // gallery.COLUMNS
        self.visual_song_index = float(position)
        self.visual_song_velocity = 0.0

    def shift_song_filter(self, direction: int) -> None:
        filters = ("ALL", "FAVORITE", "RECENT", "DIFFICULTY", "RANK")
        next_index = (filters.index(self.song_filter) + direction) % len(filters)
        self.set_song_filter(filters[next_index], animate_tabs=True, tab_target=self.filter_tab_target + direction)

    @property
    def current_chart_path(self):
        return self.current_song[3][self.difficulty_index]

    @property
    def current_audio(self):
        # Audio is selected per chart: rate variants must never fall back to
        # the song's first (usually 1.00x) audio file.
        return self.current_song[6][self.difficulty_index] or self.current_song[2]

    @property
    def current_audio_rate(self) -> float:
        rates = self.current_song[10] if len(self.current_song) > 10 else ()
        return rates[self.difficulty_index] if self.difficulty_index < len(rates) else 1.0

    def default_difficulty_index(self) -> int:
        """Prefer the original 1.00x chart whenever a song includes rates."""
        rates = self.current_song[10] if len(self.current_song) > 10 else ()
        for index, rate in enumerate(rates):
            if index < len(self.current_song[3]) and self.current_song[3][index] is not None and abs(rate - 1.0) < .001:
                return index
        return next((index for index, chart in enumerate(self.current_song[3]) if chart is not None), 0)

    def load_selected_chart(self):
        path = self.current_chart_path
        if path not in self.chart_cache:
            self.chart_cache[path] = load_osu_chart(path)
            self.chart_feature_cache[path] = count_chart_features(self.chart_cache[path])
        return self.chart_cache[path]

    @property
    def judgement_y(self) -> int:
        return int(SCREEN_HEIGHT * self.settings.judgement_line / 100)

    @property
    def setting_key(self) -> str:
        category = SETTING_CATEGORIES[self.setting_category]
        return SETTING_GROUPS[category][self.setting_index]

    def display_flags(self) -> int:
        return 0

    def create_window(self) -> pygame.Surface:
        os.environ.pop("SDL_VIDEO_WINDOW_POS", None)
        os.environ["SDL_VIDEO_CENTERED"] = "1"
        size = (1920, 1080)
        try:
            return pygame.display.set_mode(size, self.display_flags() | pygame.OPENGL | pygame.DOUBLEBUF, vsync=0)
        except pygame.error:
            return pygame.display.set_mode(size, self.display_flags())

    def configure_gpu(self) -> None:
        self.gpu = None
        if self.window.get_flags() & pygame.OPENGL:
            try:
                self.gpu = GPUCanvas(round(SCREEN_WIDTH * SCALE), round(SCREEN_HEIGHT * SCALE))
            except Exception:
                self.window = pygame.display.set_mode(self.window.get_size(), self.display_flags())

    def present(self) -> None:
        width, height = self.window.get_size()
        if self.gpu is not None:
            self.gpu.present(raw(self.screen), (width, height))
            return
        scale = min(width / SCREEN_WIDTH, height / SCREEN_HEIGHT)
        target = (round(SCREEN_WIDTH * scale), round(SCREEN_HEIGHT * scale))
        offset = ((width - target[0]) // 2, (height - target[1]) // 2)
        if offset != (0, 0) or target != (width, height):
            self.window.fill(BLACK)
        pixels = raw(self.screen)
        if target == pixels.get_size():
            image = pixels
        else:
            if self.scaled_surface is None or self.scaled_target != target:
                self.scaled_surface = __import__('pygame').Surface(target).convert()
                self.scaled_target = target
            __import__('pygame').transform.smoothscale(pixels, target, self.scaled_surface)
            image = self.scaled_surface
        self.window.blit(image, offset)
        pygame.display.flip()

    def screen_point(self, position: tuple[int, int]) -> tuple[int, int]:
        width, height = self.window.get_size()
        scale = min(width / SCREEN_WIDTH, height / SCREEN_HEIGHT)
        offset_x = (width - SCREEN_WIDTH * scale) / 2
        offset_y = (height - SCREEN_HEIGHT * scale) / 2
        return round((position[0] - offset_x) / scale), round((position[1] - offset_y) / scale)

    def select_difficulty(self, index: int) -> None:
        index = max(0, min(len(self.current_song[3]) - 1, index))
        self.difficulty_index = index
        self.difficulty_window_target = max(0, min(index - 3, len(self.current_song[3]) - 4))
        self.chart = self.load_selected_chart()
        self.chart_end = max((note.end_time_ms or note.time_ms) for note in self.chart) + 2500 if self.chart else 0
        self.record = load_record(f"{self.song_index}:{self.difficulty_name}")
        # The song-select preview should audibly follow the selected chart too.
        # This is important for charts packaged with a separately sped-up audio.
        if getattr(self, "mode", "") in {"songs", "play_preview"} and self.preview_audio_path != self.current_audio:
            self.music.stop()
            self.preview_started = -1
            self.preview_pause_until = pygame.time.get_ticks() + 120

    def gallery_match(self):
        query = (self.gallery_search or "").casefold().strip()
        return next((pos for pos, idx in enumerate(self.visible_song_indices)
                     if query in " ".join(SONGS[idx][:2]).casefold()), None)

    @property
    def ranking_song(self):
        return self.ranking_library[self.ranking_song_index]

    def open_ranking(self):
        self.ranking_library = SONGS
        self.ranking_profile = load_profile()
        self.ranking_notice = ""
        self.ranking_filtered = sorted(range(len(SONGS)), key=lambda i: SONGS[i][0].casefold())
        self.ranking_song_index = self.song_index
        self.ranking_chart_index = self.difficulty_index
        self.ranking_query = ""
        self.ranking_composition = ""
        self.ranking_search_focus = False
        position = self.ranking_filtered.index(self.ranking_song_index)
        self.ranking_list_offset = max(0, min(position-3, max(0, len(self.ranking_filtered)-8)))
        self.ranking_open = True
        self.refresh_ranking()

    def filter_ranking_songs(self):
        query = self.ranking_query.strip().casefold()
        self.ranking_filtered = sorted((i for i, song in enumerate(self.ranking_library)
                                        if query in (song[0] + " " + song[1]).casefold()),
                                       key=lambda i: self.ranking_library[i][0].casefold())
        self.ranking_list_offset = 0
        if self.ranking_filtered and self.ranking_song_index not in self.ranking_filtered:
            self.choose_ranking_song(self.ranking_filtered[0])

    def choose_ranking_song(self, index):
        if index == self.ranking_song_index:
            return
        self.ranking_song_index = index
        self.ranking_chart_index = 0
        self.refresh_ranking()

    def change_ranking_chart(self, index):
        self.ranking_chart_index = max(0, min(len(self.ranking_song[3])-1, index))
        self.refresh_ranking()

    def refresh_ranking(self):
        self.ranking_rows = []
        self.ranking_error = ""
        self.ranking_offset = 0
        self.ranking_future = self.ranking_pool.submit(fetch_ranking, self.ranking_song[3][self.ranking_chart_index])

    def close_ranking(self):
        if self.ranking_search_focus:
            pygame.key.stop_text_input()
        self.ranking_search_focus = False
        self.ranking_open = False

    def activate_gallery(self, action, value):
        if action == "song":
            target = self.song_target_index
            if len(self.visible_song_indices) <= gallery.COLUMNS:
                target %= len(self.visible_song_indices)
            if target != value:
                self.select_song(value - target)
        elif action == "difficulty": self.select_difficulty(value)
        elif action == "play": self.begin_play_preview()
        elif action == "leaderboard":
            self.open_ranking()
        elif action == "filter": self.set_song_filter(value)
        elif action in ("previous", "next"):
            self.scroll_songs(1 if action == "next" else -1)
        elif action == "import":
            from scripts.song_importer import choose_for_game
            if choose_for_game(SONG_ROOT):
                refreshed = load_song_catalog()
                changed = [i for i,song in enumerate(refreshed) if i >= len(SONGS) or song != SONGS[i]]
                if changed:
                    SONGS[:] = refreshed
                    self.gallery_tiles.warm(song[5] for song in SONGS)
                    self.song_index = changed[-1]
                    self.set_song_filter("ALL")
                    self.select_song(0)
        elif action == "favorite":
            self.favorites = toggle_favorite(self.song_key())
            if self.song_filter == "FAVORITE": self.set_song_filter("FAVORITE")
        elif action in ("diff_prev", "diff_next"):
            self.select_difficulty(self.difficulty_index + (1 if action == "diff_next" else -1))
        elif action == "search":
            self.gallery_search = ""
            pygame.key.start_text_input()
        elif action in ("settings", "help", "updates"):
            self.menu_origin = "songs"
            self.mode = action

    def scroll_songs(self, rows):
        columns = gallery.COLUMNS if len(self.visible_song_indices) > gallery.COLUMNS else 1
        self.select_song(rows * columns)

    def select_song(self, direction: int) -> None:
        self.song_target_index += direction
        self.song_index = self.visible_song_indices[self.song_target_index % len(self.visible_song_indices)]
        self.difficulty_index = self.default_difficulty_index()
        self.difficulty_window = 0.0
        self.difficulty_window_target = 0
        self.select_difficulty(self.difficulty_index)
        # The default 1x chart can be beyond the first four buttons.
        self.difficulty_window = float(self.difficulty_window_target)
        self.music.stop()
        self.preview_started = -1
        self.preview_pause_until = pygame.time.get_ticks() + 250

    def update_song_preview(self) -> None:
        if self.mode not in ("songs", "play_preview") and not (self.mode == "settings" and self.menu_origin == "songs" and self.setting_category == 3):
            return
        if self.gallery_empty:
            if self.preview_started >= 0:
                self.music.stop()
                self.preview_started = -1
            return
        now = pygame.time.get_ticks()
        elapsed = now - self.preview_started if self.preview_started >= 0 else 0
        if self.preview_started >= 0 and elapsed >= 30000:
            self.music.stop()
            self.preview_started = -1
            self.preview_pause_until = now + 2000
        elif self.preview_started >= 0:
            fade = min(1.0, max(0.0, (30000 - elapsed) / 3000))
            self.music.set_volume(self.settings.preview_volume / 100 * fade)
        if self.preview_started < 0 and now >= self.preview_pause_until:
            preview_audio = self.current_audio
            self.music.load(str(preview_audio))
            self.preview_audio_path = preview_audio
            self.music.set_volume(self.settings.preview_volume / 100)
            audio_key = str(preview_audio)
            if audio_key not in self.preview_start_seconds:
                chart_end = max((note.end_time_ms or note.time_ms) for note in self.chart) if self.chart else 0
                self.preview_start_seconds[audio_key] = max(0.0, chart_end / 2000 - 15)
            try:
                self.music.play(start=self.preview_start_seconds[audio_key], fade_ms=220)
            except pygame.error:
                self.music.play()
            self.preview_started = now

    def update_title_preview(self) -> None:
        if self.title_paused:
            return
        if self.title_preview_started < 0:
            self.play_title_song(0.0)
            return
        elapsed = self.music.get_pos()
        if elapsed >= 0 and not self.title_dragging:
            self.title_position = self.title_seek_base + elapsed / 1000
        if not self.music.get_busy() and pygame.time.get_ticks() - self.title_preview_started > 500:
            self.change_title_song(1)

    def play_title_song(self, position: float = 0.0) -> None:
        duration = audio_duration(SONGS[self.title_song_index][2])
        position = max(0.0, min(position, max(0.0, duration - .05))) if duration else 0.0
        self.music.load(str(SONGS[self.title_song_index][2]))
        self.music.set_volume(self.settings.preview_volume / 100)
        self.music.play(start=position, fade_ms=100)
        self.title_seek_base = self.title_position = position
        self.title_preview_started = pygame.time.get_ticks()
        if self.title_paused:
            self.music.pause()

    def change_title_song(self, direction: int) -> None:
        if direction < 0 and self.title_history_index > 0:
            self.title_history_index -= 1
        elif direction > 0 and self.title_history_index + 1 < len(self.title_history):
            self.title_history_index += 1
        elif direction > 0:
            choices = [i for i in range(len(SONGS)) if i != self.title_song_index]
            self.title_history.append(random.choice(choices) if choices else self.title_song_index)
            self.title_history_index += 1
        self.title_song_index = self.title_history[self.title_history_index]
        self.play_title_song()

    def activate_title_selection(self) -> None:
        self.music.stop()
        self.title_preview_started = -1
        self.title_paused = False
        if self.title_selection == 0:
            self.set_song_filter("ALL")
            if self.title_song_index in self.visible_song_indices:
                self.select_song(self.visible_song_indices.index(self.title_song_index) - self.song_target_index)
            self.gallery_row = self.song_target_index // gallery.COLUMNS
            self.mode = "songs"
            self.preview_started = -1
            self.preview_pause_until = pygame.time.get_ticks() + 250
        elif self.title_selection == 1:
            self.menu_origin = "title"
            self.mode = "settings"
        elif self.title_selection == 2:
            self.menu_origin = "title"
            self.mode = "help"
        else:
            self.running = False

    def apply_display(self) -> None:
        # SDL can retain the previous exclusive-window style across set_mode calls.
        self.gpu = None
        pygame.display.quit()
        pygame.display.init()
        self.window = self.create_window()
        # Re-applying a display mode recreates the SDL window. Restore the
        # stable title so OBS Window Capture can find it after F11 too.
        pygame.display.set_caption(GAME_TITLE)
        self.configure_gpu()
        self.scaled_surface = None
        self.scaled_target = (0, 0)

    def begin_song_intro(self) -> None:
        self.intro_previous = self.screen.copy()
        self.intro_music_active = self.music.get_busy()
        self.preview_started = -1
        self.preview_pause_until = pygame.time.get_ticks() + 250
        self.intro_start = pygame.time.get_ticks()
        self.mode = "intro"

    def begin_play_preview(self) -> None:
        self.play_preview_selection = 0
        self.play_preview_page = 0
        self.mode = "play_preview"

    def adjust_play_preview(self, direction: int) -> None:
        if self.play_preview_page == 0:
            self.select_difficulty(self.difficulty_index + direction)
        elif self.play_preview_page == 1 and self.play_preview_selection == 0:
            self.settings.note_speed = max(.5, min(40., round(self.settings.note_speed + direction * .1, 1)))
        elif self.play_preview_page == 1 and self.play_preview_selection == 1:
            self.settings.tap_note_style = "bar" if self.settings.tap_note_style == "circle" else "circle"
            self.settings.preview_note = self.settings.tap_note_style
        elif self.play_preview_page == 1 and self.play_preview_selection == 2:
            styles = ("same", "circle", "bar")
            self.settings.hold_note_style = styles[(styles.index(self.settings.hold_note_style) + direction) % len(styles)]
        elif self.play_preview_page == 2 and self.play_preview_selection == 0: self.play_modes.auto = not self.play_modes.auto
        elif self.play_preview_page == 2 and self.play_preview_selection == 1: self.play_modes.perfect_only = not self.play_modes.perfect_only
        elif self.play_preview_page == 2 and self.play_preview_selection == 2: self.play_modes.no_miss = not self.play_modes.no_miss
        elif self.play_preview_page == 2 and self.play_preview_selection == 3: self.play_modes.pixel = not self.play_modes.pixel
        elif self.play_preview_page == 2 and self.play_preview_selection == 4:
            values = ("EASY", "NORMAL", "HARD")
            self.play_modes.judgment = values[(values.index(self.play_modes.judgment) + direction) % len(values)]
        elif self.play_preview_page == 2 and self.play_preview_selection == 5:
            values = ("NORMAL", "RANDOM", "MAX RANDOM")
            self.play_modes.arrangement = values[(values.index(self.play_modes.arrangement) + direction) % len(values)]
        if self.play_preview_page == 1: self.settings.save()

    def play_preview_row_count(self) -> int:
        return (1, 3, 6, 4)[self.play_preview_page]

    def set_play_preview_page(self, page: int) -> None:
        self.play_preview_page = page % 4
        self.play_preview_selection = 0

    @staticmethod
    def forbidden_binding_keys() -> set[int]:
        names = ("K_ESCAPE", "K_TAB", "K_RETURN", "K_KP_ENTER", "K_SPACE", "K_BACKSPACE", "K_DELETE", "K_LALT", "K_RALT", "K_LGUI", "K_RGUI", "K_MENU")
        return {getattr(pygame, name) for name in names if hasattr(pygame, name)}

    def assign_binding(self, key: int) -> None:
        if self.binding_lane is None:
            return
        if key in self.forbidden_binding_keys():
            self.binding_error = "ESC · Windows · Alt · Tab · Enter · Space 등은 사용할 수 없습니다"
            self.binding_error_until = pygame.time.get_ticks() + 2200
            return
        name = pygame.key.name(key)
        if name in self.settings.key_bindings and self.settings.key_bindings.index(name) != self.binding_lane:
            self.binding_error = "같은 키는 두 레인에 중복으로 지정할 수 없습니다"
            self.binding_error_until = pygame.time.get_ticks() + 2200
            return
        self.settings.key_bindings[self.binding_lane] = name
        self.binding_lane = None if self.binding_lane == 3 else self.binding_lane + 1
        self.binding_error = ""
        self.settings.save()

    def draw_song_intro(self) -> None:
        elapsed = pygame.time.get_ticks() - self.intro_start
        self.song_intro.draw(self.screen, self.current_display_song, self.difficulty_name, elapsed, self.intro_previous)
        if self.intro_music_active:
            if elapsed < 350:
                self.music.set_volume(self.settings.preview_volume / 100 * (1 - elapsed / 350))
            else:
                self.music.stop()
                self.intro_music_active = False

    def start_song(self) -> None:
        self.music.stop()
        self.video.close()
        self.video = VideoBackground(self.current_song[4], self.screen.get_size(), self.current_song[5])
        self.intro_previous = None
        chart = arrange_chart(self.chart, self.play_modes.arrangement)
        self.notes = [FallingNote(note.time_ms, note.lane, (self.settings.tap_note_style if not note.end_time_ms or self.settings.hold_note_style == "same" else self.settings.hold_note_style) == "bar", note.end_time_ms) for note in chart]
        self.auto_note_index = 0
        self.note_times = [note.time_ms for note in self.notes]
        self.next_miss_index = 0
        self.active_holds = {}
        self.pressed_lanes.clear()
        max_units = 0
        for note in self.notes:
            max_units += 1
            if note.is_long:
                max_units += 1 + (note.end_time_ms - note.time_ms - 1) // 125
        self.score_state = ScoreState(max_units=max(1, max_units))
        self.failed = False
        self.immediate_fail_requested = False
        self.countdown_title_image = self.fonts["title"].render(self.current_song[0], True, WHITE)
        self.countdown_start = pygame.time.get_ticks()
        self.mode = "countdown"

    def start_playback(self) -> None:
        self.music.load(str(self.current_audio))
        self.music.set_volume(self.settings.music_volume / 100)
        self.music.play()
        self.song_start = pygame.time.get_ticks()
        self.song_clock_time = 0.0
        self.song_clock_last = time.perf_counter()
        self.mode = "playing"

    def start_preroll(self) -> None:
        # At the first frame, a note at song time zero is exactly at the top edge.
        travel = self.approach_time() * self.judgement_y / (self.judgement_y + 60)
        self.song_start = pygame.time.get_ticks() + round(travel)
        # Preload the first frame without delaying the music or note engine.
        # Countdown and lead-in keep drawing the static background image.
        self.video.start()
        self.mode = "preroll"

    def song_time(self) -> float:
        if self.mode == "playing":
            current = time.perf_counter()
            # Motion is based on the monotonic clock, not the mixer's
            # block-by-block position reports. This eliminates note stepping.
            self.song_clock_time += (current - self.song_clock_last) * 1000.0
            self.song_clock_last = current
            audio_time = self.music.get_pos()
            if audio_time >= 0 and abs(audio_time - self.song_clock_time) > 45:
                # Preserve A/V sync without snapping the note field to an
                # irregular decoder timestamp.
                self.song_clock_time += (audio_time - self.song_clock_time) * .08
            return self.song_clock_time
        return pygame.time.get_ticks() - self.song_start

    def approach_time(self) -> float:
        return 2200 * 3.0 / self.settings.note_speed

    def draw_targets_and_keys(self, alpha: int = 255) -> None:
        draw_judgement_targets(self.screen, self.judgement_y, self.settings.tap_note_style == "bar", self.settings.circle_size / 100, self.settings.bar_thickness / 100, pressed_lanes=self.pressed_lanes)
        if alpha > 0:
            for lane, label in enumerate(self.settings.key_bindings):
                fitted_centered(self.screen, label.upper(), self.fonts["menu"], PLAYFIELD_X + lane * LANE_WIDTH + LANE_WIDTH / 2, 700, LANE_WIDTH - 10, WHITE, alpha)

    def draw_score_header(self) -> None:
        pygame.draw.rect(self.screen, (151, 172, 237), (22, 23, 3, 34))
        text(self.screen, GAME_TITLE, editorial_font(23, True), 30, 24, (239, 241, 255))
        pygame.draw.line(self.screen, (151, 172, 237), (30, 58), (89, 58), 1)
        fitted(self.screen, self.current_song[0], editorial_font(20, True), 30, 67, max(40, PLAYFIELD_X - 56), (244, 239, 227))
        active_modes = []
        if self.play_modes.auto: active_modes.append("AUTO")
        if self.play_modes.perfect_only: active_modes.append("PERFECT ONLY")
        if self.play_modes.no_miss: active_modes.append("NO MISS")
        if self.play_modes.pixel: active_modes.append("PIXEL")
        if self.play_modes.judgment != "NORMAL": active_modes.append(self.play_modes.judgment)
        if self.play_modes.arrangement != "NORMAL": active_modes.append(self.play_modes.arrangement)
        if active_modes:
            fitted(self.screen, " / ".join(active_modes), self.fonts["tiny"], 30, 100, max(40, PLAYFIELD_X - 56), (176, 211, 224))
        values = (self.score_state.score, round(self.score_state.accuracy, 1))
        if self.score_header_cache is None or self.score_header_cache[0] != values:
            score = rendered_text(f"{values[0]:07,}", editorial_font(31), WHITE)
            accuracy = rendered_text(f"{values[1]:.1f}%", editorial_font(24), WHITE)
            self.score_header_cache = (values, score, accuracy)
        _, score, accuracy = self.score_header_cache
        label_color = (222, 217, 205)
        text(self.screen, "점수", self.fonts["tiny"], SCREEN_WIDTH - 290, 28, label_color)
        self.screen.blit(score, score.get_rect(topright=(SCREEN_WIDTH - 38, 20)))
        pygame.draw.line(self.screen, (104, 109, 108), (SCREEN_WIDTH - 293, 69), (SCREEN_WIDTH - 38, 69), 1)
        text(self.screen, "정확도", self.fonts["tiny"], SCREEN_WIDTH - 290, 84, label_color)
        self.screen.blit(accuracy, accuracy.get_rect(topright=(SCREEN_WIDTH - 38, 80)))

    def draw_dimming(self) -> None:
        alpha = int(255 * (1 - self.settings.background_brightness / 100))
        if alpha != self.dim_alpha:
            self.dim.fill((0, 0, 0, alpha))
            self.dim_alpha = alpha
        self.screen.blit(self.dim, (0, 0))

    def register_judgement(self, label: str, value: int, delta_ms: int = 0) -> None:
        state = self.score_state
        state.judgement, state.judgement_time = label, pygame.time.get_ticks()
        state.judgement_delta = delta_ms
        state.counts[label] += 1
        is_perfect = label.endswith("PERFECT")
        forced_mode_fail = (self.play_modes.perfect_only and not is_perfect) or (self.play_modes.no_miss and label == "MISS")
        # A MISS must never leave a visible combo behind. In particular, hold
        # ticks must not silently recreate it on the very next frame.
        if label == "MISS" or forced_mode_fail:
            state.combo = 0
            state.combo_broken = True
        if forced_mode_fail:
            state.health = 0
            state.depleted = True
            self.immediate_fail_requested = True
            return
        # Once health reaches zero, the chart continues to its natural end.
        # Hits still receive scores and judgments, but health cannot recover.
        if not state.depleted:
            state.health = max(0.0, min(100.0, state.health + {"X PERFECT": .9, "+ PERFECT": .8, "- PERFECT": .8, "GREAT": .55, "GOOD": .3, "BAD": -4.0, "MISS": -7.0}[label]))
            if state.health <= 0:
                state.depleted = True
        state.total_value += 100
        state.hit_value += value
        state.earned_units += value / 100
        state.score = min(100_000, round(100_000 * state.earned_units / state.max_units))
        if value:
            state.combo += 1
            state.best_combo = max(state.best_combo, state.combo)
            state.combo_broken = False
        else:
            state.combo = 0
            state.combo_broken = True

    def handle_lane_press(self, lane: int) -> None:
        now = self.song_time() + self.settings.judgement_offset
        windows = self.judgment_windows()
        start = bisect_left(self.note_times, now - windows[3])
        end = bisect_right(self.note_times, now + windows[3])
        candidates = [note for note in self.notes[start:end] if not note.judged and not note.started and note.lane == lane]
        if not candidates:
            return
        note = min(candidates, key=lambda item: abs(item.time_ms - now))
        signed_delta = round(now - note.time_ms)
        delta = abs(signed_delta)
        if delta > windows[3]:
            return
        label, value = self.judgement_for_delta(signed_delta)
        self.register_judgement(label, value, signed_delta)
        if note.is_long:
            previous = self.active_holds.get(lane)
            if previous is not None and not previous.judged:
                previous.judged = True
                self.register_judgement("MISS", 0)
            note.started = True
            note.next_tick_ms = note.time_ms + 125
            while note.next_tick_ms <= now:
                note.next_tick_ms += 125
            self.active_holds[lane] = note
        else:
            note.judged = True

    def update_misses(self) -> None:
        now = self.song_time() + self.settings.judgement_offset
        while self.next_miss_index < len(self.notes) and now - self.notes[self.next_miss_index].time_ms > self.judgment_windows()[3]:
            note = self.notes[self.next_miss_index]
            self.next_miss_index += 1
            if not note.judged and not note.started:
                note.judged = True
                self.register_judgement("MISS", 0)

    def update_holds(self) -> None:
        now = self.song_time() + self.settings.judgement_offset
        for lane, note in list(self.active_holds.items()):
            if note.end_time_ms is None:
                continue
            while note.next_tick_ms is not None and note.next_tick_ms < note.end_time_ms and now >= note.next_tick_ms:
                if not self.score_state.combo_broken:
                    self.score_state.combo += 1
                    self.score_state.best_combo = max(self.score_state.best_combo, self.score_state.combo)
                self.score_state.earned_units += 1
                self.score_state.score = min(100_000, round(100_000 * self.score_state.earned_units / self.score_state.max_units))
                note.next_tick_ms += 125
            if not self.play_modes.auto and now > note.end_time_ms + self.judgment_windows()[3]:
                note.judged = True
                self.register_judgement("MISS", 0)
                del self.active_holds[lane]

    def release_lane(self, lane: int) -> None:
        note = self.active_holds.get(lane)
        if note is None:
            return
        now = self.song_time() + self.settings.judgement_offset
        delta = abs((note.end_time_ms or now) - now)
        a, b, c, d = self.judgment_windows()
        signed_delta = round(now - (note.end_time_ms or now))
        label, value = self.judgement_for_delta(signed_delta)
        if abs(signed_delta) > d:
            label, value = "MISS", 0
        note.judged = True
        self.register_judgement(label, value, signed_delta)
        del self.active_holds[lane]

    def judgment_windows(self):
        # HARD uses the compact DJMAX timing profile, with the X/± PERFECT
        # bands narrowed before the lower judgments.
        return {"EASY": (65, 115, 160, 220), "NORMAL": (45, 85, 125, 180), "HARD": (25, 52, 86, 125)}[self.play_modes.judgment]

    def judgement_for_delta(self, signed_delta: int) -> tuple[str, int]:
        perfect, great, good, _ = self.judgment_windows()
        delta = abs(signed_delta)
        x_window = {"EASY": 18, "NORMAL": 12, "HARD": 8}[self.play_modes.judgment]
        if delta <= x_window:
            return "X PERFECT", 100
        if delta <= perfect:
            return ("+ PERFECT" if signed_delta > 0 else "- PERFECT"), 100
        if delta <= great: return "GREAT", 75
        if delta <= good: return "GOOD", 50
        return "BAD", 20

    def update_auto(self):
        now = self.song_time()
        while self.auto_note_index < len(self.notes) and self.notes[self.auto_note_index].time_ms <= now:
            note = self.notes[self.auto_note_index]
            self.auto_note_index += 1
            if note.judged: continue
            self.register_judgement("X PERFECT", 100)
            if note.is_long:
                note.started = True
                note.next_tick_ms = note.time_ms + 125
                self.active_holds[note.lane] = note
            else: note.judged = True
        self.pressed_lanes = set(self.active_holds)
        self.update_holds()
        for lane, note in list(self.active_holds.items()):
            if note.end_time_ms <= now:
                note.judged = True
                self.register_judgement("X PERFECT", 100)
                del self.active_holds[lane]

    def draw_game(self) -> None:
        now = self.song_time()
        source = self.video.draw_still(None) if self.mode == "preroll" else self.video.draw(None, max(0, now))
        cached = getattr(self, '_playfield_backdrop', None)
        key = (self.video, source, self.settings.background_brightness)
        if cached is None or cached[0] != key:
            if source is not None: self.screen.blit(source, (0, 0))
            else: self.screen.fill((22, 30, 42))
            self.draw_dimming()
            pygame.draw.rect(self.screen, BLACK, (PLAYFIELD_X, 0, PLAYFIELD_RIGHT - PLAYFIELD_X, SCREEN_HEIGHT))
            pygame.draw.line(self.screen, EDGE, (PLAYFIELD_X, 0), (PLAYFIELD_X, SCREEN_HEIGHT), 2)
            pygame.draw.line(self.screen, EDGE, (PLAYFIELD_RIGHT, 0), (PLAYFIELD_RIGHT, SCREEN_HEIGHT), 2)
            self._playfield_backdrop = (key, self.screen.copy())
        else:
            self.screen.blit(cached[1], (0, 0))
        approach = self.approach_time()
        judge_y = self.judgement_y
        circle_scale, bar_scale = self.settings.circle_size / 100, self.settings.bar_thickness / 100
        first = bisect_left(self.note_times, now - self.judgment_windows()[3])
        last = bisect_right(self.note_times, now + approach + 180)
        # Every visible note shares the same cached sprite.  Looking it up once
        # avoids thousands of repeated cache-key builds in dense charts.
        circle_sprite = _target_sprite(False, circle_scale, bar_scale, True)
        bar_sprite = _target_sprite(True, circle_scale, bar_scale, True)
        for index in range(first, last):
            note = self.notes[index]
            if not note.judged:
                note.draw(self.screen, now, approach, judge_y, circle_scale, bar_scale, sprite=bar_sprite if note.is_bar else circle_sprite)
        for note in self.active_holds.values():
            if note.time_ms < now - self.judgment_windows()[3] and not note.judged:
                note.draw(self.screen, now, approach, judge_y, circle_scale, bar_scale, sprite=bar_sprite if note.is_bar else circle_sprite)
        self.draw_score_header()
        state = self.score_state
        self.draw_health_and_progress(now)
        recent_judgement = bool(state.judgement) and pygame.time.get_ticks() - state.judgement_time <= 600
        if recent_judgement:
            colors = {"X PERFECT": (82, 193, 255), "+ PERFECT": (84, 245, 139), "- PERFECT": (183, 247, 116), "GREAT": (87, 224, 165), "GOOD": (255, 215, 84), "BAD": (255, 139, 91), "MISS": (255, 100, 116)}
            judge = rendered_text(state.judgement, editorial_font(25), colors[state.judgement])
            self.screen.blit(judge, judge.get_rect(center=(SCREEN_WIDTH // 2, 335)))
            if state.judgement in {"+ PERFECT", "- PERFECT"}:
                timing = f"{'LATE' if state.judgement_delta > 0 else 'EARLY'}  {state.judgement_delta:+d} ms"
                timing_image = rendered_text(timing, editorial_font(12), (220, 216, 205))
                self.screen.blit(timing_image, timing_image.get_rect(center=(SCREEN_WIDTH // 2, 308)))
        if state.combo and (recent_judgement or self.active_holds):
            combo = self.combo_outline_cache.get(state.combo)
            if combo is None:
                label = rendered_text(str(state.combo), editorial_font(25), WHITE)
                shadow = rendered_text(str(state.combo), editorial_font(25), BLACK)
                combo = pygame.Surface((label.get_width() + 4, label.get_height() + 4), pygame.SRCALPHA)
                for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4), (2, 0), (2, 4), (0, 2), (4, 2)):
                    combo.blit(shadow, (dx, dy))
                combo.blit(label, (2, 2))
                if len(self.combo_outline_cache) > 2048:
                    for old_combo in list(self.combo_outline_cache)[:256]:
                        del self.combo_outline_cache[old_combo]
                self.combo_outline_cache[state.combo] = combo
            self.screen.blit(combo, combo.get_rect(center=(SCREEN_WIDTH // 2, 375)))
        alpha = 255 if now < 2200 else max(0, int(255 * (3000 - now) / 800))
        self.draw_targets_and_keys(alpha)
        # The playfield, judgment text and combo are all part of PIXEL mode.
        # Repaint only the score header so essential score/accuracy remains
        # readable while timing feedback becomes deliberately difficult.
        self.apply_pixel_mode()
        if self.play_modes.pixel and self.score_state.combo >= 8:
            self.draw_score_header()

    def apply_pixel_mode(self) -> None:
        """PIXEL mode progressively coarsens the complete play surface with combo."""
        if not self.play_modes.pixel or self.score_state.combo < 8:
            return
        strength = min(1.0, (self.score_state.combo - 8) / 32)
        # The source field reaches 32×18: deliberately near-unreadable at
        # full-screen scale. Nearest-neighbour scaling intentionally retains
        # razor-sharp blocks; the high-resolution HUD is composited afterward.
        size = (round(160 - 128 * strength), round(90 - 72 * strength))
        # The wrapper's normal transform is deliberately smooth for UI. Pixel
        # mode bypasses it and uses native nearest-neighbour scaling twice, so
        # every enlarged block has a hard edge and untouched colour.
        pixels = raw(self.screen)
        native_size = tuple(max(1, round(value * SCALE)) for value in size)
        coarse = native_pygame.transform.scale(pixels, native_size)
        pixels.blit(native_pygame.transform.scale(coarse, pixels.get_size()), (0, 0))

    def draw_fps(self) -> None:
        """Update the diagnostic label four times per second, not every frame."""
        timestamp = pygame.time.get_ticks()
        if timestamp - self.fps_sample_time >= 250:
            self.fps_sample_time = timestamp
            value = max(0, round(self.clock.get_fps()))
            if value != self.fps_value:
                self.fps_value = value
                self.fps_label = self.fonts["tiny"].render(f"FPS  {value}", True, (202, 214, 230))
        if self.fps_label is not None:
            self.screen.blit(self.fps_label, (18, SCREEN_HEIGHT - (18 if self.mode == "songs" else 29)))

    def draw_health_and_progress(self, now: int = 0) -> None:
        # The health strip touches the right edge of the lane and fills upward.
        pygame.draw.rect(self.screen, (34, 36, 35), (PLAYFIELD_RIGHT + 2, 0, 10, SCREEN_HEIGHT - 5))
        fill = round((SCREEN_HEIGHT - 5) * self.score_state.health / 100)
        if fill:
            color = (170, 190, 245) if self.score_state.health > 35 else (235, 139, 163)
            pygame.draw.rect(self.screen, color, (PLAYFIELD_RIGHT + 2, SCREEN_HEIGHT - 5 - fill, 10, fill))
        pygame.draw.rect(self.screen, (71, 75, 75), (0, SCREEN_HEIGHT - 5, SCREEN_WIDTH, 5))
        width = round(SCREEN_WIDTH * max(0, min(1, now / max(1, self.chart_end))))
        if width:
            pygame.draw.rect(self.screen, (161, 185, 243), (0, SCREEN_HEIGHT - 5, width, 5))

    def draw_countdown(self) -> None:
        elapsed = pygame.time.get_ticks() - self.countdown_start
        self.video.draw_still(self.screen)
        self.draw_dimming()
        pygame.draw.rect(self.screen, BLACK, (PLAYFIELD_X, 0, PLAYFIELD_RIGHT - PLAYFIELD_X, SCREEN_HEIGHT))
        pygame.draw.line(self.screen, EDGE, (PLAYFIELD_X, 0), (PLAYFIELD_X, SCREEN_HEIGHT), 2)
        pygame.draw.line(self.screen, EDGE, (PLAYFIELD_RIGHT, 0), (PLAYFIELD_RIGHT, SCREEN_HEIGHT), 2)
        self.draw_score_header()
        self.draw_targets_and_keys()
        self.draw_health_and_progress()
        # Scroll the title across the full-width strip throughout 3·2·1.
        strip = pygame.Rect(0, 120, SCREEN_WIDTH, 77)
        pygame.draw.rect(self.screen, (2, 4, 7), strip)
        pygame.draw.line(self.screen, (84, 92, 105), (0, 120), (SCREEN_WIDTH, 120), 1)
        pygame.draw.line(self.screen, (84, 92, 105), (0, 196), (SCREEN_WIDTH, 196), 1)
        title = self.countdown_title_image
        if title is not None:
            progress = max(0.0, min(1.0, elapsed / 3000))
            x = round(-title.get_width() + (SCREEN_WIDTH + title.get_width()) * progress)
            old_clip = self.screen.get_clip()
            self.screen.set_clip(strip)
            self.screen.blit(title, (x, 134))
            self.screen.set_clip(old_clip)
        remaining = max(1, 3 - elapsed // 1000)
        count = self.fonts["title"].render(str(remaining), True, WHITE)
        self.screen.blit(count, count.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)))
        if elapsed < 260:
            self.countdown_fade.set_alpha(round(255 * (1 - elapsed / 260)))
            self.screen.blit(self.countdown_fade, (0, 0))

    def draw_lead_in(self) -> None:
        self.video.draw_still(self.screen)
        self.draw_dimming()
        pygame.draw.rect(self.screen, BLACK, (PLAYFIELD_X, 0, PLAYFIELD_RIGHT - PLAYFIELD_X, SCREEN_HEIGHT))
        pygame.draw.line(self.screen, EDGE, (PLAYFIELD_X, 0), (PLAYFIELD_X, SCREEN_HEIGHT), 2)
        pygame.draw.line(self.screen, EDGE, (PLAYFIELD_RIGHT, 0), (PLAYFIELD_RIGHT, SCREEN_HEIGHT), 2)
        self.draw_score_header()
        self.draw_targets_and_keys()
        self.draw_health_and_progress()

    def adjust_setting(self, direction: int) -> None:
        s, key = self.settings, self.setting_key
        if key == "note_speed": s.note_speed = max(.5, min(40., round(s.note_speed + .1 * direction, 1)))
        elif key == "judgement_offset": s.judgement_offset = max(-200, min(200, s.judgement_offset + direction * 5))
        elif key == "music_volume": s.music_volume = max(0, min(100, s.music_volume + direction * 5))
        elif key == "preview_volume":
            s.preview_volume = max(0, min(100, s.preview_volume + direction * 5))
            self.music.set_volume(s.preview_volume / 100)
        elif key == "sfx_volume": s.sfx_volume = max(0, min(100, s.sfx_volume + direction * 5))
        elif key == "background_brightness": s.background_brightness = max(0, min(100, s.background_brightness + direction * 5))
        elif key == "circle_size": s.circle_size = max(60, min(140, s.circle_size + direction * 5))
        elif key == "bar_thickness": s.bar_thickness = max(50, min(180, s.bar_thickness + direction * 5))
        elif key == "preview_note": s.preview_note = "bar" if s.preview_note == "circle" else "circle"
        elif key == "tap_note_style": s.tap_note_style = "bar" if s.tap_note_style == "circle" else "circle"
        elif key == "hold_note_style":
            styles = ("same", "circle", "bar")
            s.hold_note_style = styles[(styles.index(s.hold_note_style) + direction) % len(styles)]
        elif key == "judgement_line": s.judgement_line = max(65, min(94, s.judgement_line + direction))
        s.save()

    def switch_nav(self, direction: int) -> None:
        self.mode = self.nav_modes[(self.nav_modes.index(self.mode) + direction) % len(self.nav_modes)]

    def pause_game(self) -> None:
        self.paused_mode = self.mode
        self.pause_started = pygame.time.get_ticks()
        self.pause_frame = self.screen.copy()
        self.pause_selection = 0
        if self.mode == "playing":
            self.music.pause()
        self.pressed_lanes.clear()
        self.mode = "pause"

    def choose_pause_option(self) -> None:
        if self.pause_selection == 0:
            if self.paused_mode in ("countdown", "lead_in"):
                self.start_song()
                self.pause_frame = None
            else:
                self.resume_started = pygame.time.get_ticks()
                self.mode = "resume_countdown"
        elif self.pause_selection == 1:
            self.pause_frame = None
            self.start_song()
        else:
            self.music.stop()
            self.pause_frame = None
            self.pressed_lanes.clear()
            self.mode = "songs"
            self.preview_started = -1
            self.preview_pause_until = pygame.time.get_ticks() + 250

    def finish_song(self, failed: bool = False) -> None:
        played_seconds = max(0, self.song_time() / 1000)
        self.music.stop()
        self.pressed_lanes.clear()
        self.failed = failed
        if not failed:
            if not self.play_modes.auto and self.play_modes.judgment == "NORMAL" and self.play_modes.arrangement == "NORMAL" and not self.play_modes.perfect_only and not self.play_modes.no_miss and not self.play_modes.pixel:
                self.record = save_record(f"{self.song_index}:{self.difficulty_name}", SongRecord(self.score_state.score, self.score_state.accuracy, self.score_state.best_combo, bool(self.notes) and self.score_state.counts["MISS"] == 0 and self.score_state.counts["BAD"] == 0))
            self.experience_result = None if self.play_modes.auto else award_play(self.play_modes, played_seconds)
            self.player_profile = load_profile()
            if not self.play_modes.auto:
                save_local_score(self.current_chart_path, self.score_state.score, self.score_state.accuracy, self.score_state.best_combo, self.experience_result[2])
            self.clear_frame = self.screen.copy()
            self.clear_result = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            draw_result(self.clear_result, self.fonts, self.score_state, self.current_song[0], self.current_artist, self.difficulty_name, self.current_song[5], experience=self.experience_result)
            fitted_centered(self.clear_result, "CLEAR", self.fonts["small"], SCREEN_WIDTH // 2, 184, 200, (112, 191, 245))
            self.clear_started = pygame.time.get_ticks()
            self.mode = "clear"
        else:
            self.experience_result = None
            self.death_frame = self.screen.copy()
            self.death_result = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            draw_result(self.death_result, self.fonts, self.score_state, self.current_song[0], self.current_artist, self.difficulty_name, self.current_song[5], True)
            fitted_centered(self.death_result, "FAILED", self.fonts["small"], SCREEN_WIDTH // 2, 184, 200, (215, 105, 115))
            self.death_started = pygame.time.get_ticks()
            self.mode = "death"

    def draw_death(self) -> None:
        elapsed = pygame.time.get_ticks() - self.death_started
        self.screen.blit(self.death_frame, (0, 0))
        if elapsed < 550:
            shade = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            shade.fill((0, 0, 0, min(190, round(elapsed / 550 * 190))))
            self.screen.blit(shade, (0, 0))
            if elapsed < 180:
                pygame.draw.rect(self.screen, (204, 76, 89), (PLAYFIELD_RIGHT + 2, 0, 10, SCREEN_HEIGHT - 5))
            curtain = round(min(300, elapsed / 550 * 300))
            pygame.draw.rect(self.screen, (15, 20, 27), (0, 0, curtain, SCREEN_HEIGHT))
            pygame.draw.rect(self.screen, (15, 20, 27), (SCREEN_WIDTH - curtain, 0, curtain, SCREEN_HEIGHT))
            label = self.fonts["title"].render("FAILED", True, (226, 107, 118))
            label.set_alpha(min(255, round(elapsed / 140 * 255)))
            self.screen.blit(label, label.get_rect(center=(SCREEN_WIDTH // 2, 344)))
            line_width = round(min(264, elapsed / 360 * 264))
            pygame.draw.line(self.screen, (215, 105, 115), (SCREEN_WIDTH // 2 - line_width // 2, 381), (SCREEN_WIDTH // 2 + line_width // 2, 381), 2)
        else:
            result = self.death_result.copy()
            result.set_alpha(min(255, round((elapsed - 550) / 350 * 255)))
            self.screen.blit(result, (0, 0))
        if elapsed >= 900:
            self.death_frame = None
            self.death_result = None
            self.mode = "result"

    def draw_clear(self) -> None:
        elapsed = pygame.time.get_ticks() - self.clear_started
        self.screen.blit(self.clear_frame, (0, 0))
        if elapsed < 500:
            shade = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            shade.fill((1, 4, 8, min(170, round(elapsed / 500 * 170))))
            self.screen.blit(shade, (0, 0))
            if elapsed < 180:
                pygame.draw.rect(self.screen, (112, 191, 245), (0, SCREEN_HEIGHT - 5, SCREEN_WIDTH, 5))
            # Side curtains focus the final clear message without covering the lane abruptly.
            curtain = round(min(300, elapsed / 500 * 300))
            pygame.draw.rect(self.screen, (15, 20, 27), (0, 0, curtain, SCREEN_HEIGHT))
            pygame.draw.rect(self.screen, (15, 20, 27), (SCREEN_WIDTH - curtain, 0, curtain, SCREEN_HEIGHT))
            label = self.fonts["title"].render("CLEAR", True, (112, 191, 245))
            label.set_alpha(min(255, round(elapsed / 130 * 255)))
            self.screen.blit(label, label.get_rect(center=(SCREEN_WIDTH // 2, 344)))
            line_width = round(min(264, elapsed / 350 * 264))
            pygame.draw.line(self.screen, (112, 191, 245), (SCREEN_WIDTH // 2 - line_width // 2, 381), (SCREEN_WIDTH // 2 + line_width // 2, 381), 2)
        else:
            result = self.clear_result.copy()
            result.set_alpha(min(255, round((elapsed - 500) / 350 * 255)))
            self.screen.blit(result, (0, 0))
        if elapsed >= 850:
            self.clear_frame = None
            self.clear_result = None
            self.mode = "result"

    def open_profile(self):
        self.player_profile = load_profile()
        self.profile_records = []
        for key, record in load_all_records().items():
            try:
                index, difficulty = key.split(":", 1)
                name = SONGS[int(index)][0] + "  ·  " + difficulty
            except (ValueError, IndexError):
                name = key
            self.profile_records.append((name, record))
        self.profile_records.sort(key=lambda row: row[0].casefold())
        self.profile_offset = 0
        self.profile_open = True

    def open_nickname_change(self):
        profile = load_profile()
        self.nickname_profile = profile
        self.nickname_text = profile.get("nickname", "")[:20]
        self.nickname_composition = ""
        self.nickname_message = "" if int(profile.get("nickname_tickets", 0)) else "변경권이 없습니다. 10판 완료마다 1장을 받아요."
        self.nickname_future = None
        self.nickname_change = bool(profile.get("nickname_registered"))
        if not self.nickname_change:
            self.nickname_text = ""
            self.nickname_message = ""
        self.nickname_open = True
        pygame.key.start_text_input()

    def submit_nickname(self):
        if self.nickname_future or self.nickname_composition:
            return
        nickname = self.nickname_text.strip()
        if not 1 <= len(nickname) <= 20:
            self.nickname_message = "닉네임을 1~20자로 입력해 주세요."
            return
        self.nickname_message = ""
        self.nickname_future = self.ranking_pool.submit(register_nickname, nickname, self.nickname_profile, self.nickname_change)

    def close_nickname(self):
        self.nickname_open = False
        self.nickname_composition = ""
        pygame.key.stop_text_input()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.settings.save()
            self.running = False
            return
        if event.type == pygame.VIDEORESIZE:
            return
        if self.nickname_open:
            if event.type == pygame.TEXTEDITING and not self.nickname_future:
                self.nickname_composition = event.text
            elif event.type == pygame.TEXTINPUT and not self.nickname_future:
                self.nickname_text = (self.nickname_text + event.text)[:20]
                self.nickname_composition = ""
                self.nickname_message = ""
            elif event.type == pygame.KEYDOWN and not self.nickname_future:
                if event.key == pygame.K_ESCAPE:
                    self.close_nickname()
                elif event.key == pygame.K_BACKSPACE and not self.nickname_composition:
                    self.nickname_text = self.nickname_text[:-1]
                    self.nickname_message = ""
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.submit_nickname()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not self.nickname_future:
                point = self.screen_point(event.pos)
                if gallery.NICKNAME_CANCEL.collidepoint(point):
                    self.close_nickname()
                elif gallery.NICKNAME_CONFIRM.collidepoint(point):
                    self.submit_nickname()
            return
        if self.profile_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.profile_open = False
            elif event.type == pygame.MOUSEWHEEL:
                self.profile_offset = max(0, min(max(0, len(self.profile_records)-5), self.profile_offset-event.y))
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                point = self.screen_point(event.pos)
                if gallery.PROFILE_CLOSE.collidepoint(point):
                    self.profile_open = False
                elif gallery.PROFILE_RENAME.collidepoint(point) and (self.player_profile.get("nickname_tickets", 0) > 0 or not self.player_profile.get("nickname_registered")):
                    self.open_nickname_change()
            return
        if self.mode == "songs" and self.ranking_open:
            if event.type == pygame.TEXTEDITING and self.ranking_search_focus:
                self.ranking_composition = event.text
            elif event.type == pygame.TEXTINPUT and self.ranking_search_focus:
                self.ranking_query = (self.ranking_query + event.text)[:80]
                self.ranking_composition = ""
                self.filter_ranking_songs()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.ranking_search_focus:
                        self.ranking_search_focus = False
                        self.ranking_composition = ""
                        pygame.key.stop_text_input()
                    else:
                        self.close_ranking()
                elif self.ranking_search_focus:
                    if event.key == pygame.K_BACKSPACE and not self.ranking_composition:
                        self.ranking_query = self.ranking_query[:-1]
                        self.filter_ranking_songs()
                    elif event.key == pygame.K_RETURN and not self.ranking_composition:
                        self.ranking_search_focus = False
                        pygame.key.stop_text_input()
                elif event.key == pygame.K_r:
                    self.refresh_ranking()
                elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    self.change_ranking_chart(self.ranking_chart_index + (1 if event.key == pygame.K_RIGHT else -1))
                elif event.key in (pygame.K_UP, pygame.K_DOWN) and self.ranking_filtered:
                    pos = self.ranking_filtered.index(self.ranking_song_index) if self.ranking_song_index in self.ranking_filtered else 0
                    pos = max(0, min(len(self.ranking_filtered)-1, pos + (1 if event.key == pygame.K_DOWN else -1)))
                    self.choose_ranking_song(self.ranking_filtered[pos])
                    self.ranking_list_offset = max(0, min(pos, max(pos-7, self.ranking_list_offset)))
            elif event.type == pygame.MOUSEWHEEL:
                point = self.screen_point(pygame.mouse.get_pos())
                if gallery.RANK_LIST.collidepoint(point):
                    self.ranking_list_offset = max(0, min(max(0, len(self.ranking_filtered)-8), self.ranking_list_offset-event.y))
                elif gallery.RANK_TABLE.collidepoint(point):
                    self.ranking_offset = max(0, min(max(0, len(self.ranking_rows)-5), self.ranking_offset-event.y))
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                point = self.screen_point(event.pos)
                if gallery.RANK_CLOSE.collidepoint(point):
                    self.close_ranking()
                elif gallery.RANK_RENAME.collidepoint(point):
                    self.open_nickname_change()
                elif gallery.RANK_SEARCH.collidepoint(point):
                    self.ranking_search_focus = True
                    pygame.key.start_text_input()
                else:
                    if self.ranking_search_focus:
                        self.ranking_search_focus = False
                        self.ranking_composition = ""
                        pygame.key.stop_text_input()
                    if gallery.RANK_PREV.collidepoint(point) or gallery.RANK_NEXT.collidepoint(point):
                        self.change_ranking_chart(self.ranking_chart_index + (1 if gallery.RANK_NEXT.collidepoint(point) else -1))
                    else:
                        for index, rect in gallery.ranking_chart_controls(self):
                            if rect.collidepoint(point):
                                self.change_ranking_chart(index)
                                break
                        for pos, index in enumerate(self.ranking_filtered[self.ranking_list_offset:self.ranking_list_offset+8]):
                            if pygame.Rect(38, 167+pos*58, 330, 54).collidepoint(point):
                                self.choose_ranking_song(index)
                                break
            return
        if self.mode == "songs" and self.gallery_search is not None:
            if event.type == pygame.TEXTINPUT:
                self.gallery_search = (self.gallery_search + event.text)[:80]
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_BACKSPACE:
                    self.gallery_search = self.gallery_search[:-1]
                elif event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                    match = self.gallery_match()
                    if event.key == pygame.K_RETURN and match is not None:
                        self.activate_gallery("song", match)
                    self.gallery_search = None
                    pygame.key.stop_text_input()
            elif event.type == pygame.MOUSEBUTTONDOWN and not gallery.SEARCH_BOX.collidepoint(self.screen_point(event.pos)):
                self.gallery_search = None
                pygame.key.stop_text_input()
            return
        if event.type == pygame.MOUSEWHEEL:
            x, y = self.screen_point(pygame.mouse.get_pos())
            direction = -event.y
            if not direction:
                return
            if self.mode == "songs":
                if self.gallery_empty: return
                if 40 <= x <= 1240 and 90 <= y <= 545:
                    self.scroll_songs(direction)
                return
            if self.mode == "play_preview":
                if self.play_preview_page == 0 and 42 <= x <= 836 and 252 <= y <= 390:
                    self.adjust_play_preview(direction)
                    return
                for i in range(self.play_preview_row_count()):
                    if gallery.preview_row(i).collidepoint(x,y):
                        self.play_preview_selection = i
                        if self.play_preview_page != 3: self.adjust_play_preview(direction)
                        break
                return
            if self.mode == "settings":
                for action, index, rect in gallery.setting_controls(self.setting_category):
                    if action == "row" and rect.collidepoint(x,y):
                        self.setting_index = index
                        if self.setting_key != "key_bindings": self.adjust_setting(direction)
                        return
            if self.mode == "updates":
                pages = max(1, len(load_update_log()))
                self.update_page = max(0, min(pages - 1, self.update_page + direction))
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.title_dragging and self.mode == "title":
                self.title_dragging = False
                x, _ = self.screen_point(event.pos)
                self.play_title_song(audio_duration(SONGS[self.title_song_index][2]) * max(0.0, min(1.0, (x - gallery.SEEK.x) / gallery.SEEK.w)))
            return
        if event.type == pygame.MOUSEMOTION and self.title_dragging and self.mode == "title":
            x, _ = self.screen_point(event.pos)
            self.title_position = audio_duration(SONGS[self.title_song_index][2]) * max(0.0, min(1.0, (x - gallery.SEEK.x) / gallery.SEEK.w))
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = self.screen_point(event.pos)
            if self.mode in {"title", "songs", "play_preview", "settings", "records", "updates", "help", "pause", "result"} and self.button_rect(event) is None:
                return
            if self.mode == "title" and gallery.PROFILE_BUTTON.collidepoint(x,y):
                self.open_profile()
                return
            if self.mode == "title" and gallery.SEEK.collidepoint(x,y):
                self.title_dragging = True
                self.title_position = audio_duration(SONGS[self.title_song_index][2]) * max(0.0, min(1.0, (x - gallery.SEEK.x) / gallery.SEEK.w))
                return
            if self.mode == "title" and any(r.collidepoint(x,y) for r in gallery.TRANSPORT):
                if gallery.TRANSPORT[0].collidepoint(x,y): self.change_title_song(-1)
                elif gallery.TRANSPORT[1].collidepoint(x,y):
                    self.title_paused = not self.title_paused
                    if self.title_paused: self.music.pause()
                    else: self.music.unpause()
                elif gallery.TRANSPORT[2].collidepoint(x,y): self.change_title_song(1)
                return
            if self.mode == "title":
                for index in range(4):
                    if self.title_button_rect(index).collidepoint(x, y):
                        self.title_selection = index
                        self.activate_title_selection()
                        return
                return
            if self.mode == "pause" and 453 <= x <= 827 and 290 <= y <= 500:
                index = (y - 290) // 76
                if index < 3 and y <= 290 + index * 76 + 58:
                    self.pause_selection = index
                    self.choose_pause_option()
                return
            if self.mode == "result" and 632 <= y <= 690:
                if 503 <= x <= 850: self.mode = "songs"
                elif 853 <= x <= 1218: self.start_song()
                return
            if self.mode == "play_preview":
                for i in range(4):
                    if gallery.preview_tab(i).collidepoint(x, y):
                        self.set_play_preview_page(i)
                        return
                if self.play_preview_page == 0:
                    choices = gallery.preview_difficulties(self.difficulty_index, len(self.current_song[3]))
                    for index, rect in choices:
                        if rect.collidepoint(x, y):
                            self.select_difficulty(index)
                            return
                    if choices and choices[0][0] > 0 and gallery.PREVIEW_DIFF_PREV.collidepoint(x, y):
                        self.select_difficulty(choices[0][0] - 1)
                        return
                    if choices and choices[-1][0] < len(self.current_song[3])-1 and gallery.PREVIEW_DIFF_NEXT.collidepoint(x, y):
                        self.select_difficulty(choices[-1][0] + 1)
                        return
                elif 42 <= x <= 836 and 252 <= y < 582:
                    self.play_preview_selection = (y - 252) // 55
                    if self.play_preview_selection < self.play_preview_row_count():
                        if self.play_preview_page == 3:
                            self.binding_lane = self.play_preview_selection
                            self.binding_error = ""
                        elif x >= 600:
                            self.adjust_play_preview(-1 if x < 690 else 1)
                if gallery.PREVIEW_START.collidepoint(x, y):
                    self.begin_song_intro()
                return
            if self.mode == "songs":
                for (action,value), rect in gallery.gallery_controls(self):
                    if rect.collidepoint(x,y):
                        self.activate_gallery(action,value)
                        return
            if self.mode in self.nav_modes and self.mode != "songs":
                for mode, _, rect in gallery.nav_controls():
                    if rect.collidepoint(x,y):
                        self.mode = mode
                        return
            if self.mode == "settings":
                for action,index,rect in gallery.setting_controls(self.setting_category):
                    if rect.collidepoint(x,y):
                        if action == "category":
                            self.setting_category, self.setting_index = index, 0
                        else:
                            self.setting_index = index
                            if self.setting_key == "key_bindings":
                                self.binding_lane = 0
                                self.binding_error = ""
                            elif x >= 409:
                                self.adjust_setting(-1 if x <= 459 else 1)
                        return
        if event.type == pygame.KEYUP and self.mode in ("playing", "countdown", "lead_in", "preroll"):
            for lane, name in enumerate(self.settings.key_bindings):
                if event.key == pygame.key.key_code(name):
                    self.pressed_lanes.discard(lane)
                    if self.mode == "playing" and not self.play_modes.auto: self.release_lane(lane)
                    return
        if event.type != pygame.KEYDOWN:
            return
        if self.binding_lane is not None:
            if event.key == pygame.K_ESCAPE:
                self.binding_lane = None
                self.binding_error = ""
                return
            key_name = pygame.key.name(event.key)
            if not is_allowed_binding(key_name):
                self.binding_error = "시스템 및 제어 키는 레인에 지정할 수 없습니다."
                self.binding_error_until = pygame.time.get_ticks() + 2200
                return
            if key_name in (self.settings.key_bindings[:self.binding_lane] + self.settings.key_bindings[self.binding_lane + 1:]):
                self.binding_error = "같은 키는 두 레인에 중복 지정할 수 없습니다."
                self.binding_error_until = pygame.time.get_ticks() + 2200
                return
            self.settings.key_bindings[self.binding_lane] = key_name
            self.binding_error = ""
            self.binding_lane = None if self.binding_lane == 3 else self.binding_lane + 1
            self.settings.save()
            return
        if self.mode in self.nav_modes:
            action = next((name for name,key in gallery.MENU_KEYS.items() if event.key == key), None)
            if action:
                if not getattr(event,"repeat",False):
                    if self.mode == "songs":
                        if action != "songs" and (action != "search" or not self.gallery_empty):
                            self.activate_gallery(action,None)
                    elif action in self.nav_modes:
                        self.mode = action
                return
        if event.key == pygame.K_ESCAPE:
            if self.mode in ("playing", "countdown", "lead_in", "preroll"):
                self.pause_game()
                return
            if self.mode == "pause":
                self.pause_selection = 0
                self.choose_pause_option()
                return
            if self.mode == "resume_countdown":
                self.mode = "pause"
                return
            if self.mode == "intro":
                self.music.stop()
                self.intro_music_active = False
                self.intro_previous = None
            if self.mode == "play_preview":
                self.mode = "songs"
            elif self.mode in ("settings", "records", "updates", "help"):
                self.mode = self.menu_origin
            elif self.mode == "songs":
                self.music.stop()
                self.mode = "title"
                self.title_preview_started = -1
            elif self.mode == "title":
                # Leave the title screen only through the explicit 종료 item.
                pass
            else:
                self.mode = "songs"
            return
        if self.mode == "title":
            if event.key in (pygame.K_UP, pygame.K_LEFT): self.title_selection = (self.title_selection - 1) % 4
            elif event.key in (pygame.K_DOWN, pygame.K_RIGHT): self.title_selection = (self.title_selection + 1) % 4
            elif event.key == pygame.K_RETURN: self.activate_title_selection()
            return
        if self.mode == "songs":
            if self.gallery_empty and event.key not in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_TAB):
                return
            if event.key == pygame.K_r:
                self.open_ranking()
            elif event.key == pygame.K_RETURN: self.begin_play_preview()
            elif event.key == pygame.K_LSHIFT:
                self.shift_song_filter(-1)
            elif event.key == pygame.K_RSHIFT:
                self.shift_song_filter(1)
            elif event.key == pygame.K_LEFT and event.mod & pygame.KMOD_SHIFT:
                self.shift_song_filter(-1)
            elif event.key == pygame.K_RIGHT and event.mod & pygame.KMOD_SHIFT:
                self.shift_song_filter(1)
            elif event.key == pygame.K_f:
                self.favorites = toggle_favorite(self.song_key())
                if self.song_filter == "FAVORITE": self.set_song_filter("FAVORITE")
            elif event.key == pygame.K_TAB:
                self.music.stop(); self.preview_started = -1; self.menu_origin = "songs"; self.mode = "settings"
            elif event.key == pygame.K_1:
                self.settings.note_speed = max(.5, round(self.settings.note_speed - .1, 1)); self.settings.save()
            elif event.key == pygame.K_2:
                self.settings.note_speed = min(40., round(self.settings.note_speed + .1, 1)); self.settings.save()
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
                if event.key in (pygame.K_UP, pygame.K_DOWN):
                    self.scroll_songs(1 if event.key == pygame.K_DOWN else -1)
                else:
                    self.select_song(1 if event.key == pygame.K_RIGHT else -1)
            elif event.key == pygame.K_SLASH:
                self.activate_gallery("search", None)
        elif self.mode == "play_preview":
            if event.key == pygame.K_RETURN and self.play_preview_page != 3: self.begin_song_intro()
            elif event.key == pygame.K_TAB: self.set_play_preview_page(self.play_preview_page + 1)
            elif event.key == pygame.K_UP: self.play_preview_selection = (self.play_preview_selection - 1) % self.play_preview_row_count()
            elif event.key == pygame.K_DOWN: self.play_preview_selection = (self.play_preview_selection + 1) % self.play_preview_row_count()
            elif event.key == pygame.K_LEFT: self.adjust_play_preview(-1)
            elif event.key == pygame.K_RIGHT: self.adjust_play_preview(1)
            elif event.key == pygame.K_RETURN and self.play_preview_page == 3:
                self.binding_lane = self.play_preview_selection
            elif event.key == pygame.K_1 and self.play_preview_page == 1:
                self.play_preview_selection = 0; self.adjust_play_preview(-1)
            elif event.key == pygame.K_2 and self.play_preview_page == 1:
                self.play_preview_selection = 0; self.adjust_play_preview(1)
        elif self.mode == "settings":
            keys = SETTING_GROUPS[SETTING_CATEGORIES[self.setting_category]]
            if event.key == pygame.K_TAB:
                self.setting_category = (self.setting_category + 1) % len(SETTING_CATEGORIES)
                self.setting_index = 0
            elif event.key == pygame.K_UP: self.setting_index = (self.setting_index - 1) % len(keys)
            elif event.key == pygame.K_DOWN: self.setting_index = (self.setting_index + 1) % len(keys)
            elif event.key == pygame.K_LEFT: self.adjust_setting(-1)
            elif event.key == pygame.K_RIGHT: self.adjust_setting(1)
            elif event.key == pygame.K_RETURN and self.setting_key == "key_bindings":
                self.binding_lane = 0
                self.binding_error = ""
        elif self.mode == "updates":
            pages = max(1, len(load_update_log()))
            if event.key == pygame.K_UP: self.update_page = max(0, self.update_page - 1)
            elif event.key == pygame.K_DOWN: self.update_page = min(pages - 1, self.update_page + 1)
            elif event.key == pygame.K_RIGHT: self.switch_nav(1)
            elif event.key == pygame.K_LEFT: self.switch_nav(-1)
        elif self.mode in ("records", "help"):
            if event.key == pygame.K_RIGHT: self.switch_nav(1)
            elif event.key == pygame.K_LEFT: self.switch_nav(-1)
        elif self.mode == "pause":
            if event.key == pygame.K_UP: self.pause_selection = (self.pause_selection - 1) % 3
            elif event.key == pygame.K_DOWN: self.pause_selection = (self.pause_selection + 1) % 3
            elif event.key == pygame.K_RETURN: self.choose_pause_option()
        elif self.mode in ("playing", "countdown", "lead_in", "preroll"):
            for lane, name in enumerate(self.settings.key_bindings):
                if event.key == pygame.key.key_code(name):
                    self.pressed_lanes.add(lane)
                    if self.mode == "playing" and not self.play_modes.auto and not getattr(event, "repeat", False): self.handle_lane_press(lane)
                    break
        elif self.mode == "result":
            if event.key == pygame.K_RETURN: self.mode = "songs"
            elif event.key == pygame.K_r: self.start_song()

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                rect = self.button_rect(event)
                if rect is not None:
                    self.press_rect = rect
                    self.press_started = pygame.time.get_ticks()
                    self.press_mode = self.mode
                self.handle_event(event)
            if self.press_rect is not None and (pygame.time.get_ticks() - self.press_started >= 125 or getattr(self, 'press_mode', None) != self.mode):
                self.press_rect = None
            hide_cursor = self.mode in ("intro", "countdown", "lead_in", "preroll", "playing", "death", "clear", "resume_countdown")
            if hide_cursor != self.cursor_hidden:
                pygame.mouse.set_visible(not hide_cursor)
                self.cursor_hidden = hide_cursor
            if self.mode == "title":
                self.update_title_preview()
                mx, my = self.screen_point(pygame.mouse.get_pos())
                # Keep the expanded row while the pointer is in its moving
                # bounds. Otherwise the pushed row can steal hover each frame.
                held = self.title_hovered
                hovered_title = held if held is not None and self.title_button_rect(held).collidepoint(mx, my) else next((i for i in range(4) if self.title_button_rect(i).collidepoint(mx, my)), None)
                if hovered_title is not None:
                    if hovered_title != self.title_hovered:
                        self.title_hovered = hovered_title
                        self.hover_strength = 0.0
                    self.hover_strength = min(1.0, self.hover_strength + max(.12, self.clock.get_time() / 105))
                else:
                    self.title_hovered = None
                    self.hover_strength = 0.0
                gallery.title(self, SONGS, hovered_title)
                if self.profile_open:
                    gallery.profile_view(self)
                if self.nickname_open:
                    if self.nickname_future and self.nickname_future.done():
                        try:
                            registered = self.nickname_future.result()
                            self.nickname_message = "" if registered else "이미 사용 중인 닉네임입니다."
                        except ValueError as error:
                            registered = False
                            self.nickname_message = str(error)
                        except Exception:
                            registered = False
                            self.nickname_message = "등록하지 못했습니다. 인터넷 연결을 확인해 주세요."
                        self.nickname_future = None
                        if registered:
                            self.close_nickname()
                            self.player_profile = load_profile()
                            if not self.nickname_change and not self.profile_open:
                                self.activate_title_selection()
                    if self.nickname_open:
                        gallery.nickname_dialog(self)
            elif self.mode == "songs":
                self.update_song_preview()
                gallery.update_scroll(self)
                gallery.songs(self, SONGS)
                if self.ranking_open:
                    gallery.leaderboard(self)
                    if self.nickname_open:
                        if self.nickname_future and self.nickname_future.done():
                            try:
                                registered = self.nickname_future.result()
                                self.nickname_message = "" if registered else "이미 사용 중인 닉네임입니다."
                            except ValueError as error:
                                registered = False
                                self.nickname_message = str(error)
                            except Exception:
                                registered = False
                                self.nickname_message = "등록하지 못했습니다. 인터넷 연결을 확인해 주세요."
                            self.nickname_future = None
                            if registered:
                                self.close_nickname()
                                self.ranking_profile = load_profile()
                                self.player_profile = self.ranking_profile
                                self.ranking_notice = "닉네임을 변경했습니다."
                                self.refresh_ranking()
                        if self.nickname_open:
                            gallery.nickname_dialog(self)
            elif self.mode == "settings":
                if self.setting_category == 3:
                    if self.menu_origin == "songs": self.update_song_preview()
                    else: self.update_title_preview()
                if self.binding_error and pygame.time.get_ticks() >= self.binding_error_until:
                    self.binding_error = ""
                gallery.settings(self)
            elif self.mode == "play_preview":
                self.update_song_preview()
                error = self.binding_error if pygame.time.get_ticks() < self.binding_error_until else ""
                draw_play_preview(self.screen, self.fonts, self.settings, self.current_display_song, self.difficulty_name, self.play_preview_selection, pygame.time.get_ticks(), self.play_modes, self.play_preview_page, self.binding_lane, error, self.difficulty_index)
            elif self.mode == "records": draw_records(self.screen, self.fonts, self.record, self.current_song[0], self.difficulty_name, len(self.chart))
            elif self.mode == "updates": draw_updates(self.screen, self.fonts, self.update_page)
            elif self.mode == "help": gallery.help_screen(self.screen, self.fonts)
            elif self.mode == "intro":
                self.draw_song_intro()
                if pygame.time.get_ticks() - self.intro_start >= INTRO_DURATION_MS:
                    self.start_song()
            elif self.mode == "countdown":
                self.draw_countdown()
                if pygame.time.get_ticks() - self.countdown_start >= 3000:
                    self.lead_in_start = pygame.time.get_ticks()
                    self.mode = "lead_in"
            elif self.mode == "lead_in":
                self.draw_lead_in()
                if pygame.time.get_ticks() - self.lead_in_start >= 1000: self.start_preroll()
            elif self.mode == "preroll":
                self.draw_game()
                if self.song_time() >= 0: self.start_playback()
            elif self.mode == "playing":
                if self.play_modes.auto: self.update_auto()
                else: self.update_misses(); self.update_holds()
                if self.immediate_fail_requested:
                    self.immediate_fail_requested = False
                    self.finish_song(failed=True)
                else:
                    self.draw_game()
                    if self.song_time() > self.chart_end and all(note.judged for note in self.notes):
                        self.finish_song(failed=self.score_state.depleted)
            elif self.mode == "pause":
                draw_pause(self.screen, self.pause_frame, self.pause_selection, pygame.time.get_ticks() - self.pause_started)
            elif self.mode == "resume_countdown":
                elapsed = pygame.time.get_ticks() - self.resume_started
                draw_resume_countdown(self.screen, self.pause_frame, elapsed)
                if elapsed >= 3000:
                    paused_duration = pygame.time.get_ticks() - self.pause_started
                    self.song_start += paused_duration
                    self.song_clock_last = time.perf_counter()
                    self.pause_frame = None
                    self.pressed_lanes.clear()
                    self.mode = self.paused_mode
                    if self.mode == "playing": self.music.unpause()
            elif self.mode == "death":
                self.draw_death()
            elif self.mode == "clear":
                self.draw_clear()
            else:
                draw_result(self.screen, self.fonts, self.score_state, self.current_song[0], self.current_artist, self.difficulty_name, self.current_song[5], self.failed, self.experience_result)
                if self.failed:
                    fitted_centered(self.screen, "FAILED", self.fonts["small"], SCREEN_WIDTH // 2, 184, 200, (215, 105, 115))
            self.draw_button_hover()
            self.draw_button_press()
            self.draw_menu_transition()
            self.draw_fps()
            self.present()
            # Input is consumed on every update.  Do not impose a 120 Hz game
            # loop cap while playing: the keyboard driver supplies its own
            # report rate, and lower render latency keeps those reports timely.
            # A paced 240 Hz presentation is smoother than an uncapped loop:
            # it prevents uneven frame bursts while retaining low input latency.
            self.clock.tick(240 if self.mode in ("playing", "preroll", "countdown", "lead_in") else 120 if self.mode in ("title", "songs", "settings", "records", "updates", "help") else 60)
        self.ranking_pool.shutdown(wait=False, cancel_futures=True)
        self.gallery_tiles.close()
        pygame.mouse.set_visible(True)
        self.video.close(); pygame.quit()

from __future__ import annotations

from .rendering import pygame, raw, ratio
from .version import VERSION
import pygame as native_pygame
import math
import random

from .config import BLACK, DIFFICULTIES, DIFFICULTY_COLORS, GAME_TITLE, LANE_WIDTH, ROOT, SCREEN_HEIGHT, SCREEN_WIDTH, WHITE
from .records import SongRecord
from .settings import GameSettings
from .note import FallingNote, draw_judgement_targets
from .audio_info import audio_duration, format_duration
from .update_log import load_update_log

MUTED, PANEL, PANEL_DIM = (172, 183, 207), (21, 29, 53), (33, 42, 73)
BLUE, LINE = (175, 199, 248), (78, 90, 131)
_art_cache = {}
_source_art_cache = {}
_small_art_cache = {}
_font_cache = {}
_editorial_font_cache = {}
_font_specs = {}
_text_cache = {}
_box_cache = {}
_background_cache = None
_title_curve_cache = None
_pause_veil = None
_resume_veil = None
_title_character = None
_title_icon_cache = {}
_title_frame_cache = {}
_title_hover_card_cache = {}
_song_frame_cache = {}


class SmoothFont:
    def __init__(self, size: int, bold: bool = False, italic: bool = False):
        self.base = ui_font(size, bold, italic)
        _font_specs[id(self)] = (size, bold, italic)

    def render(self, value, antialias=True, color=WHITE, background=None):
        image = rendered_text(value, self, color).copy()
        if background is not None:
            filled = pygame.Surface(image.get_size())
            filled.fill(background)
            filled.blit(image, (0, 0))
            return filled
        return image

    def size(self, value):
        return self.base.size(value)

    def get_height(self):
        return self.base.get_height()

    def get_bold(self):
        return self.base.get_bold()

    def get_italic(self):
        return self.base.get_italic()


def title_icon(kind: int, color: tuple[int, int, int]) -> pygame.Surface:
    key = kind, color
    if key not in _title_icon_cache:
        high = pygame.Surface((120, 120), pygame.SRCALPHA)
        cx, cy = 60, 60
        if kind == 0:
            pygame.draw.polygon(high, color, ((35, 20), (35, 100), (105, 60)))
        elif kind == 1:
            pygame.draw.circle(high, color, (cx, cy), 37, 15)
            pygame.draw.circle(high, color, (cx, cy), 8)
            for dx, dy in ((0, -51), (0, 51), (-51, 0), (51, 0), (-36, -36), (36, 36), (-36, 36), (36, -36)):
                pygame.draw.line(high, color, (cx + dx * .65, cy + dy * .65), (cx + dx, cy + dy), 13)
        elif kind == 2:
            for index, height in enumerate((37, 78, 56)):
                pygame.draw.rect(high, color, (17 + index * 34, 101 - height, 23, height))
        elif kind == 3:
            pygame.draw.circle(high, color, (cx, cy), 48, 13)
            pygame.draw.circle(high, color, (cx, 33), 7)
            pygame.draw.line(high, color, (cx, 51), (cx, 86), 12)
        else:
            pygame.draw.circle(high, color, (cx, cy), 47, 13)
            pygame.draw.rect(high, (0, 0, 0, 0), (48, 5, 24, 44))
            pygame.draw.line(high, color, (cx, 8), (cx, 62), 14)
        _title_icon_cache[key] = pygame.transform.smoothscale(high, (32, 32))
    return _title_icon_cache[key]


def rank_for_accuracy(accuracy: float, has_record: bool = True) -> str:
    if not has_record:
        return "--"
    for threshold, grade in ((95, "S"), (90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if accuracy >= threshold:
            return grade
    return "F"


def title_menu_rect(index: int, expanded: int | None = None, progress: float = 0.0) -> pygame.Rect:
    # The title layout keeps every menu edge perfectly stable; only the fill
    # and ink change on hover, so the premium editorial grid never jitters.
    return pygame.Rect(900, 154 + index * 104, 330, 82)


def draw_title(surface, songs, song_index: int, selected: int, transition: float = 1.0, position: float = 0, duration: float = 0, paused: bool = False, hovered: int | None = None, hover_progress: float = 0.0) -> None:
    key = (song_index, str(songs[song_index][5]))
    if key not in _title_frame_cache:
        if len(_title_frame_cache) >= 3:
            _title_frame_cache.pop(next(iter(_title_frame_cache)))
        frame = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        _draw_title(frame, songs, song_index, selected, transition)
        _title_frame_cache[key] = frame
    surface.blit(_title_frame_cache[key], (0, 0))
    draw_title_menu(surface, hovered, hover_progress)
    draw_title_player(surface, position, duration, paused)


def draw_title_player(surface, position: float, duration: float, paused: bool):
    left, right, y = 884, 1183, 660
    pygame.draw.line(surface, (86, 91, 94), (left, y), (right, y), 2)
    fraction = max(0.0, min(1.0, position / duration)) if duration > 0 else 0.0
    x = round(left + (right - left) * fraction)
    if x > left: pygame.draw.line(surface, BLUE, (left, y), (x, y), 2)
    pygame.draw.circle(surface, (244, 239, 227), (x, y), 5)
    text(surface, format_duration(position), ui_font(11), 884, 671, MUTED)
    fitted(surface, format_duration(duration), ui_font(11), 1144, 671, 40, MUTED)
    for x, label in ((802, "‹"), (829, "▶" if paused else "Ⅱ"), (856, "›")):
        fitted_centered(surface, label, ui_font(15, True), x, 676, 24, (235, 232, 224))


def _draw_title(surface, songs, song_index: int, selected: int, transition: float = 1.0, hovered: int | None = None) -> None:
    draw_background(surface)
    song = songs[song_index]
    rule = (194, 190, 180)
    pygame.draw.line(surface, rule, (28, 14), (28, 704), 1)
    pygame.draw.line(surface, rule, (28, 14), (1252, 14), 1)
    pygame.draw.line(surface, rule, (28, 704), (1252, 704), 1)
    pygame.draw.line(surface, rule, (1252, 14), (1252, 704), 1)
    draw_title_curve(surface)
    smooth_polygon(surface, (45, 57, 65), ((0, 0), (255, 0), (173, 100), (0, 100)))
    smooth_polygon(surface, (40, 51, 61), ((414, 704), (603, 704), (698, 459), (576, 459)))
    pygame.draw.line(surface, rule, (62, 309), (590, 309), 1)
    text(surface, GAME_TITLE, editorial_font(110, True), 58, 126, (244, 239, 227))
    text(surface, "F O U R   K E Y   R H Y T H M", editorial_font(16), 64, 291, (235, 231, 222))
    pygame.draw.line(surface, rule, (503, 304), (646, 304), 1)
    draw_art(surface, pygame.Rect(66, 376, 202, 202), image_path=song[5])
    text(surface, "NOW PLAYING", editorial_font(13), 299, 396, (235, 231, 222))
    pygame.draw.line(surface, rule, (299, 419), (642, 419), 1)
    fitted(surface, song[0], editorial_font(31, True), 299, 447, 345, (244, 239, 227))
    preview_index = next((i for i, (audio, rate) in enumerate(zip(song[6], song[10])) if audio == song[2] and abs(rate - 1.0) < .001), 0)
    preview_artist = song[11][preview_index] if len(song) > 11 and preview_index < len(song[11]) else song[1]
    fitted(surface, preview_artist, editorial_font(19), 300, 501, 330, (234, 229, 219))
    pygame.draw.line(surface, rule, (66, 598), (642, 598), 1)
    pygame.draw.rect(surface, (19, 22, 24), (770, 589, 450, 104))
    pygame.draw.rect(surface, rule, (770, 589, 450, 104), 1)
    draw_art(surface, pygame.Rect(790, 606, 56, 56), image_path=song[5])
    text(surface, "NOW PLAYING", editorial_font(11), 871, 605, (235, 231, 222))
    fitted(surface, song[0], editorial_font(17, True), 871, 624, 300, (244, 239, 227))
    text(surface, f"v{VERSION}", editorial_font(12), 48, 678, (220, 216, 205))


def draw_title_menu(surface, hovered: int | None, progress: float) -> None:
    """Premium title actions: stable geometry with a crisp fill response."""
    progress = max(0.0, min(1.0, progress))
    eased = 1 - (1 - progress) ** 4
    for index, label in enumerate(("PLAY", "SETTINGS", "UPDATE LOG", "EXIT")):
        rect = title_menu_rect(index, hovered, eased)
        active = hovered == index and eased > 0
        if active:
            fill = pygame.Surface(rect.size, pygame.SRCALPHA)
            fill.fill((*BLUE, round(230 * eased)))
            surface.blit(fill, rect.topleft)
        pygame.draw.rect(surface, (210, 207, 197), rect, 1)
        if index == 0:
            text(surface, "▶", ui_font(22, True), rect.x + 42, rect.centery - 14, BLACK if active else (244, 239, 227))
        fitted_centered(surface, label, editorial_font(25), rect.centerx + (18 if index == 0 else 0), rect.centery, 245, BLACK if active else (244, 239, 227))


def preload_song_art(songs):
    draw_background(pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT)))
    for song in songs:
        path = song[5]
        if path and path.exists():
            path_key = str(path)
            if path_key not in _source_art_cache:
                _source_art_cache[path_key] = pygame.image.load(path_key).convert()
            for size, selected in (((378, 352), True), ((138, 138), True), ((67, 67), False)):
                draw_art(pygame.Surface(size), pygame.Rect((0, 0), size), selected, image_path=path)


def ui_font(size, bold=False, italic=False):
    key = (size, bold, italic)
    if key not in _font_cache:
        font = pygame.font.SysFont("malgungothic", size, bold=bold, italic=italic)
        _font_cache[key] = font
        _font_specs[id(font)] = key
    return _font_cache[key]


def editorial_font(size, italic=False):
    key = (size, italic)
    if key not in _editorial_font_cache:
        _editorial_font_cache[key] = pygame.font.SysFont("georgia", size, italic=italic)
        _font_specs[id(_editorial_font_cache[key])] = (size, False, italic, "editorial")
    return _editorial_font_cache[key]


def draw_background(surface):
    from . import gallery
    gallery.draw_space(surface)
    # Shared editorial frame ties the menus together without extra image work.
    rule = (69, 82, 121)
    pygame.draw.line(surface, rule, (26, 0), (26, SCREEN_HEIGHT), 1)
    pygame.draw.line(surface, rule, (0, 70), (SCREEN_WIDTH, 70), 1)
    pygame.draw.line(surface, rule, (0, SCREEN_HEIGHT - 28), (SCREEN_WIDTH, SCREEN_HEIGHT - 28), 1)


def draw_title_curve(surface):
    global _title_curve_cache
    if _title_curve_cache is None:
        # Rasterize the curve at 4x the actual output, then downsample once.
        scale = ratio(surface)
        oversample = 4
        width, height = (round(SCREEN_WIDTH * scale), round(SCREEN_HEIGHT * scale))
        high = native_pygame.Surface((width * oversample, height * oversample), native_pygame.SRCALPHA)
        factor = scale * oversample
        points = [(round((724 + .0018 * (y - 420) ** 2) * factor), round(y * factor)) for y in range(721)]
        native_pygame.draw.lines(high, (200, 196, 185, 215), False, points, max(1, round(factor * .7)))
        _title_curve_cache = native_pygame.transform.smoothscale(high, (width, height))
    raw(surface).blit(_title_curve_cache, (0, 0))


def smooth_polygon(surface, color, points, width=0):
    vertices = [(round(x), round(y)) for x, y in points]
    if width:
        pygame.draw.polygon(surface, color, vertices, width)
    else:
        pygame.gfxdraw.filled_polygon(surface, vertices, color)
    pygame.gfxdraw.aapolygon(surface, vertices, color)


def draw_box(surface, rect, color=PANEL, radius=12, border=None):
    rect = pygame.Rect(rect)
    if rect.width <= 0 or rect.height <= 0:
        return
    key = (rect.size, color, radius, border)
    art = _box_cache.get(key)
    if art is None:
        if len(_box_cache) > 512:
            _box_cache.clear()
        high = pygame.Surface((rect.width * 2, rect.height * 2), pygame.SRCALPHA)
        pygame.draw.rect(high, color, high.get_rect(), border_radius=radius * 2)
        if border:
            pygame.draw.rect(high, border, high.get_rect(), 2, border_radius=radius * 2)
        art = pygame.transform.smoothscale(high, rect.size)
        _box_cache[key] = art
    surface.blit(art, rect.topleft)


def centered(surface, value, font, x, y, color=WHITE):
    image = rendered_text(value, font, color)
    surface.blit(image, image.get_rect(center=(x, y)))


def text(surface, value, font, x, y, color=WHITE):
    surface.blit(rendered_text(value, font, color), (x, y))


def rendered_text(value, font, color=WHITE):
    spec = _font_specs.get(id(font))
    if spec and len(spec) > 3 and any(ord(char) > 127 for char in value):
        font = ui_font(spec[0], spec[1], spec[2])
    key = (id(font), value, color)
    if key not in _text_cache:
        if len(_text_cache) > 4096:
            # Evict gradually: clearing everything caused simultaneous rerenders.
            for old_key in list(_text_cache)[:256]:
                del _text_cache[old_key]
        spec = _font_specs.get(id(font))
        if spec and value:
            size, bold, italic = spec[:3]
            factor = 4 if size <= 22 else 3
            high_font = editorial_font(size * factor, italic) if len(spec) > 3 else ui_font(size * factor, bold, italic)
            high = high_font.render(value, True, color)
            _text_cache[key] = pygame.transform.smoothscale(high, (max(1, round(high.get_width() / factor)), max(1, round(high.get_height() / factor))))
        else:
            _text_cache[key] = font.render(value, True, color)
    return _text_cache[key]


def draw_top_nav(surface, fonts, active):
    pygame.draw.rect(surface, (23, 24, 24), (0, 0, SCREEN_WIDTH, 65))
    pygame.draw.line(surface, LINE, (0, 64), (SCREEN_WIDTH, 64), 1)
    text(surface, GAME_TITLE, editorial_font(28, True), 39, 15, (244, 239, 227))
    pygame.draw.line(surface, LINE, (280, 17), (280, 48), 1)
    for index, (key, label) in enumerate((("songs", "곡 선택"), ("settings", "설정"), ("updates", "업데이트"), ("help", "도움말"))):
        x = 355 + index * 145
        text(surface, label, ui_font(18, key == active), x, 22, WHITE if key == active else MUTED)
        if key == active:
            pygame.draw.rect(surface, BLUE, (x - 4, 61, 92, 2))


def draw_art(surface, rect, selected=True, accent=(55, 125, 235), image_path=None):
    key = (rect.size, selected, str(image_path))
    if key not in _art_cache:
        w, h = rect.size
        art = pygame.Surface((w, h))
        if image_path and image_path.exists():
            path_key = str(image_path)
            if path_key not in _source_art_cache:
                _source_art_cache[path_key] = pygame.image.load(path_key).convert()
            source = _source_art_cache[path_key]
            scale = max(w / source.get_width(), h / source.get_height())
            cover = pygame.transform.smoothscale(source, (round(source.get_width() * scale), round(source.get_height() * scale)))
            art.blit(cover, ((w - cover.get_width()) // 2, (h - cover.get_height()) // 2))
        else:
            art.fill((22, 26, 31))
        pygame.draw.rect(art, WHITE if selected else (91, 95, 102), art.get_rect(), 1)
        _art_cache[key] = art
    surface.blit(_art_cache[key], rect.topleft)


def fitting_font(value, font, max_width):
    if rendered_text(value, font).get_width() <= max_width:
        return font
    spec = _font_specs.get(id(font), (font.get_height(),))
    base_size = spec[0]
    is_editorial = len(spec) > 3 and all(ord(char) < 128 for char in value)
    for size in range(base_size - 1, 10, -1):
        candidate = editorial_font(size, font.get_italic()) if is_editorial else ui_font(size, font.get_bold(), font.get_italic())
        if rendered_text(value, candidate).get_width() <= max_width:
            return candidate
    return editorial_font(11, font.get_italic()) if is_editorial else ui_font(11, font.get_bold(), font.get_italic())


def fitted(surface, value, font, x, y, max_width, color=WHITE):
    font = fitting_font(value, font, max_width)
    while value and rendered_text(value, font, color).get_width() > max_width:
        value = value[:-2] + "…" if len(value) > 2 else "…"
        if value == "…" and font.size(value)[0] > max_width:
            return
    text(surface, value, font, x, y, color)


def fitted_centered(surface, value, font, x, y, max_width, color=WHITE, alpha=255):
    image = rendered_text(value, fitting_font(value, font, max_width), color)
    if image.get_width() > max_width:
        image = pygame.transform.smoothscale(image, (max_width, max(1, round(image.get_height() * max_width / image.get_width()))))
    if alpha != 255:
        image = image.copy()
        image.set_alpha(alpha)
    surface.blit(image, image.get_rect(center=(x, y)))


def draw_song_select(surface, fonts, record: SongRecord, speed: float, difficulty_index: int, songs, song_index: int, visual_index: float | None = None, note_count: int = 0, difficulty_window: float = 0.0):
    draw_background(surface)
    draw_top_nav(surface, fonts, "songs")
    song = songs[song_index]
    accent = DIFFICULTY_COLORS.get(song[7][difficulty_index], (120, 145, 180))
    draw_box(surface, pygame.Rect(27, 88, 414, 560), (20, 26, 34), 13, LINE)
    draw_art(surface, pygame.Rect(45, 106, 378, 352), accent=accent, image_path=song[5])
    text(surface, "NOW SELECTED", ui_font(12, True), 46, 476, BLUE)
    fitted(surface, song[0], ui_font(36, True), 46, 496, 375)
    fitted(surface, song[1], ui_font(19), 48, 541, 370, MUTED)
    pygame.draw.line(surface, LINE, (46, 579), (422, 579), 1)
    for x, label, value, width in ((47, "BEST SCORE", f"{record.score:07,}", 128), (187, "ACCURACY", f"{record.accuracy:.2f}%", 125), (321, "SPEED", f"{speed:.1f}", 90)):
        text(surface, label, ui_font(12, True), x, 591, MUTED)
        fitted(surface, value, ui_font(21, True), x, 610, width)
    text(surface, "LIBRARY", ui_font(13, True), 480, 89, BLUE)
    text(surface, "곡 선택", ui_font(29, True), 480, 108)
    text(surface, f"{len(songs):02} TRACKS   /   4 KEY", ui_font(13, True), 1087, 115, MUTED)
    pygame.draw.line(surface, LINE, (480, 147), (1243, 147), 1)

    visual = float(song_index) if visual_index is None else visual_index

    def row_y(relative):
        if relative < -1:
            return 163 + (relative + 1) * 102
        if relative < 0:
            return 163 + (relative + 1) * 104
        if relative < 1:
            return 267 + relative * 186
        return 453 + (relative - 1) * 102

    from_index = int(visual // 1)
    cards = [(logical, logical - visual) for logical in range(from_index - 2, from_index + 5)]
    cards.sort(key=lambda item: abs(item[1]), reverse=True)
    previous_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(475, 155, 770, 493))
    for logical, relative in cards:
        focus = max(0.0, 1.0 - abs(relative))
        y = round(row_y(relative))
        height = round(91 + 83 * focus)
        if y + height < 155 or y > 648:
            continue
        x = round(502 - 22 * focus)
        width = round(740 + 22 * focus)
        rect = pygame.Rect(x, y, width, height)
        border = tuple(round(LINE[channel] * (1 - focus) + BLUE[channel] * focus) for channel in range(3))
        draw_box(surface, rect, PANEL_DIM if focus > .5 else PANEL, 12, border)
        if focus > .2:
            pygame.draw.rect(surface, border, (rect.x, y + 18, 5, max(1, rect.h - 36)), border_radius=2)
        thumb_size = round(67 + 71 * focus)
        thumb = pygame.Rect(x + 17, y + round(12 + 5 * focus), thumb_size, thumb_size)
        card_index = logical % len(songs)
        draw_art(surface, thumb, focus > .7, accent, songs[card_index][5])
        label_x = thumb.right + 22
        title_size = round(20 + 9 * focus)
        fitted(surface, songs[card_index][0], ui_font(title_size, focus > .65), label_x, y + round(19 - focus), rect.right - label_x - 22, WHITE if focus > .6 else MUTED)
        fitted(surface, songs[card_index][1], ui_font(round(14 + 4 * focus)), label_x, y + round(50 + 8 * focus), rect.right - label_x - 22, MUTED)
        if focus > .88 and card_index == song_index:
            text(surface, f"BEST  {record.score:07,}", ui_font(14, True), label_x, y + 90)
            text(surface, "RANK  S" if record.accuracy >= 95 else "RANK  --", ui_font(14, True), label_x + 177, y + 90, MUTED)
            text(surface, f"ACC  {record.accuracy:.2f}%", ui_font(14, True), label_x + 280, y + 90, MUTED)
            text(surface, f"{note_count:,} NOTES", ui_font(12, True), rect.right - 104, y + 92, MUTED)
            button_clip = surface.get_clip().clip(pygame.Rect(label_x, y + 125, 424, 34))
            surface.set_clip(button_clip)
            for diff_index, diff_name in enumerate(songs[song_index][7]):
                diff_color = DIFFICULTY_COLORS.get(diff_name, (120, 145, 180))
                button = pygame.Rect(round(label_x + (diff_index - difficulty_window) * 106), y + 125, 100, 34)
                if button.right < label_x or button.left > label_x + 424:
                    continue
                draw_box(surface, button, diff_color if diff_index == difficulty_index else (20, 26, 34), 5, diff_color)
                fitted_centered(surface, diff_name, ui_font(15, True), *button.center, 92, WHITE if diff_index == difficulty_index else diff_color)
            surface.set_clip(previous_clip.clip(pygame.Rect(475, 155, 770, 493)))
            remaining = max(0, len(songs[song_index][7]) - 4 - round(difficulty_window))
            if remaining:
                badge = pygame.Rect(label_x + 437, y + 125, 73, 34)
                draw_box(surface, badge, (30, 39, 51), 5, (100, 116, 134))
                fitted_centered(surface, f"+{remaining}  ›", ui_font(16, True), *badge.center, 65)
            if difficulty_window > .01:
                fitted_centered(surface, "‹", ui_font(22, True), label_x - 12, y + 142, 20, MUTED)
    surface.set_clip(previous_clip)

    pygame.draw.rect(surface, (15, 20, 27), (0, 668, SCREEN_WIDTH, 52))
    pygame.draw.line(surface, LINE, (0, 668), (SCREEN_WIDTH, 668), 1)
    text(surface, "ENTER  연주 시작   L/R SHIFT 또는 SHIFT+←→  필터", ui_font(12, True), 37, 687)
    text(surface, "↑ ↓  곡 선택       ← →  난이도", ui_font(15), 872, 686, MUTED)


def draw_song_select_v2(surface, fonts, record: SongRecord, speed: float, difficulty_index: int, songs, song_index: int, visual_index: float, note_count: int, difficulty_window: float, filter_name: str = "ALL", favorites: set[str] | None = None, reverse_sort: bool = False, filter_position: float = 0.0, reorder_from=None, reorder_progress: float = 1.0, reorder_old_center: float = 0.0, chart_features=(0, 0)) -> None:
    stable = abs(visual_index - round(visual_index)) < .0005 and abs(difficulty_window - round(difficulty_window)) < .0005 and abs(filter_position - round(filter_position)) < .0005 and reorder_progress >= 1.0
    args = (fonts, record, speed, difficulty_index, songs, song_index, visual_index, note_count, difficulty_window, filter_name, favorites, reverse_sort, filter_position, reorder_from, reorder_progress, reorder_old_center, chart_features)
    if not stable:
        _draw_song_select_v2(surface, *args)
        return
    key = (song_index, round(visual_index), difficulty_index, round(difficulty_window), speed, record.score, record.accuracy, note_count, chart_features, filter_name, tuple(sorted(favorites or ())), reverse_sort, round(filter_position))
    if key not in _song_frame_cache:
        _song_frame_cache.clear()
        frame = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        _draw_song_select_v2(frame, *args)
        _song_frame_cache[key] = frame
    surface.blit(_song_frame_cache[key], (0, 0))


def song_list_rows(songs, visual_index, reorder_from=None, reorder_progress=1.0, reorder_old_center=0.0):
    if not reorder_from or reorder_progress >= 1.0:
        base = round(visual_index)
        return [(logical - visual_index, songs[logical % len(songs)]) for logical in range(base - 5, base + 6)]
    ease = reorder_progress * reorder_progress * (3 - 2 * reorder_progress)
    def near(index, center, count): return index + round((center - index) / count) * count - center
    old_positions = {f"{item[0]}\u241f{item[1]}": (near(i, reorder_old_center, len(reorder_from)), item) for i, item in enumerate(reorder_from) if abs(near(i, reorder_old_center, len(reorder_from))) < 5}
    new_positions = {f"{item[0]}\u241f{item[1]}": (near(i, visual_index, len(songs)), item) for i, item in enumerate(songs) if abs(near(i, visual_index, len(songs))) < 5}
    rows = []
    for key in old_positions.keys() | new_positions.keys():
        old = old_positions.get(key); new = new_positions.get(key)
        start = old[0] if old else new[0] + 1.5
        end = new[0] if new else old[0] - 1.5
        rows.append((start + (end - start) * ease, (new or old)[1]))
    return sorted(rows, key=lambda row: row[0])


def _draw_song_select_editorial(surface, record, speed, difficulty_index, songs, song_index, visual_index, note_count, difficulty_window, filter_name, favorites, reverse_sort, filter_position, reorder_from, reorder_progress, reorder_old_center, chart_features):
    """The approved album-detail-left / animated-library-right layout."""
    draw_background(surface)
    ink = (244, 239, 227)
    rule = (149, 148, 142)
    pygame.draw.line(surface, rule, (18, 52), (1262, 52), 1)
    text(surface, GAME_TITLE, editorial_font(31), 34, 8, ink)
    pygame.draw.line(surface, LINE, (207, 12), (207, 54), 1)
    text(surface, "곡 선택", ui_font(18), 232, 20, ink)
    for index, label in enumerate(("설정", "업데이트", "도움말")):
        x = 740 + index * 160
        fitted_centered(surface, label, ui_font(17), x + 61, 34, 120, ink)
        if index < 2:
            pygame.draw.line(surface, LINE, (x + 142, 16), (x + 142, 52), 1)
    filters = (("ALL", "전체"), ("FAVORITE", "즐겨찾기"), ("RECENT", "최근"), ("DIFFICULTY", "난이도"), ("RANK", "랭크"))
    old_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(39, 88, 409, 39))
    for index, (key, label) in enumerate(filters):
        relative = index - filter_position
        while relative < -1: relative += len(filters)
        while relative > 3: relative -= len(filters)
        x = round(88 + relative * 142)
        active = key == filter_name
        draw_box(surface, pygame.Rect(x, 91, 134, 35), BLUE if active else PANEL, 2, None if active else LINE)
        fitted_centered(surface, label, ui_font(14, active), x + 67, 108, 126, BLACK if active else MUTED)
    surface.set_clip(old_clip)
    draw_box(surface, pygame.Rect(1116, 97, 77, 35), PANEL, 2, BLUE if reverse_sort else LINE)
    fitted_centered(surface, "Z→A" if reverse_sort else "A→Z", ui_font(14, True), 1154, 114, 70, ink)
    selected = songs[song_index % len(songs)]
    selected_key = f"{selected[0]}\u241f{selected[1]}".casefold()
    starred = favorites is not None and selected_key in favorites
    fitted_centered(surface, "★" if starred else "☆", ui_font(30), 1220, 114, 42, (230, 193, 106) if starred else MUTED)
    pygame.draw.line(surface, rule, (28, 137), (647, 137), 1)
    pygame.draw.line(surface, LINE, (661, 143), (661, 656), 1)
    draw_art(surface, pygame.Rect(37, 152, 280, 280), image_path=selected[5])
    fitted(surface, selected[0], editorial_font(33), 338, 178, 300, ink)
    artist = selected[11][difficulty_index] if len(selected) > 11 and difficulty_index < len(selected[11]) else selected[1]
    fitted(surface, artist, editorial_font(21), 340, 234, 296, ink)
    info = selected[9][difficulty_index] if len(selected) > 9 and difficulty_index < len(selected[9]) else 0
    text(surface, f"전체 노트  {note_count:,}", ui_font(13), 340, 292, MUTED)
    holds, _ = chart_features
    fitted(surface, f"일반 {max(0, note_count - holds):,}  홀드 {holds:,}", ui_font(12), 340, 316, 128, ink)
    selected_audio = selected[6][difficulty_index] if difficulty_index < len(selected[6]) else selected[2]
    text(surface, f"길이  {format_duration(audio_duration(selected_audio))}", ui_font(13), 507, 292, MUTED)
    pygame.draw.line(surface, rule, (339, 280), (635, 280), 1)
    pygame.draw.line(surface, rule, (339, 342), (635, 342), 1)
    pygame.draw.line(surface, LINE, (473, 294), (473, 322), 1)
    text(surface, f"노트 속도  {speed:.1f}", ui_font(13), 340, 356, MUTED)
    pygame.draw.line(surface, LINE, (37, 447), (635, 447), 1)
    text(surface, "난이도  /  4 KEY", ui_font(13), 39, 455, MUTED)
    difficulty_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(37, 482, 550, 72))
    for index, label in enumerate(selected[7]):
        x = round(40 + (index - difficulty_window) * 137)
        if x < -100 or x > 589: continue
        active = index == difficulty_index
        draw_box(surface, pygame.Rect(x, 483, 128, 68), BLUE if active else PANEL, 2, None if active else LINE)
        fitted_centered(surface, label, editorial_font(13), x + 64, 500, 116, BLACK if active else ink)
        level = selected[9][index] if len(selected) > 9 else 0
        fitted_centered(surface, str(level) if level else "4K", editorial_font(25), x + 64, 536, 112, BLACK if active else ink)
    surface.set_clip(difficulty_clip)
    remaining = max(0, len(selected[7]) - 4 - round(difficulty_window))
    if remaining:
        draw_box(surface, pygame.Rect(591, 495, 46, 40), PANEL_DIM, 2, LINE)
        fitted_centered(surface, f"+{remaining}", ui_font(16), 614, 515, 42, ink)
    if difficulty_window > .01: text(surface, "‹", ui_font(23), 23, 501, MUTED)
    pygame.draw.rect(surface, LINE, (37, 568, 600, 69), 1)
    pygame.draw.line(surface, LINE, (242, 580), (242, 626), 1)
    pygame.draw.line(surface, LINE, (369, 580), (369, 626), 1)
    for x, label, value, width in ((42, "최고 점수", f"{record.score:07,}", 180), (260, "등급", rank_for_accuracy(record.accuracy, record.score > 0), 75), (385, "정확도", f"{record.accuracy:.2f}%", 220)):
        text(surface, label, ui_font(12), x, 581, MUTED)
        fitted(surface, value, editorial_font(29), x, 597, width, ink)
    draw_box(surface, pygame.Rect(37, 645, 600, 54), BLUE, 2)
    smooth_polygon(surface, BLACK, ((281, 661), (281, 683), (298, 672)))
    centered(surface, "게임 시작", ui_font(22), 360, 672, BLACK)
    pygame.draw.line(surface, LINE, (674, 143), (1248, 143), 1)
    old_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(675, 150, 573, 548))
    rows = song_list_rows(songs, visual_index, reorder_from, reorder_progress, reorder_old_center)
    for relative, item in sorted(rows, key=lambda row: row[0]):
        y = round(384 + relative * 74)
        if y < 70 or y > 700: continue
        active = abs(relative) < .48
        rect = pygame.Rect(680, y, 554, 68)
        draw_box(surface, rect, BLUE if active else PANEL, 2, BLUE if active else LINE)
        if active:
            smooth_polygon(surface, BLUE, ((667, y + 26), (676, y + 34), (667, y + 42)))
        pygame.draw.line(surface, rule if not active else (216, 234, 238), (680, y + 67), (1234, y + 67), 1)
        draw_art(surface, pygame.Rect(688, y + 7, 54, 54), active, image_path=item[5])
        # Reserve the rank/difficulty column even for unusually long credits.
        fitted(surface, item[0], editorial_font(19), 755, y + 7, 265, BLACK if active else ink)
        fitted(surface, item[1], editorial_font(14), 756, y + 37, 260, (45, 50, 52) if active else MUTED)
        short = {"EASY":"EZ", "NORMAL":"NM", "HARD":"HD", "EXTREME":"EX", "HYPER":"HY", "EXPERT":"EP"}
        for ix, label in enumerate(item[7][:4]):
            fitted_centered(surface, short.get(label, label[:2]), editorial_font(12), 1052 + ix * 43, y + 35, 39, BLACK if active else MUTED)
    surface.set_clip(old_clip)
    pygame.draw.line(surface, LINE, (28, 707), (1250, 707), 1)


def _draw_song_select_v2(surface, fonts, record: SongRecord, speed: float, difficulty_index: int, songs, song_index: int, visual_index: float, note_count: int, difficulty_window: float, filter_name: str = "ALL", favorites: set[str] | None = None, reverse_sort: bool = False, filter_position: float = 0.0, reorder_from=None, reorder_progress: float = 1.0, reorder_old_center: float = 0.0, chart_features=(0, 0)) -> None:
    _draw_song_select_editorial(surface, record, speed, difficulty_index, songs, song_index, visual_index, note_count, difficulty_window, filter_name, favorites, reverse_sort, filter_position, reorder_from, reorder_progress, reorder_old_center, chart_features)
    return
    draw_background(surface)
    pygame.draw.line(surface, LINE, (30, 69), (1250, 69), 1)
    text(surface, GAME_TITLE, ui_font(28, False, True), 36, 12, (244, 239, 227))
    pygame.draw.line(surface, LINE, (205, 15), (205, 55), 1)
    text(surface, "SONG SELECTION", ui_font(21), 232, 22, (244, 239, 227))
    for index, (icon, label) in enumerate((("●", "SETTINGS"), ("▥", "RECORDS"), ("ⓘ", "HELP"))):
        x = 806 + index * 154
        if index == 1:
            for bar, height in enumerate((12, 24, 17)):
                pygame.draw.rect(surface, WHITE, (x + bar * 8, 45 - height, 5, height))
        elif index == 0:
            pygame.draw.circle(surface, WHITE, (x + 12, 32), 12, 4)
            pygame.draw.circle(surface, (19, 24, 33), (x + 12, 32), 4)
        else:
            text(surface, icon, ui_font(27, True), x, 15)
        text(surface, label, ui_font(17, True), x + 39, 24)
        if index < 2: pygame.draw.line(surface, LINE, (x + 142, 18), (x + 142, 51), 1)
    pygame.draw.line(surface, LINE, (0, 70), (SCREEN_WIDTH, 70), 1)
    filters = (("ALL", "전체"), ("FAVORITE", "즐겨찾기"), ("RECENT", "최근"), ("DIFFICULTY", "난이도"), ("RANK", "랭크"))
    old_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(17, 89, 430, 39))
    for index, (filter_key, label) in enumerate(filters):
        relative = index - filter_position
        while relative < -1:
            relative += len(filters)
        while relative > 3:
            relative -= len(filters)
        x = round(88 + relative * 142)
        active = filter_key == filter_name
        faded = relative > 1
        draw_box(surface, pygame.Rect(x, 91, 134, 35), BLUE if active and not faded else PANEL, 2, LINE if not active else None)
        fitted_centered(surface, label, ui_font(13, True), x + 67, 108, 124, (117, 134, 151) if faded else BLACK if active else WHITE)
    surface.set_clip(old_clip)
    left_fade = pygame.Surface((72, 39), pygame.SRCALPHA)
    for offset in range(72):
        pygame.draw.line(left_fade, (12, 16, 22, round(220 * (71 - offset) / 71)), (offset, 0), (offset, 39))
    surface.blit(left_fade, (16, 89))
    right_fade = pygame.Surface((72, 39), pygame.SRCALPHA)
    for offset in range(72):
        pygame.draw.line(right_fade, (12, 16, 22, round(220 * offset / 71)), (offset, 0), (offset, 39))
    surface.blit(right_fade, (372, 89))
    draw_box(surface, pygame.Rect(521, 90, 225, 35), (19, 25, 34), 9, LINE)
    pygame.draw.circle(surface, WHITE, (542, 106), 8, 2)
    pygame.draw.line(surface, WHITE, (548, 112), (555, 119), 2)
    text(surface, "곡 선택  ↑ ↓", ui_font(13), 568, 99, MUTED)
    list_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(17, 143, 731, 577))
    base = int(visual_index)
    if reorder_from and reorder_progress < 1.0:
        # Only cards already visible, or about to become visible, participate.
        # This avoids dragging off-screen songs through the whole list.
        def nearest_relative(index, center, length):
            near = index + round((center - index) / length) * length
            return near - center

        motion = reorder_progress * reorder_progress * (3 - 2 * reorder_progress)
        old_visible = {}
        for index, item in enumerate(reorder_from):
            relative = nearest_relative(index, reorder_old_center, len(reorder_from))
            if abs(relative) <= 5.8:
                old_visible[f"{item[0]}\u241f{item[1]}"] = (relative, item)
        new_visible = {}
        for index, item in enumerate(songs):
            relative = nearest_relative(index, visual_index, len(songs))
            if abs(relative) <= 5.8:
                new_visible[f"{item[0]}\u241f{item[1]}"] = (relative, item)
        rows = []
        for song_key in old_visible.keys() | new_visible.keys():
            old = old_visible.get(song_key)
            new = new_visible.get(song_key)
            item = new[1] if new else old[1]
            if old is None:
                end = new[0]
                start = end + (1.35 if end < 0 else -1.35)
            elif new is None:
                start = old[0]
                end = start + (1.35 if start < 0 else -1.35)
            else:
                start, end = old[0], new[0]
            relative = start * (1 - motion) + end * motion
            if -6.2 <= relative <= 6.2:
                rows.append((relative, item, False))
        rows.sort(key=lambda row: row[0])
    else:
        rows = [(logical - visual_index, songs[logical % len(songs)], True) for logical in range(base - 6, base + 8)]
    for relative, item, show_rank in rows:
        y = round(347 + relative * 66)
        if y < 77 or y > 723:
            continue
        focus = max(0.0, 1.0 - abs(relative))
        selected = focus > .5
        rect = pygame.Rect(round(34 - focus * 12), y, round(698 + focus * 24), 61)
        background = tuple(round(PANEL[channel] * (1 - focus) + (57, 64, 65)[channel] * focus) for channel in range(3))
        border = BLUE if focus > .45 else LINE
        draw_box(surface, rect, background, 2, border)
        if focus > .04:
            pygame.draw.rect(surface, BLUE, (rect.x - 4, y, max(1, round(4 * focus)), 61))
            if selected:
                pygame.draw.rect(surface, BLUE, rect, 1)
        draw_art(surface, pygame.Rect(rect.x + 20, y + 6, 49, 49), selected, image_path=item[5])
        fitted(surface, item[0], ui_font(20, selected), rect.x + 87, y + 6, 278)
        fitted(surface, item[1], ui_font(14), rect.x + 88, y + 35, 277, MUTED)
        for offset, label in enumerate(item[7][:4]):
            x = 405 + offset * 67
            draw_box(surface, pygame.Rect(x, y + 20, 59, 24), PANEL, 2, LINE)
            short = {"EASY": "EZ", "NORMAL": "NM", "HARD": "HD", "EXTREME": "EX", "HYPER": "HY", "EXPERT": "EP"}.get(label, label[:2])
            fitted_centered(surface, short, ui_font(12, True), x + 29, y + 32, 53, MUTED)
        if show_rank and selected and record.score:
            text(surface, rank_for_accuracy(record.accuracy), ui_font(20, True), 681, y + 17, (226, 190, 105))
    surface.set_clip(list_clip)
    # The detail panel follows the list's animated position rather than jumping
    # to the new target in the frame where the key is pressed.
    selected_song = songs[round(visual_index) % len(songs)]
    pygame.draw.line(surface, LINE, (769, 71), (769, 720), 1)
    draw_box(surface, pygame.Rect(780, 85, 487, 620), PANEL, 2, LINE)
    draw_art(surface, pygame.Rect(806, 144, 190, 190), image_path=selected_song[5])
    selected_key = f"{selected_song[0]}\u241f{selected_song[1]}".casefold()
    starred = favorites is not None and selected_key in favorites
    draw_box(surface, pygame.Rect(1116, 97, 77, 35), PANEL, 2, BLUE if reverse_sort else LINE)
    fitted_centered(surface, "Z→A" if reverse_sort else "A→Z", ui_font(14, True), 1154, 114, 67, BLUE if reverse_sort else WHITE)
    fitted_centered(surface, "★" if starred else "☆", ui_font(33, True), 1220, 116, 38, (230, 193, 106) if starred else MUTED)
    fitted(surface, selected_song[0], ui_font(28, True), 1013, 181, 236)
    fitted(surface, selected_song[1], ui_font(19), 1015, 237, 230, MUTED)
    text(surface, f"{note_count:,} NOTES", ui_font(14), 1016, 290, MUTED)
    pygame.draw.line(surface, LINE, (805, 366), (1248, 366), 1)
    for x, label, value, color, width in ((816, "BEST SCORE", f"{record.score:07,}", WHITE, 158), (1000, "BEST RANK", rank_for_accuracy(record.accuracy, record.score > 0), (226, 190, 105), 75), (1110, "ACCURACY", f"{record.accuracy:.2f}%", WHITE, 140)):
        text(surface, label, ui_font(13), x, 384, WHITE)
        fitted(surface, value, ui_font(31, True), x, 409, width, color)
    pygame.draw.line(surface, LINE, (805, 470), (1248, 470), 1)
    text(surface, f"NOTE SPEED  {speed:.1f}", ui_font(13, True), 813, 474, MUTED)
    previous_clip = surface.get_clip()
    surface.set_clip(pygame.Rect(804, 499, 376, 72))
    for index, label in enumerate(selected_song[7]):
        x = round(806 + (index - difficulty_window) * 94)
        if x < 710 or x > 1180:
            continue
        rect = pygame.Rect(x, 500, 86, 70)
        draw_box(surface, rect, BLUE if index == difficulty_index else PANEL, 2, BLUE if index == difficulty_index else LINE)
        fitted_centered(surface, label, ui_font(12, True), rect.centerx, rect.y + 16, 82, BLACK if index == difficulty_index else WHITE)
        level = selected_song[9][index] if len(selected_song) > 9 else 0
        fitted_centered(surface, f"LV. {level}" if level else "4K", ui_font(16, True), rect.centerx, rect.y + 51, 78, BLACK if index == difficulty_index else WHITE)
    surface.set_clip(previous_clip)
    remaining = max(0, len(selected_song[7]) - 4 - round(difficulty_window))
    if remaining:
        draw_box(surface, pygame.Rect(1193, 515, 53, 40), (35, 44, 57), 7, LINE)
        fitted_centered(surface, f"+{remaining}", ui_font(19, True), 1219, 535, 48)
    if difficulty_window > .01:
        text(surface, "‹", ui_font(22, True), 791, 520, MUTED)
    draw_box(surface, pygame.Rect(798, 609, 452, 65), BLUE, 2)
    centered(surface, "▶  PLAY", ui_font(34, True), 1018, 641, BLACK)


SETTING_CATEGORIES = ("인게임", "노트", "키 설정", "소리", "화면")
SETTING_GROUPS = {
    "인게임": ("note_speed", "judgement_line", "judgement_offset"),
    "노트": ("preview_note", "tap_note_style", "hold_note_style", "circle_size", "bar_thickness"),
    "키 설정": ("key_bindings",),
    "소리": ("music_volume", "preview_volume", "sfx_volume"),
    "화면": ("background_brightness",),
}
SETTING_INFO = {
    "note_speed": ("노트 속도", lambda s: f"{s.note_speed:.1f}"),
    "judgement_offset": ("판정 오프셋", lambda s: f"{s.judgement_offset:+d} ms"),
    "circle_size": ("원형 노트", lambda s: f"크기 {s.circle_size}%"),
    "bar_thickness": ("바 노트", lambda s: f"두께 {s.bar_thickness}%"),
    "preview_note": ("프리뷰 노트", lambda s: "원형" if s.preview_note == "circle" else "바"),
    "tap_note_style": ("일반 노트", lambda s: "원형" if s.tap_note_style == "circle" else "바"),
    "hold_note_style": ("롱노트", lambda s: {"same": "일반 노트와 동일", "circle": "원형", "bar": "바"}[s.hold_note_style]),
    "judgement_line": ("판정선 위치", lambda s: f"{s.judgement_line}%"),
    "music_volume": ("음악 볼륨", lambda s: f"{s.music_volume}%"),
    "preview_volume": ("미리듣기 볼륨", lambda s: f"{s.preview_volume}%"),
    "sfx_volume": ("효과음 볼륨", lambda s: f"{s.sfx_volume}%"),
    "background_brightness": ("배경 밝기", lambda s: f"{s.background_brightness}%"),
    "key_bindings": ("키 설정", lambda s: "  ·  ".join(key.upper() for key in s.key_bindings)),
}
SETTING_HINTS = {
    "note_speed": "0.1 단위 · 최대 40.0",
    "preview_note": "오른쪽 화면에 한 종류만 표시",
    "tap_note_style": "인게임 일반 노트 모양",
    "hold_note_style": "롱노트 머리와 끝의 모양",
    "circle_size": "원형 노트 지름",
    "bar_thickness": "바 노트 세로 두께",
    "judgement_line": "노트가 닿는 위치",
    "judgement_offset": "입력 판정 시점 보정",
    "music_volume": "인게임 음악 음량",
    "preview_volume": "타이틀 및 곡 선택 미리듣기 음량",
    "sfx_volume": "키 입력 효과음 음량",
    "background_brightness": "배경 사진과 영상의 밝기",
    "key_bindings": "클릭 후 네 키를 차례대로 입력 · 중복/시스템 키 사용 불가",
}
SETTING_DESCRIPTIONS = {
    "인게임": ("인게임", "플레이 중 판정과 속도를 조절합니다."),
    "노트": ("노트", "플레이 중 보이는 노트와 판정 위치를 조절합니다."),
    "키 설정": ("키 설정", "네 레인에 사용할 키를 설정합니다."),
    "소리": ("소리", "음악과 효과음의 크기를 조절합니다."),
    "화면": ("화면", "배경 밝기를 조절합니다."),
}


def draw_live_preview(surface, fonts, settings: GameSettings, preview_time: int):
    # This is the same 360 × 720 playfield and the same note renderer as gameplay.
    playfield = pygame.Rect(882, 0, 360, 720)
    pygame.draw.rect(surface, BLACK, playfield)
    pygame.draw.line(surface, (113, 128, 145), playfield.topleft, playfield.bottomleft, 2)
    pygame.draw.line(surface, (113, 128, 145), playfield.topright, playfield.bottomright, 2)
    pygame.draw.rect(surface, (16, 21, 28), (1244, 0, 36, 720))
    text(surface, "1:1", ui_font(11, True), 1249, 91, BLUE)
    rail_label = pygame.transform.rotate(rendered_text("LIVE PREVIEW", ui_font(11, True), MUTED), -90)
    surface.blit(rail_label, rail_label.get_rect(center=(1262, 203)))
    judge_y = int(SCREEN_HEIGHT * settings.judgement_line / 100)
    approach = 2200 * 3 / max(.5, settings.note_speed)
    previous_clip = surface.get_clip()
    surface.set_clip(playfield)
    for beat in range(12):
        delta = (beat * 410 - preview_time % 4920) % 4920
        note = FallingNote(round(delta), beat % 4, settings.preview_note == "bar")
        note.draw(surface, 0, approach, judge_y, settings.circle_size / 100, settings.bar_thickness / 100, playfield.left)
    draw_judgement_targets(surface, judge_y, settings.preview_note == "bar", settings.circle_size / 100, settings.bar_thickness / 100, playfield.left)
    surface.set_clip(previous_clip)
    centered(surface, "PERFECT", editorial_font(25), playfield.centerx, 335, (171, 208, 159))
    centered(surface, "42", editorial_font(25), playfield.centerx, 375)
    for lane, label in enumerate(settings.key_bindings):
        fitted_centered(surface, label.upper(), fonts["menu"], playfield.left + lane * LANE_WIDTH + LANE_WIDTH / 2, 700, LANE_WIDTH - 10)


def draw_play_preview(surface, fonts, settings: GameSettings, song, difficulty: str, selected: int, preview_time: int, modes=None, page: int = 0, binding_lane: int | None = None, binding_error: str = "", difficulty_index: int = 0):
    """Pre-play confirmation with the live lane at its gameplay size."""
    if modes is not None:
        draw_modes_preview(surface, fonts, settings, song, difficulty, selected, preview_time, modes, page, binding_lane, binding_error, difficulty_index=difficulty_index)
        return
    draw_background(surface)
    pygame.draw.rect(surface, (13, 18, 25), (0, 0, 850, SCREEN_HEIGHT))
    pygame.draw.line(surface, LINE, (0, 74), (850, 74), 1)
    text(surface, "／", ui_font(32, True), 38, 93, BLUE)
    text(surface, "연주 준비", ui_font(32, True), 82, 107)
    text(surface, "PLAY PREVIEW", ui_font(13, True), 84, 143, BLUE)
    draw_art(surface, pygame.Rect(84, 183, 180, 180), True, image_path=song[5])
    fitted(surface, song[0], ui_font(29, True), 292, 204, 500)
    fitted(surface, song[1], ui_font(18), 294, 251, 480, MUTED)
    draw_box(surface, pygame.Rect(294, 294, 142, 37), PANEL, 2, BLUE)
    fitted_centered(surface, f"{difficulty} · 4K", ui_font(15, True), 365, 312, 130)
    text(surface, "플레이 설정", ui_font(16, True), 84, 413, WHITE)
    controls = (("노트 속도", f"{settings.note_speed:.1f}", "1 / 2 키 또는 ◀ ▶"), ("노트 모양", "BAR" if settings.tap_note_style == "bar" else "CIRCLE", "◀ ▶ 로 변경"))
    for index, (label, value, hint) in enumerate(controls):
        y = 446 + index * 77
        active = index == selected
        draw_box(surface, pygame.Rect(84, y, 650, 62), PANEL_DIM if active else PANEL, 2, BLUE if active else LINE)
        text(surface, label, ui_font(18, True), 106, y + 11)
        text(surface, hint, ui_font(12), 106, y + 36, MUTED)
        centered(surface, "‹", ui_font(24), 604, y + 30, MUTED)
        fitted_centered(surface, value, ui_font(20, True), 656, y + 29, 88, BLUE if active else WHITE)
        centered(surface, "›", ui_font(24), 710, y + 30, MUTED)
    draw_live_preview(surface, fonts, settings, preview_time)
    draw_box(surface, pygame.Rect(84, 606, 650, 48), BLUE, 2)
    centered(surface, "ENTER  연주 시작", ui_font(21, True), 409, 630, BLACK)
    pygame.draw.rect(surface, (13, 18, 25), (0, 668, 850, 52))
    pygame.draw.line(surface, LINE, (0, 668), (850, 668), 1)
    text(surface, "ENTER  연주 시작", ui_font(17, True), 38, 685, WHITE)
    text(surface, "↑ ↓  항목 선택     ESC  곡 선택", ui_font(14), 277, 686, MUTED)


def draw_modes_preview(surface, fonts, settings, song, difficulty, selected, preview_time, modes, page=0, binding_lane=None, binding_error="", artist=None, difficulty_index=0):
    from . import gallery
    gallery.draw_space(surface)
    # These panels and rules are rendered UI, not a baked screenshot. Keep
    # their bounds independent of the interactive controls below.
    pygame.draw.rect(surface, (23, 30, 56), (20, 20, 817, 174), border_radius=5)
    pygame.draw.line(surface, (103, 121, 174), (20, 20), (837, 20), 1)
    pygame.draw.rect(surface, (151, 173, 237), (20, 35, 3, 145))
    pygame.draw.rect(surface, (8, 17, 28), (36, 30, 158, 158), border_radius=3)
    surface.blit(gallery.jacket(song[5], 146, 146), (42, 36))
    pygame.draw.rect(surface, (97, 125, 147), (41, 35, 148, 148), 1)
    gallery.label(surface, "PLAY SETUP  /  시작 준비", 214, 34, 580, 14, gallery.ACCENT)
    gallery.label(surface, song[0], 212, 61, 618, 36, bold=True)
    gallery.label(surface, artist or song[1], 214, 122, 600, 18)
    pygame.draw.rect(surface, (50, 58, 98), (214, 150, 128, 27), border_radius=3)
    fitted_centered(surface, difficulty, ui_font(13, True), 278, 163, 118, gallery.ACCENT)
    gallery.label(surface, "4 KEY", 356, 154, 90, 13, gallery.QUIET)
    pygame.draw.line(surface, (46, 66, 83), (20, 241), (837, 241), 1)
    for i,name in enumerate(("난이도","설정","모드","키 설정")):
        rect = gallery.preview_tab(i)
        if page == i:
            pygame.draw.rect(surface, (47, 56, 100), rect, border_radius=3)
        gallery.middle(surface,name,rect,16,gallery.PAPER if page == i else gallery.QUIET, page == i)
        if i == page: pygame.draw.line(surface,gallery.ACCENT,rect.bottomleft,rect.bottomright,2)
    pages = (
        (),
        (("노트 속도", f"{settings.note_speed:.1f}", "0.1 단위 · 1 / 2"),
         ("일반 노트", "원형" if settings.tap_note_style == "circle" else "바", "원형 / 바"),
         ("롱노트", {"same": "일반 노트와 동일", "circle": "원형", "bar": "바"}[settings.hold_note_style], "머리·끝·몸통 모양 유지")),
        (("자동 플레이", "켜짐" if modes.auto else "꺼짐", "연습용 · 기록 미저장"),
         ("완벽주의자", "켜짐" if modes.perfect_only else "꺼짐", "X / ± PERFECT 외 실패"),
         ("노미스", "켜짐" if modes.no_miss else "꺼짐", "MISS 발생 시 실패"),
         ("픽셀", "켜짐" if modes.pixel else "꺼짐", "콤보가 이어질수록 화면이 픽셀화"),
         ("판정", {"EASY": "EASY", "NORMAL": "NORMAL", "HARD": "HARD"}[modes.judgment], "EASY / NORMAL / HARD"),
         ("노트 배치", {"NORMAL": "기본", "RANDOM": "랜덤", "MAX RANDOM": "맥스 랜덤"}[modes.arrangement], "기본 / 랜덤 / 맥스 랜덤")),
        tuple((f"{i + 1}번 레인", key.upper(), "아무 키나 입력 · 중복 불가") for i, key in enumerate(settings.key_bindings)),
    )
    rows = pages[page]
    if page == 0:
        text(surface, "난이도 선택", ui_font(19, True), 42, 247, WHITE)
        fitted(surface, f"{len(song[3])}개 채보", ui_font(12), 690, 253, 100, MUTED)
        choices = gallery.preview_difficulties(difficulty_index, len(song[3]))
        tier_background = {"EASY": (42, 79, 87), "NORMAL": (49, 66, 116),
                           "HARD": (109, 66, 84), "MASTER": (91, 65, 126)}
        for index, rect in choices:
            active = index == difficulty_index
            accent = DIFFICULTY_COLORS.get(song[7][index], gallery.ACCENT)
            fill = tier_background.get(song[7][index], (69, 82, 138)) if active else (24, 31, 57)
            draw_box(surface, rect, fill, 10, accent if active else gallery.RULE)
            pygame.draw.rect(surface, accent if active else tuple(round(c*.62) for c in accent), (rect.x+9, rect.y+4, rect.w-18, 3), border_radius=2)
            fitted_centered(surface, song[7][index], ui_font(17, True), rect.centerx, rect.y+28, rect.w-12)
            level = song[9][index] if index < len(song[9]) else 0
            fitted_centered(surface, f"LV. {level}" if level else "4 KEY", ui_font(22, True), rect.centerx, rect.y+65, rect.w-12)
        if choices and choices[0][0] > 0:
            gallery.middle(surface, "‹", gallery.PREVIEW_DIFF_PREV, 20, gallery.ACCENT)
        remaining = len(song[3]) - choices[-1][0] - 1 if choices else 0
        if remaining:
            gallery.middle(surface, f"+{remaining}", gallery.PREVIEW_DIFF_NEXT, 14, gallery.ACCENT, True)
        text(surface, "← → 난이도 변경   ·   TAB 설정 / 모드 / 키 설정", ui_font(14), 45, 397, MUTED)
        pygame.draw.line(surface, gallery.RULE, (42, 443), (836, 443), 1)
        text(surface, "현재 플레이 설정", ui_font(14, True), 44, 458, gallery.QUIET)
        enabled = [name for name, on in (("AUTO", modes.auto), ("PERFECT", modes.perfect_only),
                                          ("NO MISS", modes.no_miss), ("PIXEL", modes.pixel)) if on]
        if modes.judgment != "NORMAL": enabled.append(modes.judgment)
        if modes.arrangement != "NORMAL": enabled.append(modes.arrangement)
        summaries = (("노트 속도", f"{settings.note_speed:.1f}"),
                     ("노트", "원형" if settings.tap_note_style == "circle" else "바"),
                     ("모드", " · ".join(enabled) if enabled else "기본"))
        for index, (caption, value) in enumerate(summaries):
            x = 42 + index * 265
            pygame.draw.rect(surface, (24, 30, 56), (x, 488, 250, 65), border_radius=3)
            pygame.draw.rect(surface, ((116, 159, 222), (155, 136, 207), (111, 181, 186))[index], (x, 488, 3, 65))
            fitted(surface, caption, ui_font(12), x+14, 497, 220, MUTED)
            fitted(surface, value, ui_font(17, True), x+14, 518, 220, WHITE)
    for index, (label, value, hint) in enumerate(rows):
        y = gallery.preview_row(index).y
        active = index == selected
        pygame.draw.rect(surface, (39, 49, 87) if active else (20, 27, 49), gallery.preview_row(index), border_radius=3)
        pygame.draw.line(surface, gallery.RULE, (42,y+49),(836,y+49))
        if active: pygame.draw.rect(surface, gallery.ACCENT, (42,y+8,3,32))
        text(surface, label, ui_font(15), 58, y + 4)
        fitted(surface, hint, ui_font(11), 59, y + 27, 395, MUTED)
        if page == 3:
            fitted_centered(surface, "입력 대기" if binding_lane == index else value, ui_font(17), 724, y + 24, 170, BLUE if active else WHITE)
        else:
            centered(surface, "‹", ui_font(22), 635, y + 24, MUTED)
            fitted_centered(surface, value, ui_font(17), 724, y + 24, 145, BLUE if active else WHITE)
            centered(surface, "›", ui_font(22), 813, y + 24, MUTED)
    if binding_error:
        fitted(surface, binding_error, ui_font(11, True), 46, 591, 760, (226, 135, 135))
    else:
        text(surface, "모드 변경 시 일반 기록에 저장되지 않습니다", ui_font(12), 46, 591, MUTED)
    draw_box(surface, gallery.PREVIEW_START, (80,100,164), 12, (157, 180, 239))
    centered(surface, "▶   게임 시작", ui_font(21, True), 439, 637, gallery.PAPER)
    text(surface, "ENTER 시작   ·   ↑ ↓ 선택   ·   ← → 변경   ·   ESC 뒤로", ui_font(13), 43, 683, MUTED)
    draw_live_preview(surface, fonts, settings, preview_time)


def draw_settings(surface, fonts, settings: GameSettings, category_index: int, selected: int, preview_time: int, binding_lane: int | None, binding_error: str = ""):
    draw_background(surface)
    draw_top_nav(surface, fonts, "settings")
    text(surface, GAME_TITLE, editorial_font(31, True), 39, 92, (244, 239, 227))
    text(surface, " / 설정", ui_font(24), 164, 100, (244, 239, 227))
    pygame.draw.line(surface, LINE, (28, 151), (836, 151), 1)
    pygame.draw.line(surface, LINE, (237, 175), (237, 620), 1)
    category = SETTING_CATEGORIES[category_index]
    for index, name in enumerate(SETTING_CATEGORIES):
        y = 178 + index * 85
        if index == category_index:
            draw_box(surface, pygame.Rect(39, y, 187, 65), BLUE, 2)
            pygame.draw.rect(surface, BLUE, (39, y + 11, 4, 43), border_radius=2)
        text(surface, name, ui_font(21, index == category_index), 62, y + 17, BLACK if index == category_index else (225, 220, 210))
    for group_index, index, key, y in settings_rows():
        selected_now = group_index == category_index and index == selected
        if index == 0:
            heading = SETTING_DESCRIPTIONS[SETTING_CATEGORIES[group_index]][0]
            text(surface, heading, ui_font(14), 270, y - 20, (244, 239, 227))
            pygame.draw.line(surface, LINE, (420, y - 9), (836, y - 9), 1)
        draw_box(surface, pygame.Rect(270, y, 566, 27), PANEL_DIM if selected_now else PANEL, 2, BLUE if selected_now else None)
        label, value_fn = SETTING_INFO[key]
        value = "아무 키나 입력" if key == "key_bindings" and binding_lane is not None else value_fn(settings)
        fitted(surface, label, ui_font(15, selected_now), 282, y + 3, 260, WHITE)
        if key == "key_bindings":
            fitted_centered(surface, value, ui_font(15, True), 725, y + 13, 190, WHITE if selected_now else MUTED)
            if binding_error:
                fitted(surface, binding_error, ui_font(12, True), 282, y + 31, 530, (225, 133, 133))
        else:
            centered(surface, "‹", ui_font(19), 635, y + 13, MUTED)
            fitted_centered(surface, value, editorial_font(15), 728, y + 13, 160, BLUE if selected_now else WHITE)
            centered(surface, "›", ui_font(19), 816, y + 13, MUTED)
    draw_live_preview(surface, fonts, settings, preview_time)
    pygame.draw.rect(surface, (21, 22, 22), (0, 668, 882, 52))
    pygame.draw.line(surface, LINE, (0, 668), (882, 668), 1)
    text(surface, "TAB  분류 이동      ↑ ↓  항목 선택", ui_font(15, True), 37, 685)
    text(surface, "← →  조절       ESC  돌아가기", ui_font(14), 490, 685, MUTED)


def settings_rows():
    """Shared visual and hit-test positions for every setting."""
    y = 177
    for group_index, category in enumerate(SETTING_CATEGORIES):
        for index, key in enumerate(SETTING_GROUPS[category]):
            yield group_index, index, key, y
            y += 29
        y += 23


def draw_records(surface, fonts, record: SongRecord, song_title: str, difficulty: str, note_count: int):
    draw_background(surface)
    draw_top_nav(surface, fonts, "records")
    text(surface, "기록", fonts["title"], 52, 92, (244, 239, 227))
    pygame.draw.line(surface, LINE, (52, 151), (1225, 151), 1)
    fitted(surface, f"{song_title}  ·  {difficulty}", fonts["song_title"], 52, 180, 1130)
    for index, (label, value) in enumerate((("최고 점수", f"{record.score:07,}"), ("최고 정확도", f"{record.accuracy:.2f}%"), ("최대 콤보", str(record.best_combo)), ("풀 콤보", "달성" if record.full_combo else "--"), ("채보 노트", f"{note_count:,}"))):
        y = 260 + index * 80
        pygame.draw.line(surface, LINE, (80, y + 64), (1190, y + 64), 1)
        text(surface, label, fonts["menu"], 80, y, MUTED)
        fitted(surface, value, fonts["score"], 390, y - 12, 800)


def draw_help(surface, fonts):
    draw_background(surface)
    draw_top_nav(surface, fonts, "help")
    text(surface, "도움말", fonts["title"], 52, 92, (244, 239, 227))
    pygame.draw.line(surface, LINE, (52, 151), (1225, 151), 1)
    for index, (title, description) in enumerate((("곡 선택", "← → : 상단 메뉴 이동     ENTER : 연주 시작     TAB : 설정"), ("인게임", "D  F  J  K : 노트 입력     ESC : 곡 선택으로 돌아가기"), ("설정", "↑ ↓ : 항목 선택     ← → : 값 조절     ENTER : 키 설정"))):
        y = 195 + index * 120
        pygame.draw.line(surface, LINE, (80, y + 94), (1190, y + 94), 1)
        text(surface, title, fonts["menu"], 82, y)
        fitted(surface, description, fonts["small"], 82, y + 40, 1120, MUTED)


def draw_updates(surface, fonts, page: int = 0):
    from . import gallery
    gallery.draw_space(surface)
    gallery.nav(surface,"updates")
    entries = load_update_log()
    text(surface, "업데이트 로그", fonts["title"], 52, 92, (244, 239, 227))
    text(surface, "추가 · 삭제 · 기능 변경 · 조정 내역", fonts["small"], 54, 133, MUTED)
    pygame.draw.line(surface, LINE, (52, 164), (1225, 164), 1)
    visible = entries[max(0, page):max(0, page) + 1]
    if not visible:
        text(surface, "표시할 업데이트가 없습니다.", fonts["menu"], 82, 220, MUTED)
        return
    colors = {"추가": BLUE, "삭제": (222, 133, 126), "기능 변경": (211, 190, 129), "조정": (171, 204, 164), "수정": (171, 204, 164), "첫 공개 빌드": BLUE}
    y = 198
    for entry in visible:
        text(surface, f"v{entry['version']}", editorial_font(31, True), 80, y, (244, 239, 227))
        text(surface, entry["date"], fonts["small"], 250, y + 12, MUTED)
        y += 49
        for category, items in entry["groups"]:
            text(surface, category, fonts["small"], 100, y, colors.get(category, (213, 215, 208)))
            y += 27
            for item in items:
                fitted(surface, f"· {item}", fonts["small"], 128, y, 1010, (222, 220, 214))
                y += 25
        pygame.draw.line(surface, LINE, (80, y + 12), (1192, y + 12), 1)
        y += 44
    total_pages = max(1, len(entries))
    fitted(surface, f"↑ ↓  버전 이동     {page + 1} / {total_pages}", fonts["small"], 80, 678, 500, MUTED)


def draw_result(surface, fonts, state, title: str = "", artist: str = "", difficulty: str = "", art_path=None, failed: bool = False):
    draw_background(surface)
    pygame.draw.line(surface, LINE, (44, 110), (1234, 110), 1)
    pygame.draw.line(surface, LINE, (581, 143), (581, 598), 1)
    text(surface, GAME_TITLE, ui_font(31, False, True), 52, 25, (244, 239, 227))
    text(surface, " / 게임 결과", ui_font(30), 224, 31, (244, 239, 227))
    if art_path:
        draw_art(surface, pygame.Rect(87, 143, 172, 173), image_path=art_path)
    fitted(surface, title, ui_font(34, True), 283, 156, 267)
    fitted(surface, artist, ui_font(19), 284, 204, 122, MUTED)
    draw_box(surface, pygame.Rect(283, 249, 112, 37), PANEL, 2, BLUE)
    fitted_centered(surface, difficulty, ui_font(17, True), 339, 267, 104)
    grade = "F" if failed else rank_for_accuracy(state.accuracy, state.total_value > 0)
    draw_box(surface, pygame.Rect(421, 214, 115, 98), PANEL, 2, BLUE)
    centered(surface, "RANK", ui_font(13, True, True), 479, 230)
    centered(surface, grade, ui_font(63, True, True), 479, 277)
    text(surface, "SCORE", ui_font(17, True), 87, 342)
    fitted(surface, f"{state.score:07,}", ui_font(63, True), 85, 365, 320)
    text(surface, "/ 100,000", ui_font(19), 416, 414, MUTED)
    text(surface, "ACCURACY", ui_font(17, True), 87, 458)
    fitted(surface, f"{state.accuracy:.2f}%", ui_font(50, True), 84, 477, 455)
    text(surface, "MAX COMBO", ui_font(16), 88, 540)
    fitted(surface, str(state.best_combo), ui_font(43, True), 86, 560, 360)
    colors = {"X PERFECT": (112, 191, 245), "+ PERFECT": (150, 213, 166), "- PERFECT": (183, 218, 169), "GREAT": (124, 211, 180), "GOOD": (225, 197, 112), "BAD": (229, 151, 111), "MISS": (215, 105, 115)}
    labels = tuple(colors)
    for index, label in enumerate(labels):
        y = 125 + index * 39
        text(surface, label, ui_font(20, True), 626, y, colors[label])
        value = rendered_text(f"{state.counts[label]:,}", ui_font(22, True))
        surface.blit(value, value.get_rect(topright=(1194, y)))
        pygame.draw.line(surface, LINE, (625, y + 35), (1195, y + 35), 1)
    text(surface, "J U D G M E N T   D I S T R I B U T I O N", ui_font(15), 626, 415)
    total = sum(state.counts.values())
    x = 626
    for label in labels:
        width = round(568 * state.counts[label] / total) if total else 0
        if width > 0:
            pygame.draw.rect(surface, colors[label], (x, 449, max(1, width), 31), border_radius=3)
        x += width
    legend_x = 628
    for label in labels:
        pygame.draw.rect(surface, colors[label], (legend_x, 504, 12, 12), border_radius=2)
        text(surface, f"{label}  {state.counts[label] / total * 100:.1f}%" if total else f"{label}  0%", ui_font(11, True), legend_x + 18, 502)
        legend_x += 82
    draw_box(surface, pygame.Rect(503, 632, 347, 58), PANEL_DIM, 2, LINE)
    draw_box(surface, pygame.Rect(853, 632, 365, 58), BLUE, 2)
    centered(surface, "←  곡 선택", ui_font(24, True), 678, 661)
    centered(surface, "다시 하기", ui_font(24, True), 1035, 661, BLACK)


def draw_pause(surface, frozen_frame, selected: int, elapsed_ms: int = 260) -> None:
    global _pause_veil
    surface.blit(frozen_frame, (0, 0))
    if _pause_veil is None:
        _pause_veil = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        _pause_veil.fill((9, 10, 10, 220))
    progress = max(0.0, min(1.0, elapsed_ms / 260))
    _pause_veil.set_alpha(round(255 * progress))
    surface.blit(_pause_veil, (0, 0))
    layer = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    draw_box(layer, pygame.Rect(352, 137, 552, 446), PANEL, 2, LINE)
    pygame.draw.line(layer, BLUE, (390, 137), (866, 137), 2)
    text(layer, "GAME PAUSED", ui_font(14, True), 454, 176, BLUE)
    text(layer, "일시정지", ui_font(36, True, True), 454, 204)
    pygame.draw.line(layer, (74, 86, 102), (453, 267), (827, 267), 1)
    for index, label in enumerate(("계속하기", "다시하기", "나가기")):
        y = 290 + index * 76
        color = BLUE if selected == index else PANEL_DIM
        draw_box(layer, pygame.Rect(453, y, 374, 58), color, 12, LINE if selected != index else None)
        text(layer, f"0{index + 1}", ui_font(15, True), 471, y + 20, (18, 35, 57) if selected == index else BLUE)
        text(layer, label, ui_font(22, True), 531, y + 15, BLACK if selected == index else WHITE)
    centered(layer, "↑ ↓ 선택     ENTER 확인     ESC 계속하기", ui_font(14), 640, 541, MUTED)
    layer.set_alpha(round(255 * progress))
    surface.blit(layer, (0, 0))


def draw_resume_countdown(surface, frozen_frame, elapsed_ms: int) -> None:
    global _resume_veil
    surface.blit(frozen_frame, (0, 0))
    if _resume_veil is None:
        _resume_veil = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        _resume_veil.fill((0, 0, 0, 105))
    surface.blit(_resume_veil, (0, 0))
    centered(surface, str(max(1, 3 - elapsed_ms // 1000)), ui_font(64, True), 640, 350)

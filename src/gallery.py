"""Album-gallery menu layout in the game's logical 1280 x 720 canvas."""
from functools import lru_cache
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from math import cos, exp, floor, pi, sin
from time import perf_counter
import random

from PIL import Image, ImageDraw, ImageFilter, ImageOps
import pygame as native_pygame

from .rendering import pygame, SCALE, Surface
from .ui import ui_font, fitted, fitted_centered, rank_for_accuracy
from .ui import SETTING_CATEGORIES, SETTING_GROUPS, SETTING_INFO, SETTING_HINTS, draw_live_preview
from .audio_info import audio_duration, format_duration

BG = (10, 16, 35)
PAPER = (245, 242, 234)
QUIET = (174, 185, 198)
ACCENT = (169, 198, 245)
RULE = (71, 82, 120)
SEA_GLASS = (160, 196, 247)
R = pygame.Rect
FILTERS = (("ALL", "전체"), ("FAVORITE", "즐겨찾기"), ("RECENT", "최근"),
           ("DIFFICULTY", "난이도"), ("RANK", "랭크"))
PROFILE_BUTTON = R(943, 25, 287, 43)
PROFILE_CLOSE = R(1120, 92, 95, 42)
PROFILE_RENAME = R(700, 176, 155, 38)
NICKNAME_INPUT = R(374, 313, 532, 62)
NICKNAME_CANCEL = R(405, 462, 220, 60)
NICKNAME_CONFIRM = R(655, 462, 220, 60)
RANK_BUTTON = R(286, 661, 126, 39)
RANK_CLOSE = R(1170, 20, 80, 38)
RANK_RENAME = R(985, 20, 170, 38)
RANK_SEARCH = R(38, 91, 330, 43)
RANK_LIST = R(38, 164, 330, 474)
RANK_TABLE = R(398, 381, 842, 250)
RANK_PREV = R(398, 297, 35, 50)
RANK_NEXT = R(1205, 297, 35, 50)
SEEK = R(48, 530, 790, 20)
TRANSPORT = [R(1010 + i * 63, 488, 58, 64) for i in range(3)]


@lru_cache(maxsize=1)
def space_background():
    """A cached star field: one blit per frame and no moving gameplay overlay."""
    field = pygame.Surface((1280, 720))
    for y in range(720):
        t = y / 719
        color = (round(12 + 8*t), round(18 + 3*t), round(39 + 12*t))
        pygame.draw.line(field, color, (0, y), (1280, y))
    # Quiet geometric bands give the screens depth without luminous effects.
    pygame.draw.polygon(field, (21, 26, 55), ((800,0),(1050,0),(695,720),(540,720)))
    pygame.draw.polygon(field, (24, 26, 57), ((1170,0),(1280,0),(980,720),(875,720)))
    # Soft blue and violet nebulae are generated once at low resolution.
    # They remain behind text and do not add per-frame drawing work.
    mist = Image.new('RGBA', (320, 180))
    ink = ImageDraw.Draw(mist)
    ink.ellipse((90, -50, 280, 100), fill=(74, 73, 163, 74))
    ink.ellipse((225, 55, 410, 200), fill=(42, 111, 164, 54))
    ink.ellipse((-110, 90, 120, 250), fill=(128, 65, 142, 46))
    mist = mist.filter(ImageFilter.GaussianBlur(27))
    wash = pygame.image.frombuffer(mist.tobytes(), mist.size, 'RGBA').convert_alpha()
    field.blit(pygame.transform.smoothscale(wash, (1280, 720)), (0, 0))
    rng = random.Random(32047)
    for _ in range(145):
        x, y = rng.randrange(22, 1258), rng.randrange(82, 650)
        strength = rng.randrange(50, 112)
        pygame.draw.circle(field, (strength//2, strength//2+8, strength), (x, y), 1)
    for x, y in ((948, 91), (1114, 172), (1024, 387), (88, 425), (745, 123)):
        pygame.draw.line(field, (91, 116, 168), (x-4,y), (x+4,y), 1)
        pygame.draw.line(field, (91, 116, 168), (x,y-4), (x,y+4), 1)
    # A pair of fine orbital arcs and a small constellation are baked into
    # the cached surface, keeping decoration off the per-frame hot path.
    for radius, color in ((310, (45, 55, 95)), (332, (37, 48, 83))):
        points = [(round(1090 + radius*cos(t*pi/180)), round(205 + radius*sin(t*pi/180)))
                  for t in range(60, 241, 3)]
        for a, b in zip(points, points[1:]):
            pygame.draw.line(field, color, a, b, 1)
    stars = ((1032, 112), (1087, 151), (1154, 131), (1200, 192), (1159, 249))
    for a, b in zip(stars, stars[1:]):
        pygame.draw.line(field, (51, 65, 108), a, b, 1)
    for x, y in stars:
        pygame.draw.circle(field, (118, 148, 207), (x, y), 2)
    return field


def draw_space(surface):
    surface.blit(space_background(), (0, 0))



# One binding supplies both the keyboard action and its on-screen legend.
MENU_KEYS = {"songs": pygame.K_F7, "search": pygame.K_F8, "import": pygame.K_F9,
             "settings": pygame.K_F10, "updates": pygame.K_F11, "help": pygame.K_F12}
NAV = (("songs","곡 선택"),("settings","설정"),("updates","업데이트"),("help","도움말"))
SEARCH_BOX = R(714, 76, 513, 107)


def nav_controls():
    for i,(mode, name) in enumerate(NAV):
        yield mode, name, R(306+i*135, 7, 122, 54)


def shortcut_label(screen, action, name, rect, color=PAPER):
    middle(screen,name,R(rect.x,rect.y,rect.w,30),16,color)
    middle(screen,pygame.key.name(MENU_KEYS[action]).upper(),R(rect.x,rect.y+30,rect.w,21),12,QUIET)


def preview_tab(i):
    return R(42+i*138,205,126,28)


def preview_row(i):
    return R(42,252+i*55,794,49)


def preview_difficulties(index, count):
    start = max(0, min(index - 3, count - 4))
    return [(i, R(62 + (i-start)*181, 278, 169, 92))
            for i in range(start, min(start+4, count))]


PREVIEW_DIFF_PREV = R(42, 278, 18, 92)
PREVIEW_DIFF_NEXT = R(793, 278, 43, 92)
PREVIEW_START = R(42, 615, 794, 45)


def title_rect(i):
    return R(36 + i * 308, 588, 288, 110)


@lru_cache(maxsize=8)
def title_button_fill(index, active):
    """Give each translucent menu button its own restrained colour."""
    layer = pygame.Surface((288, 110), pygame.SRCALPHA)
    colors = ((54, 83, 152), (83, 68, 139), (31, 91, 108), (118, 66, 91))
    color = colors[index]
    pygame.draw.rect(layer, (*color, 178 if active else 125), (0, 0, 288, 110), border_radius=16)
    return layer


def label(screen, value, x, y, width, size=17, color=PAPER, bold=False):
    fitted(screen, str(value), ui_font(size, bold), x, y, width, color)


def middle(screen, value, rect, size=17, color=PAPER, bold=False):
    fitted_centered(screen, str(value), ui_font(size, bold), *rect.center, rect.w - 8, color)


def _raster(image):
    pixels = pygame.image.frombuffer(image.tobytes(), image.size, "RGB").convert()
    return Surface.wrap(pixels.pixels, SCALE)


def _jacket(path, w, h, backdrop=False):
    size = (round(w * SCALE), round(h * SCALE))
    if path and path.is_file():
        try:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            sampling = Image.Resampling.LANCZOS
            if backdrop and max(size[0] / image.width, size[1] / image.height) > 2:
                # Keep the actual jacket readable at near-native resolution.
                # A muted wash from the same artwork fills the wide margins.
                wash = ImageOps.fit(image, (160, 72), method=sampling)
                wash = wash.filter(ImageFilter.GaussianBlur(10)).resize(size, Image.Resampling.BILINEAR)
                canvas = Image.blend(Image.new("RGB", size, BG), wash, 0.48)
                scale = min(1.25, size[0] / image.width, size[1] * .85 / image.height)
                art = image.resize((max(1,round(image.width*scale)), max(1,round(image.height*scale))), sampling)
                canvas.paste(art, ((size[0]-art.width)//2, (size[1]-art.height)//2))
                return _raster(canvas)
            return _raster(ImageOps.fit(image, size, method=sampling))
        except (OSError, ValueError, pygame.error):
            pass
    frame = pygame.Surface((w, h))
    frame.fill((44, 46, 50))
    middle(frame, "OFFSET", R(0, 0, w, h), min(30, w // 5), QUIET)
    return frame


@lru_cache(maxsize=48)
def jacket(path, w, h):
    return _jacket(path, w, h)


@lru_cache(maxsize=2)
def title_art(path):
    # Extend the same song artwork behind the menu. Blend its lower portion
    # with the star background so the artwork is visible but subdued.
    artwork = _jacket(path, 1280, 720, backdrop=True)
    art = artwork.copy()
    # Start the blur above the buttons and gradually fade it in. Blurring a
    # wider source area also avoids an artificial edge at the old crop line.
    blend_top = 500
    lower_source = artwork.subsurface((0, blend_top, 1280, 720-blend_top))
    pixels = lower_source.pixels
    lower_image = Image.frombytes('RGB', pixels.get_size(), native_pygame.image.tobytes(pixels, 'RGB'))
    lower_image = lower_image.filter(ImageFilter.GaussianBlur(round(3 * SCALE))).convert('RGBA')
    mask = Image.new('L', lower_image.size)
    draw = ImageDraw.Draw(mask)
    fade_height = round(130 * SCALE)
    for y in range(lower_image.height):
        opacity = round(255 * min(1, y / max(1, fade_height)))
        draw.line((0, y, lower_image.width, y), fill=opacity)
    lower_image.putalpha(mask)
    layer = pygame.image.frombuffer(lower_image.tobytes(), lower_image.size, 'RGBA').convert_alpha()
    lower = Surface.wrap(layer.pixels, SCALE)
    art.blit(lower, (0, blend_top))
    shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
    for y in range(720):
        # Continue the same neutral darkening into the blurred area so the
        # bottom does not suddenly become brighter than the artwork above.
        alpha = round(150 * (max(0, min(1, (y - 260) / 314))) ** 1.4 + 138 * max(0, 1-y/125))
        pygame.draw.rect(shade, (0, 0, 0, alpha), (0, y, 1280, 2))
    art.blit(shade, (0, 0))
    return art


def profile_summary(surface, profile, x, y, width):
    tickets = max(0, int(profile.get("nickname_tickets", 0)))
    count = max(0, int(profile.get("completed_plays", 0)))
    panel = R(x, y, width, 43)
    pygame.draw.rect(surface, (20, 35, 49), panel, border_radius=5)
    pygame.draw.rect(surface, RULE, panel, 1, border_radius=5)
    label(surface, profile.get("nickname") or "플레이어", x+10, y+4, width-105, 15, PAPER, True)
    label(surface, f"프로필  ›", x+width-80, y+5, 70, 13, ACCENT)
    label(surface, f"변경권 {tickets}장  ·  다음 변경권 {count % 10}/10판", x+10, y+25, width-20, 11, QUIET)


def profile_view(g):
    s = g.screen
    shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
    shade.fill((4, 8, 20, 225))
    s.blit(shade, (0, 0))
    pygame.draw.rect(s, (18, 26, 48), (55, 70, 1170, 600), border_radius=12)
    pygame.draw.rect(s, RULE, (55, 70, 1170, 600), 1, border_radius=12)
    label(s, "내 프로필", 90, 95, 500, 27, PAPER, True)
    middle(s, "닫기", PROFILE_CLOSE, 16, ACCENT)
    profile = g.player_profile
    label(s, profile.get('nickname') or '플레이어', 92, 178, 580, 27, PAPER, True)
    tickets = max(0, int(profile.get('nickname_tickets', 0)))
    if tickets or not profile.get("nickname_registered"):
        pygame.draw.rect(s, (52, 77, 111), PROFILE_RENAME, border_radius=6)
        middle(s, "닉네임 변경" if profile.get("nickname_registered") else "닉네임 설정", PROFILE_RENAME, 15, PAPER, True)
    count = max(0, int(profile.get('completed_plays', 0)))
    seconds = max(0, int(profile.get('play_seconds', 0)))
    label(s, f"완료 {count:,}판   ·   플레이 시간 {seconds//3600}시간 {(seconds//60)%60}분   ·   변경권 {tickets}장", 92, 235, 1050, 17, ACCENT)
    label(s, f"다음 변경권까지 {10 - count%10}판", 92, 270, 500, 14, QUIET)
    label(s, "곡별 최고 기록", 92, 320, 500, 21, PAPER, True)
    label(s, "곡 / 난이도", 100, 355, 590, 14, QUIET)
    label(s, "최고 점수", 735, 355, 130, 14, QUIET)
    label(s, "정확도", 900, 355, 105, 14, QUIET)
    label(s, "최대 콤보", 1040, 355, 140, 14, QUIET)
    rows = g.profile_records
    if not rows:
        middle(s, "아직 저장된 최고 기록이 없습니다.", R(90, 400, 1080, 100), 16, QUIET)
    for i, (name, record) in enumerate(rows[g.profile_offset:g.profile_offset+5]):
        y = 384 + i*48
        pygame.draw.line(s, RULE, (92, y+42), (1180, y+42), 1)
        label(s, name, 100, y+8, 600, 15, PAPER)
        label(s, f"{record.score:,}", 735, y+8, 130, 15, PAPER, True)
        label(s, f"{record.accuracy:.2f}%", 900, y+8, 105, 15, PAPER)
        label(s, f"{record.best_combo:,}", 1040, y+8, 140, 15, PAPER)
    label(s, f"마우스 휠로 기록 보기  ·  {len(rows)}개 기록", 92, 632, 600, 13, QUIET)


def title(g, songs, hover):
    s = g.screen
    song = songs[g.title_song_index] if songs else ("곡이 없습니다", "등록된 곡이 없습니다", None, (), None, None)
    draw_space(s)
    s.blit(title_art(song[5]), (0, 0))
    pygame.draw.rect(s, (91, 133, 205), (48, 25, 3, 31))
    label(s, "O F F S E T   /", 60, 28, 250, 19, bold=True)
    profile_summary(s, g.player_profile, 943, 25, 287)
    label(s, "NOW PLAYING  /  MUSIC", 50, 407, 250, 12, ACCENT, True)
    label(s, song[0], 48, 431, 880, 40, bold=True)
    label(s, song[1], 50, 495, 620, 18)
    duration = audio_duration(song[2])
    line = R(SEEK.x, SEEK.centery, SEEK.w, 3)
    pygame.draw.rect(s, QUIET, line)
    progress = max(0, min(1, g.title_position / duration)) if duration else 0
    pygame.draw.rect(s, ACCENT, (line.x, line.y, round(line.w * progress), 3))
    label(s, ("0:00" if g.title_position <= 0 else format_duration(g.title_position)) + " / " + format_duration(duration), 850, 523, 150, 17)
    for i, icon in enumerate(("◀", "▶" if g.title_paused else "Ⅱ", "▶")):
        middle(s, icon, TRANSPORT[i], 23, ACCENT if i == 1 else PAPER)
    menu_colors = ((143, 177, 250), (170, 157, 232), (112, 192, 205), (211, 159, 184))
    for i, name in enumerate(("플레이", "설정", "도움말", "종료")):
        rect = title_rect(i)
        active = i == (g.title_selection if hover is None else hover)
        color = menu_colors[i]
        s.blit(title_button_fill(i, active), rect.topleft)
        pygame.draw.rect(s, color if active else tuple(round(v*.7) for v in color), rect, 1, border_radius=16)
        pygame.draw.rect(s, color if active else tuple(round(v*.75) for v in color), (rect.x+10, rect.y+16, 4, rect.h-32), border_radius=2)
        label(s, f"0{i+1}", rect.x+24, rect.y+12, 45, 12, color, True)
        pygame.draw.circle(s, color if active else tuple(round(v*.65) for v in color), (rect.right-25,rect.y+22), 7, 1)
        pygame.draw.circle(s, color, (rect.right-25,rect.y+22), 2)
        middle(s, name, rect.move(1, 1), 33 if active else 27, (20, 24, 39), active)
        middle(s, name, rect, 33 if active else 27, PAPER, active)
        if active:
            pygame.draw.circle(s, ACCENT, (rect.centerx, rect.bottom - 8), 4)


COLUMNS = 5
GRID = R(43, 95, 1193, 446)
ROW_STEP = 223
TILE = 215


def update_scroll(g):
    target = g.song_target_index // COLUMNS
    if len(g.visible_song_indices) <= COLUMNS:
        target = 0
    now = perf_counter()
    dt = min(.08, now - g.gallery_scroll_time)
    g.gallery_scroll_time = now
    if abs(target - g.gallery_row) > 5:
        g.gallery_row = target
    else:
        g.gallery_row += (target - g.gallery_row) * (1 - exp(-19 * dt))
        if abs(target - g.gallery_row) < .001:
            g.gallery_row = target


def row_slots(g, row):
    indices = g.visible_song_indices
    for column in range(COLUMNS):
        slot = row * COLUMNS + column
        if len(indices) <= COLUMNS and not 0 <= slot < len(indices):
            continue
        yield slot, indices[slot % len(indices)], column


def cells(g):
    first = floor(g.gallery_row)
    for row in range(first, first + 3):
        y = 99 + round((row - g.gallery_row) * ROW_STEP)
        for slot, song_id, col in row_slots(g, row):
            rect = R(48 + col * 242, y, TILE, TILE)
            if rect.colliderect(GRID):
                yield slot, song_id, rect


def _decode_tile(path):
    if path:
        try:
            with Image.open(path) as src:
                size = (round(TILE * SCALE),) * 2
                image = ImageOps.fit(ImageOps.exif_transpose(src).convert("RGB"), size,
                                     method=Image.Resampling.LANCZOS)
                return image.size, image.tobytes()
        except (OSError, ValueError):
            pass
    return None


class GalleryTiles:
    """Decode nearby jackets off-thread; create SDL surfaces on the display thread."""
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="album-art")
        self.pending = {}
        self.ready = OrderedDict()
        self.background = []

    def warm(self, paths):
        self.background = list(dict.fromkeys(path for path in paths if path))

    def prepare(self, paths):
        wanted = dict.fromkeys(paths)
        for path, future in list(self.pending.items()):
            if path not in wanted and not future.done() and future.cancel():
                del self.pending[path]
        deadline = perf_counter() + .002
        for path, future in list(self.pending.items()):
            if future.done():
                result = future.result()
                tile = None
                if result:
                    size, data = result
                    tile = Surface.wrap(pygame.image.frombuffer(data, size, "RGB").convert().pixels, SCALE)
                self.ready[path] = tile
                del self.pending[path]
                if len(self.ready) > 384:
                    self.ready.popitem(last=False)
                if perf_counter() >= deadline:
                    break
        for path in wanted:
            if path in self.ready:
                self.ready.move_to_end(path)
            elif path not in self.pending:
                self.pending[path] = self.pool.submit(_decode_tile, path)
        while self.background and len(self.pending) < 9:
            path = self.background.pop(0)
            if path not in self.ready and path not in self.pending:
                self.pending[path] = self.pool.submit(_decode_tile, path)

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


def gallery_controls(g):
    for i, (key, _) in enumerate(FILTERS):
        yield ("filter", key), R(200 + i * 90, 21, 87, 42)
    for i, name in enumerate(("search", "import", "settings", "updates", "help")):
        if g.gallery_empty and name == "search": continue
        yield (name, None), R(717 + i * 105, 9, 100, 54)
    if g.gallery_empty: return
    yield ("leaderboard", None), RANK_BUTTON
    for pos, _, rect in cells(g):
        yield ("song", pos), rect.clip(GRID)
    for action, rect in (("previous", R(49,663,45,37)), ("next", R(97,663,45,37)),
                         ("favorite", R(382,576,40,55)), ("play", R(1015,577,220,65))):
        yield (action, None), rect



def songs(g, library):
    s = g.screen
    draw_space(s)
    pygame.draw.rect(s, (19, 25, 50), (0, 0, 1280, 70))
    pygame.draw.line(s, (86, 102, 160), (0, 69), (1280, 69), 1)
    label(s, "O F F S E T   /", 48, 30, 150, 18, bold=True)
    captions = dict(FILTERS)
    labels = {"import": "곡 추가", "search": "검색",
              "settings": "설정", "updates": "업데이트", "help": "도움말",
              "previous": "↑", "next": "↓", "favorite": "★" if g.song_key() in g.favorites else "☆",
              "diff_prev": "‹", "diff_next": "›", "play": "선택  ›", "leaderboard": "랭킹  R"}
    if not g.gallery_empty:
        visible = list(cells(g))
        paths = [library[idx][5] for _, idx, _ in visible]
        first = floor(g.gallery_row)
        for row in (first + 2, first - 1, first + 3):
            paths.extend(library[idx][5] for _, idx, _ in row_slots(g, row))
        paths.extend(library[idx][5] for row in range(first + 4, first + 9) for _, idx, _ in row_slots(g, row))
        g.gallery_tiles.prepare(paths)
        previous_clip = s.get_clip()
        s.set_clip(GRID)
        for slot, idx, rect in visible:
            tile = g.gallery_tiles.ready.get(library[idx][5])
            if tile is None:
                pygame.draw.rect(s, (39,42,45), rect)
                middle(s, library[idx][0], rect, 16, QUIET)
            else:
                s.blit(tile, rect)
            selected = g.song_target_index
            if len(g.visible_song_indices) <= COLUMNS:
                selected %= len(g.visible_song_indices)
            if slot == selected:
                pygame.draw.rect(s, (20, 29, 55), (rect.x, rect.bottom-33, rect.w, 33))
                fitted(s, library[idx][0], ui_font(14, True), rect.x+10, rect.bottom-26, rect.w-20, PAPER)
                pygame.draw.rect(s, SEA_GLASS, rect.inflate(6, 6), 2)
                x, y = rect.right-5, rect.top+5
                pygame.draw.polygon(s, PAPER, ((x-24,y),(x,y),(x,y+24)))
                pygame.draw.circle(s, BG, (x-7,y+7), 3)
        s.set_clip(previous_clip)
    if not g.gallery_empty:
        pygame.draw.rect(s, (22,30,56), (0,553,1280,99))
        pygame.draw.rect(s, (108,145,209), (0,553,1280,2))
    for (action, value), rect in gallery_controls(g):
        if action == "diff_next" and len(g.current_song[3]) > 4:
            start = max(0, min(g.difficulty_index - 3, len(g.current_song[3]) - 4))
            remaining = len(g.current_song[3]) - (start + 4)
            if remaining:
                middle(s,f"+{remaining}",rect,15,ACCENT,True)
            else:
                middle(s,"›",rect,22,QUIET)
        elif action == "difficulty":
            selected = value == g.difficulty_index
            pygame.draw.rect(s, (76,108,149) if selected else (24,38,53), rect, border_radius=3)
            pygame.draw.rect(s, SEA_GLASS if selected else RULE, rect, 1, border_radius=3)
            middle(s,g.current_song[7][value],R(rect.x+3,rect.y+2,rect.w-6,24),13,PAPER,selected)
            level = g.current_song[9][value]
            middle(s,str(level) if level else "—",R(rect.x,rect.y+25,rect.w,30),22,PAPER,True)
        elif action == "leaderboard":
            pygame.draw.rect(s, (38, 60, 81), rect, border_radius=10)
            pygame.draw.rect(s, ACCENT, rect, 1, border_radius=10)
            middle(s, labels[action], rect, 16, PAPER, True)
        elif action in MENU_KEYS:
            shortcut_label(s,action,labels[action],rect, SEA_GLASS if action == "import" else PAPER)
        elif action != "song":
            active = action == "filter" and value == g.song_filter
            if active: pygame.draw.rect(s, (55,66,116), rect, border_radius=10)
            if action == "play":
                pygame.draw.rect(s, (82,105,169), rect, border_radius=12)
                pygame.draw.rect(s, (166,188,246), rect, 1, border_radius=12)
            middle(s, captions[value] if action == "filter" else labels[action], rect,
                   22 if action in ("play","previous","next","diff_prev","diff_next","favorite") else 15,
                   PAPER if action == "play" else ACCENT if active or action == "favorite" else PAPER)
            if active:
                pygame.draw.line(s, ACCENT, (rect.x+16, rect.bottom), (rect.right-16, rect.bottom), 2)
    if g.gallery_empty:
        caption = "즐겨찾기에 추가한 곡이 없습니다" if g.song_filter == "FAVORITE" else "최근 플레이한 곡이 없습니다"
        middle(s,caption,R(120,220,1040,200),26)
        return
    pygame.draw.line(s, RULE, (48,553), (1234,553))
    song = g.current_song
    label(s, song[0], 48, 568, 320, 28, bold=True)
    label(s, g.current_artist, 49, 610, 320, 16, QUIET)
    pygame.draw.line(s, RULE, (430,570),(430,638))
    label(s, "RANK", 450, 570, 110, 13, QUIET)
    rank = rank_for_accuracy(g.record.accuracy, g.record.score > 0)
    label(s, rank, 449, 586, 92, 42, (240,201,113), True)
    label(s, f"최고 {g.record.score:,}점", 565, 570, 210, 17, PAPER, True)
    label(s, f"정확도 {g.record.accuracy:.2f}%   콤보 {g.record.best_combo:,}", 565, 605, 420, 15, QUIET)
    count = len(g.visible_song_indices)
    pos = g.song_target_index % count
    label(s, f"{pos+1} / {count}곡", 175, 671, 100, 15, QUIET)
    holds, _ = g.chart_feature_cache.get(g.current_chart_path, (0,0))
    meta = f"{format_duration(audio_duration(g.current_audio))}    ·    일반 {len(g.chart)-holds:,}    홀드 {holds:,}    ·    속도 {g.settings.note_speed:.1f}"
    label(s, meta, 430, 672, 450, 15, QUIET)
    profile_summary(s, g.player_profile, 892, 660, 338)
    if g.gallery_search is not None:
        box = SEARCH_BOX
        pygame.draw.rect(s, BG, box)
        pygame.draw.rect(s, ACCENT, box, 1)
        label(s, g.gallery_search or "곡명 또는 아티스트 입력", 732, 84, 476, 21)
        match = g.gallery_match()
        hint = library[g.visible_song_indices[match]][0] if match is not None else "검색 결과 없음"
        label(s, f"Enter  {hint}", 732, 133, 476, 15, QUIET)


@lru_cache(maxsize=4)
def grade_art(path, grade):
    font = pygame.font.SysFont("Arial", 720, bold=True)
    mask = font.render(grade, True, (255,255,255))
    bounds = mask.get_bounding_rect()
    mask = mask.subsurface(bounds)
    size = (444, min(415, round(444 * bounds.h / bounds.w)))
    canvas = jacket(path, *size).convert_alpha()
    mask = pygame.transform.smoothscale(mask, size)
    canvas.blit(mask, (0,0), special_flags=pygame.BLEND_RGBA_MULT)
    return canvas


def result(s, fonts, state, title="", artist="", difficulty="", art_path=None, failed=False, experience=None):
    draw_space(s)
    pygame.draw.rect(s, (22,29,55), (0,0,1280,75))
    pygame.draw.rect(s, (124,154,223), (0,73,1280,2))
    label(s, "O F F S E T   /   게임 결과", 48, 20, 500, 22, bold=True)
    label(s, "RESULT  /  4 KEY", 1050, 27, 180, 12, ACCENT, True)
    pygame.draw.line(s, RULE, (48,75),(1232,75))
    s.blit(jacket(art_path, 265, 265), (48,128))
    grade = "F" if failed else rank_for_accuracy(state.accuracy, state.total_value > 0)
    pygame.draw.rect(s,(34,38,70),(330,128,130,265),border_radius=3)
    pygame.draw.rect(s,(105,117,175),(330,128,130,265),1,border_radius=3)
    label(s,"RANK",346,149,100,15,QUIET)
    middle(s,grade,R(330,183,130,160),86,(240,201,113),True)
    label(s,title,488,126,382,29,bold=True)
    label(s,artist,489,170,380,17,QUIET)
    label(s,difficulty,489,199,360,15,SEA_GLASS)
    pygame.draw.line(s,RULE,(488,234),(870,234))
    label(s,"SCORE",488,253,200,15,QUIET)
    label(s,f"{state.score:06,d}",484,279,330,56,bold=True)
    label(s,"/ 100,000",735,324,135,16,QUIET)
    pygame.draw.line(s,RULE,(488,361),(870,361))
    label(s,"정확도",488,377,140,15,QUIET)
    label(s,f"{state.accuracy:.2f}%",488,406,175,30,bold=True)
    label(s,"최대 콤보",691,377,165,15,QUIET)
    label(s,f"{state.best_combo:,}",691,406,175,30,bold=True)
    pygame.draw.line(s,RULE,(888,128),(888,474))
    colors = ((240,201,113),(230,190,111),(220,166,111),(151,209,196),(133,186,213),(183,163,202),(169,176,180))
    for i, ((name, value), color) in enumerate(zip(state.counts.items(),colors)):
        y = 132+i*48
        label(s,name,914,y,205,17,color,True)
        fitted_centered(s,f"{value:,}",ui_font(20,True),1183,y+12,90,PAPER)
        pygame.draw.line(s,RULE,(914,y+37),(1228,y+37))
    if experience and not failed:
        count, tickets, _ = experience
        reward = f"완료 {count}판  ·  다음 변경권까지 {10-count%10}판" + (f"    닉네임 변경권 +{tickets}장" if tickets else "")
        label(s, reward, 48, 463, 800, 16, ACCENT, True)
    label(s,"판정 분포",48,510,150,15,QUIET)
    total = sum(state.counts.values())
    pygame.draw.rect(s,(45,53,55),(176,513,1050,12))
    if total:
        offset = 0
        for value,color in zip(state.counts.values(),colors):
            end = offset + value
            left = round(1050 * offset / total)
            right = round(1050 * end / total)
            if right > left:
                pygame.draw.rect(s,color,(176+left,513,right-left,12))
            offset = end
    for rect, name in ((R(503,632,347,58),"곡 선택"),(R(853,632,365,58),"다시 하기")):
        pygame.draw.rect(s,(82,105,169) if name == "다시 하기" else (35,43,72),rect,border_radius=12)
        pygame.draw.rect(s, (132,155,209), rect, 1, border_radius=12)
        middle(s,name,rect,20,PAPER,True)



def nav(s, active):
    label(s, "O F F S E T   /", 46, 19, 218, 19, bold=True)
    for mode,name,rect in nav_controls():
        shortcut_label(s,mode,name,rect,ACCENT if mode == active else PAPER)
    pygame.draw.line(s,RULE,(44,69),(838 if active=="settings" else 1236,69))


def setting_controls(category):
    for i in range(len(SETTING_CATEGORIES)):
        yield "category", i, R(44 + 156*i, 133, 146, 50)
    for i in range(len(SETTING_GROUPS[SETTING_CATEGORIES[category]])):
        yield "row", i, R(44, 215 + 78*i, 786, 72)


def settings(g):
    s = g.screen
    draw_space(s)
    nav(s, "settings")
    label(s, "설정", 44, 78, 650, 31, bold=True)
    keys = SETTING_GROUPS[SETTING_CATEGORIES[g.setting_category]]
    for kind,i,rect in setting_controls(g.setting_category):
        if kind == "category":
            active = i == g.setting_category
            if active: pygame.draw.rect(s, (39, 49, 85), rect, border_radius=3)
            middle(s,SETTING_CATEGORIES[i],rect,19,ACCENT if active else PAPER,active)
            if active: pygame.draw.line(s,ACCENT,rect.bottomleft,rect.bottomright,2)
            continue
        key = keys[i]
        name, get_value = SETTING_INFO[key]
        active = i == g.setting_index
        pygame.draw.rect(s, (34, 43, 77) if active else (19, 27, 48), rect, border_radius=3)
        if active: pygame.draw.rect(s, ACCENT, (rect.x, rect.y+8, 3, rect.h-16))
        label(s,name,rect.x+5,rect.y+14,380,21,PAPER,active)
        label(s,SETTING_HINTS[key],rect.x+5,rect.y+48,435,13,QUIET)
        value = get_value(g.settings)
        if key == "key_bindings" and g.binding_lane is not None:
            value = f"{g.binding_lane+1}번 레인 입력"
        middle(s,value,R(453,rect.y,297,70),26,ACCENT if active else PAPER)
        if key != "key_bindings":
            middle(s,"‹",R(409,rect.y,50,70),25,QUIET)
            middle(s,"›",R(775,rect.y,50,70),25,QUIET)
        pygame.draw.line(s,RULE,rect.bottomleft,rect.bottomright)
    label(s,g.binding_error or "Tab  분류 이동      ↑ ↓  항목      ← →  변경      Esc  돌아가기",46,661,782,15,ACCENT if g.binding_error else QUIET)
    draw_live_preview(s,g.fonts,g.settings,pygame.time.get_ticks())


def help_screen(s, fonts):
    draw_space(s)
    nav(s,"help")
    label(s,"도움말",48,110,380,52,bold=True)
    sections = (
        ("곡 선택", (("방향키","재킷 이동"), ("Enter","시작 준비 열기"), ("F8   /","곡명·아티스트 검색"), ("F","즐겨찾기"), ("왼쪽·오른쪽 Shift","분류 변경"))),
        ("시작 준비", (("Enter","게임 시작"), ("Tab","난이도 · 설정 · 모드 · 키"), ("←   →","선택한 값 변경"), ("1   2","노트 속도 조절"))),
        ("플레이", (("설정한 레인 키","노트 입력"), ("Esc","일시 정지"), ("R","결과에서 다시 하기"))),
    )
    for i,(heading,rows) in enumerate(sections):
        x = 48+i*402
        label(s,heading,x,240,370,24,ACCENT)
        for j,(key,description) in enumerate(rows):
            y = 316+j*56
            label(s,key,x,y,165,16,PAPER,True)
            label(s,description,x+170,y,210,16,QUIET)
            pygame.draw.line(s,RULE,(x,y+39),(x+372,y+39))
    label(s,"Esc   돌아가기",48,659,240,15,QUIET)


@lru_cache(maxsize=512)
def ranking_bpm(path):
    from .difficulty import _highest_bpm
    return _highest_bpm(path)


def ranking_chart_controls(g):
    count = len(g.ranking_song[3])
    start = max(0, min(g.ranking_chart_index - 3, count - 4))
    count_visible = min(4, count - start)
    width = 752 // max(1, count_visible)
    for index in range(start, start + count_visible):
        yield index, R(438 + (index-start)*width, 297, width-5, 50)


def leaderboard(g):
    s = g.screen
    draw_space(s)
    label(s, "OFFSET  /  로컬 랭킹", 38, 24, 800, 27, PAPER, True)
    middle(s, "닫기  ESC", RANK_CLOSE, 15, QUIET)
    profile = g.ranking_profile
    label(s, profile.get('nickname') or '플레이어', 650, 27, 315, 15, QUIET)
    middle(s, f"이름 변경  {profile.get('nickname_tickets', 0)}장", RANK_RENAME, 13, ACCENT)
    pygame.draw.line(s, RULE, (38, 72), (1240, 72))
    pygame.draw.rect(s, (18, 25, 48), R(26, 83, 354, 566))
    pygame.draw.rect(s, RULE, R(26, 83, 354, 566), 1)
    pygame.draw.rect(s, (72, 110, 140) if g.ranking_search_focus else RULE, RANK_SEARCH, 1)
    query = g.ranking_query + g.ranking_composition
    label(s, query or "곡명 또는 아티스트로 검색", 48, 103, 310, 15, PAPER if query else QUIET)
    label(s, f"전체 곡 {len(g.ranking_filtered)}", 39, 144, 180, 13, QUIET)
    visible = g.ranking_filtered[g.ranking_list_offset:g.ranking_list_offset+8]
    if not visible:
        middle(s, "검색 결과가 없습니다.", R(38, 180, 330, 100), 15, QUIET)
    for position, index in enumerate(visible):
        song = g.ranking_library[index]
        rect = R(38, 167+position*58, 330, 54)
        if index == g.ranking_song_index:
            pygame.draw.rect(s, (48, 58, 100), rect)
            pygame.draw.rect(s, ACCENT, (rect.x, rect.y, 3, rect.h))
        s.blit(jacket(song[5], 48, 48), (rect.x+7, rect.y+3))
        label(s, song[0], rect.x+65, rect.y+6, 255, 15, PAPER, True)
        label(s, song[1], rect.x+65, rect.y+30, 255, 12, QUIET)
    song = g.ranking_song
    pygame.draw.rect(s, (22, 29, 54), R(398, 91, 842, 190))
    pygame.draw.rect(s, RULE, R(398, 91, 842, 190), 1)
    s.blit(jacket(song[5], 154, 154), (414, 109))
    label(s, song[0], 588, 117, 625, 30, PAPER, True)
    label(s, song[1], 590, 165, 600, 17, QUIET)
    chart = song[3][g.ranking_chart_index]
    bpm = ranking_bpm(chart)
    audio = song[6][g.ranking_chart_index] or song[2]
    label(s, f"4 KEY     BPM {round(bpm) if bpm else '—'}     길이 {format_duration(audio_duration(audio))}", 590, 217, 590, 14, QUIET)
    for index, rect in ranking_chart_controls(g):
        active = index == g.ranking_chart_index
        pygame.draw.rect(s, (60, 72, 123) if active else (23, 30, 54), rect)
        pygame.draw.rect(s, ACCENT if active else RULE, rect, 1)
        level = song[9][index]
        middle(s, f"{song[7][index]}  {level if level else ''}", R(rect.x, rect.y+1, rect.w, 26), 14, ACCENT if active else PAPER)
        middle(s, song[8][index], R(rect.x+2, rect.y+27, rect.w-4, 20), 11, QUIET)
    middle(s, "‹", RANK_PREV, 24, QUIET)
    middle(s, "›", RANK_NEXT, 24, QUIET)
    label(s, f"/   랭킹  ({song[7][g.ranking_chart_index]})", 398, 357, 700, 18, PAPER)
    pygame.draw.rect(s, (35, 43, 73), R(398, 381, 842, 35))
    for value, x, width in (("순위", 410, 60), ("닉네임", 485, 270), ("점수", 780, 135), ("정확도", 930, 130), ("최대 콤보", 1080, 150)):
        label(s, value, x, 389, width, 13, QUIET)
    if g.ranking_future and g.ranking_future.done():
        try:
            g.ranking_rows = g.ranking_future.result()
            g.ranking_error = ""
        except Exception:
            g.ranking_rows = []
            g.ranking_error = "로컬 기록을 불러오지 못했습니다. R을 눌러 다시 시도하세요."
        g.ranking_future = None
    if g.ranking_future:
        middle(s, "랭킹을 불러오는 중입니다.", R(398, 420, 842, 100), 17, QUIET)
    elif g.ranking_error:
        middle(s, g.ranking_error, R(398, 420, 842, 100), 16, QUIET)
    elif not g.ranking_rows:
        middle(s, "아직 등록된 기록이 없습니다.", R(398, 420, 842, 100), 17, QUIET)
    else:
        for i, row in enumerate(g.ranking_rows[g.ranking_offset:g.ranking_offset+5], g.ranking_offset):
            y = 418 + (i-g.ranking_offset)*40
            pygame.draw.line(s, RULE, (398, y+37), (1240, y+37))
            profile = row.get("offset_profiles") or {}
            mode_text = row.get("modes") or ""
            if mode_text:
                label(s, mode_text, 485, y+24, 270, 10, QUIET)
            for value, x, width in ((str(i+1), 415, 55), (profile.get("nickname") or "플레이어", 485, 270),
                                    (f"{int(row['score']):,}", 780, 135),
                                    (f"{float(row['accuracy']):.2f}%", 930, 130),
                                    (f"{int(row['max_combo']):,}", 1080, 150)):
                label(s, value, x, y+9, width, 15, PAPER)
    label(s, g.ranking_notice or "↑ ↓ 곡 선택     ← → 난이도     마우스 휠 스크롤     R 새로고침", 40, 670, 1150, 14, ACCENT if g.ranking_notice else QUIET)


def nickname_dialog(g):
    s = g.screen
    shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 184))
    s.blit(shade, (0, 0))
    panel = R(323, 151, 634, 412)
    pygame.draw.rect(s, (19, 28, 40), panel)
    pygame.draw.rect(s, (137, 155, 174), panel, 1)
    pygame.draw.line(s, RULE, (365, 209), (516, 209), 1)
    pygame.draw.line(s, RULE, (764, 209), (915, 209), 1)
    middle(s, "닉네임 변경" if g.nickname_change else "닉네임 설정", R(515, 184, 250, 50), 29, PAPER, True)
    middle(s, "랭킹에 표시할 이름을 입력해 주세요", R(355, 253, 570, 35), 18, QUIET)
    pygame.draw.rect(s, (13, 22, 33), NICKNAME_INPUT, border_radius=4)
    pygame.draw.rect(s, ACCENT, NICKNAME_INPUT, 2, border_radius=4)
    text = g.nickname_text + g.nickname_composition
    if not text:
        label(s, "닉네임 입력", 390, 329, 380, 20, QUIET)
    else:
        label(s, text + ("|" if pygame.time.get_ticks() // 500 % 2 == 0 and not g.nickname_composition else ""), 390, 329, 380, 22, PAPER)
    label(s, f"{len(g.nickname_text)} / 20", 824, 333, 68, 16, QUIET)
    status = "등록 중입니다..." if g.nickname_future else g.nickname_message
    if status:
        color = (235, 153, 145) if g.nickname_message and not g.nickname_future else ACCENT
        middle(s, status, R(350, 388, 580, 50), 17, color)
    pygame.draw.rect(s, (40, 50, 63), NICKNAME_CANCEL, border_radius=3)
    pygame.draw.rect(s, (113, 130, 148), NICKNAME_CANCEL, 1, border_radius=3)
    pygame.draw.rect(s, (160, 202, 220) if not g.nickname_future else (83, 108, 125), NICKNAME_CONFIRM, border_radius=3)
    middle(s, "취소", NICKNAME_CANCEL, 19, PAPER)
    middle(s, "확인", NICKNAME_CONFIRM, 19, (15, 25, 35), True)

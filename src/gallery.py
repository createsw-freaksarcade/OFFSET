"""Album-gallery menu layout in the game's logical 1280 x 720 canvas."""
from functools import lru_cache
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from math import exp, floor
from time import perf_counter

from PIL import Image, ImageFilter, ImageOps

from .rendering import pygame, SCALE, Surface
from .ui import ui_font, fitted, fitted_centered, rank_for_accuracy
from .ui import SETTING_CATEGORIES, SETTING_GROUPS, SETTING_INFO, SETTING_HINTS, draw_live_preview
from .audio_info import audio_duration, format_duration

BG = (16, 20, 24)
PAPER = (245, 242, 234)
QUIET = (174, 176, 176)
ACCENT = (255, 161, 83)
RULE = (62, 76, 81)
SEA_GLASS = (151, 209, 196)
R = pygame.Rect
FILTERS = (("ALL", "전체"), ("FAVORITE", "즐겨찾기"), ("RECENT", "최근"),
           ("DIFFICULTY", "난이도"), ("RANK", "랭크"))
SEEK = R(48, 530, 790, 20)
TRANSPORT = [R(1010 + i * 63, 488, 58, 64) for i in range(3)]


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


def title_rect(i):
    return R(36 + i * 308, 588, 288, 110)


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
    art = _jacket(path, 1280, 574, backdrop=True)
    shade = pygame.Surface((1280, 574), pygame.SRCALPHA)
    for y in range(574):
        alpha = round(213 * (max(0, y - 260) / 313) ** 1.4 + 55 * max(0, 1-y/95))
        pygame.draw.rect(shade, (0, 0, 0, alpha), (0, y, 1280, 2))
    art.blit(shade, (0, 0))
    return art


def title(g, songs, hover):
    s = g.screen
    song = songs[g.title_song_index]
    s.fill(BG)
    s.blit(title_art(song[5]), (0, 0))
    label(s, "O F F S E T   /", 48, 28, 250, 19, bold=True)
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
    for i, name in enumerate(("플레이", "설정", "도움말", "종료")):
        rect = title_rect(i)
        active = i == (g.title_selection if hover is None else hover)
        middle(s, name, rect, 35 if active else 27, PAPER if active else QUIET, active)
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
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="album-art")
        self.pending = {}
        self.ready = OrderedDict()

    def prepare(self, paths):
        wanted = dict.fromkeys(paths)
        for path, future in list(self.pending.items()):
            if path not in wanted and future.cancel():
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
                if len(self.ready) > 64:
                    self.ready.popitem(last=False)
                if perf_counter() >= deadline:
                    break
        for path in wanted:
            if path in self.ready:
                self.ready.move_to_end(path)
            elif path not in self.pending:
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
    for pos, _, rect in cells(g):
        yield ("song", pos), rect.clip(GRID)
    for i, name in enumerate(("previous", "next", "favorite", "diff_prev", "diff_next", "play")):
        yield (name, None), (R(49, 663, 55, 37), R(108, 663, 55, 37), R(507, 575, 45, 50),
                             R(878, 584, 46, 49), R(1060, 584, 46, 49), R(1122, 577, 114, 65))[i]


def songs(g, library):
    s = g.screen
    s.fill(BG)
    label(s, "O F F S E T   /", 48, 30, 150, 18, bold=True)
    captions = dict(FILTERS)
    labels = {"import": "곡 추가", "search": "검색",
              "settings": "설정", "updates": "업데이트", "help": "도움말",
              "previous": "↑", "next": "↓", "favorite": "★" if g.song_key() in g.favorites else "☆",
              "diff_prev": "‹", "diff_next": "›", "play": "시작  ›"}
    if not g.gallery_empty:
        visible = list(cells(g))
        paths = [library[idx][5] for _, idx, _ in visible]
        first = floor(g.gallery_row)
        for row in (first + 2, first - 1, first + 3):
            paths.extend(library[idx][5] for _, idx, _ in row_slots(g, row))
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
                pygame.draw.rect(s, SEA_GLASS, rect.inflate(6, 6), 2)
                x, y = rect.right-5, rect.top+5
                pygame.draw.polygon(s, PAPER, ((x-24,y),(x,y),(x,y+24)))
                pygame.draw.circle(s, BG, (x-7,y+7), 3)
        s.set_clip(previous_clip)
    for (action, value), rect in gallery_controls(g):
        if action in MENU_KEYS:
            shortcut_label(s,action,labels[action],rect, SEA_GLASS if action == "import" else PAPER)
        elif action != "song":
            active = action == "filter" and value == g.song_filter
            if action == "play":
                pygame.draw.rect(s, PAPER, rect)
            middle(s, captions[value] if action == "filter" else labels[action], rect,
                   22 if action in ("play","previous","next","diff_prev","diff_next","favorite") else 15,
                   BG if action == "play" else ACCENT if active or action == "favorite" else PAPER)
            if active:
                pygame.draw.line(s, ACCENT, (rect.x+16, rect.bottom), (rect.right-16, rect.bottom), 2)
    if g.gallery_empty:
        caption = "즐겨찾기에 추가한 곡이 없습니다" if g.song_filter == "FAVORITE" else "최근 플레이한 곡이 없습니다"
        middle(s,caption,R(120,220,1040,200),26)
        return
    pygame.draw.line(s, RULE, (48, 553), (1234, 553))
    song = g.current_song
    label(s, song[0], 48, 566, 450, 30, bold=True)
    label(s, g.current_artist, 49, 612, 475, 17, QUIET)
    label(s, "최고 기록", 570, 573, 140, 13, QUIET)
    label(s, f"{g.record.score:,}   {rank_for_accuracy(g.record.accuracy, g.record.score > 0)}", 570, 600, 225, 23)
    label(s, f"{g.record.accuracy:.2f}%", 571, 635, 190, 14, QUIET)
    label(s, "난이도", 926, 563, 118, 13, QUIET)
    middle(s, f"{g.difficulty_name}  {song[9][g.difficulty_index]}", R(923,584,138,49), 19, ACCENT, True)
    count = len(g.visible_song_indices)
    pos = g.song_target_index % count
    label(s, f"{pos+1} / {count}곡", 175, 671, 100, 15, QUIET)
    holds, _ = g.chart_feature_cache.get(g.current_chart_path, (0,0))
    meta = f"{format_duration(audio_duration(g.current_audio))}    ·    일반 {len(g.chart)-holds:,}    홀드 {holds:,}    ·    속도 {g.settings.note_speed:.1f}"
    label(s, meta, 430, 672, 590, 15, QUIET)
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


def result(s, fonts, state, title="", artist="", difficulty="", art_path=None, failed=False):
    s.fill(BG)
    label(s, "O F F S E T   /   게임 결과", 48, 28, 420, 18)
    grade = "F" if failed else rank_for_accuracy(state.accuracy, state.total_value > 0)
    art = grade_art(art_path, grade)
    s.blit(art, art.get_rect(center=(270,350)))
    label(s, title, 522, 101, 684, 33, bold=True)
    label(s, f"{artist}   /   {difficulty}", 524, 156, 670, 17, QUIET)
    label(s, f"{state.score:06,d}", 515, 188, 669, 89)
    label(s, f"정확도   {state.accuracy:.2f}%       최대 콤보   {state.best_combo:,}", 524, 326, 675, 22)
    pygame.draw.line(s, RULE, (522, 387), (1218,387))
    for i,(name,value) in enumerate(state.counts.items()):
        x = 524 + i % 4 * 174
        y = 410 + i // 4 * 82
        label(s,name,x,y,168,14,QUIET)
        label(s,f"{value:,}",x,y+21,168,24,ACCENT if i==0 else PAPER)
    for rect, name in ((R(503,632,347,58),"곡 선택"),(R(853,632,365,58),"다시 하기")):
        pygame.draw.line(s, RULE, rect.topleft, rect.topright)
        middle(s,name,rect,20)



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
    s.fill(BG)
    nav(s, "settings")
    label(s, "설정", 44, 78, 650, 31, bold=True)
    keys = SETTING_GROUPS[SETTING_CATEGORIES[g.setting_category]]
    for kind,i,rect in setting_controls(g.setting_category):
        if kind == "category":
            active = i == g.setting_category
            middle(s,SETTING_CATEGORIES[i],rect,19,ACCENT if active else PAPER,active)
            if active: pygame.draw.line(s,ACCENT,rect.bottomleft,rect.bottomright,2)
            continue
        key = keys[i]
        name, get_value = SETTING_INFO[key]
        active = i == g.setting_index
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
    s.fill(BG)
    nav(s,"help")
    label(s,"도움말",48,110,380,52,bold=True)
    sections = (
        ("곡 선택", (("방향키","재킷 이동"), ("[   ]","난이도 변경"), ("F8   /","곡명·아티스트 검색"), ("F","즐겨찾기"), ("왼쪽·오른쪽 Shift","분류 변경"))),
        ("시작 준비", (("Enter","시작 준비 열기"), ("Tab","설정 · 모드 · 키 설정"), ("←   →","선택한 값 변경"), ("1   2","노트 속도 조절"))),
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

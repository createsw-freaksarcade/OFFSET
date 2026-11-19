"""Render UI proposal images only. This file is not used by the game."""

import os
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame

from src.config import SONGS


pygame.init()
pygame.display.set_mode((1, 1))
OUT = Path(__file__).resolve().parent
W, H = 1280, 720
BG = (12, 16, 22)
PANEL = (22, 28, 36)
PANEL2 = (27, 35, 45)
LINE = (66, 77, 91)
WHITE = (239, 243, 246)
MUTED = (148, 160, 174)
BLUE = (88, 143, 210)
GREEN = (125, 175, 145)
YELLOW = (191, 168, 105)
PINK = (190, 119, 137)


def font(size, bold=False):
    return pygame.font.SysFont("malgungothic", size, bold=bold)


def txt(s, value, x, y, size=18, color=WHITE, bold=False, width=None):
    f = font(size, bold)
    if width:
        while f.size(value)[0] > width and size > 11:
            size -= 1
            f = font(size, bold)
    s.blit(f.render(value, True, color), (x, y))


def box(s, rect, color=PANEL, radius=12, border=None):
    pygame.draw.rect(s, color, rect, border_radius=radius)
    if border:
        pygame.draw.rect(s, border, rect, 1, border_radius=radius)


def cover(s, path, rect, radius=8):
    image = pygame.image.load(str(path)).convert()
    factor = max(rect.w / image.get_width(), rect.h / image.get_height())
    scaled = pygame.transform.smoothscale(image, (round(image.get_width() * factor), round(image.get_height() * factor)))
    crop = pygame.Surface(rect.size)
    crop.blit(scaled, ((rect.w - scaled.get_width()) // 2, (rect.h - scaled.get_height()) // 2))
    pygame.draw.rect(crop, (255, 255, 255), crop.get_rect(), 1, border_radius=radius)
    s.blit(crop, rect.topleft)


def background(s):
    for y in range(H):
        v = round(y / H * 9)
        pygame.draw.line(s, (BG[0] + v, BG[1] + v, BG[2] + v), (0, y), (W, y))


def header(s, selected):
    pygame.draw.rect(s, (16, 21, 28), (0, 0, W, 65))
    pygame.draw.line(s, LINE, (0, 64), (W, 64), 1)
    pygame.draw.polygon(s, BLUE, [(35, 43), (47, 22), (59, 22), (47, 43)])
    pygame.draw.polygon(s, WHITE, [(52, 43), (64, 22), (76, 22), (64, 43)])
    txt(s, "4K RHYTHM", 91, 20, 22, WHITE, True)
    pygame.draw.line(s, LINE, (280, 17), (280, 48), 1)
    for i, item in enumerate(("곡 선택", "설정", "기록", "도움말")):
        x = 355 + i * 145
        txt(s, item, x, 22, 18, WHITE if item == selected else MUTED, item == selected)
        if item == selected:
            pygame.draw.rect(s, BLUE, (x - 4, 60, 77, 4))
    txt(s, "F11  전체 창 모드", 1087, 24, 13, MUTED)


def footer(s, left, right):
    pygame.draw.rect(s, (15, 20, 27), (0, 668, W, 52))
    pygame.draw.line(s, LINE, (0, 668), (W, 668), 1)
    txt(s, left, 37, 685, 16, WHITE, True)
    txt(s, right, 872, 686, 15, MUTED)


def main_screen():
    s = pygame.Surface((W, H))
    background(s)
    header(s, "곡 선택")
    box(s, (27, 88, 414, 560), (20, 26, 34), 13, LINE)
    cover(s, SONGS[2][5], pygame.Rect(45, 106, 378, 352))
    txt(s, "NOW SELECTED", 46, 476, 12, BLUE, True)
    txt(s, "GHOST", 46, 496, 36, WHITE, True)
    txt(s, "Camellia", 48, 541, 19, MUTED)
    pygame.draw.line(s, LINE, (46, 579), (422, 579), 1)
    for x, label, value in ((47, "BEST SCORE", "96,420"), (187, "ACCURACY", "96.42%"), (321, "SPEED", "12.0")):
        txt(s, label, x, 591, 12, MUTED, True)
        txt(s, value, x, 610, 21, WHITE, True)
    txt(s, "LIBRARY", 480, 89, 13, BLUE, True)
    txt(s, "곡 선택", 480, 108, 29, WHITE, True)
    txt(s, "09 TRACKS   /   4 KEY", 1087, 115, 13, MUTED, True)
    pygame.draw.line(s, LINE, (480, 147), (1243, 147), 1)

    def row(y, index, title, artist, selected=False):
        rect = pygame.Rect(480 if selected else 502, y, 762 if selected else 740, 174 if selected else 91)
        box(s, rect, PANEL2 if selected else PANEL, 12, BLUE if selected else LINE)
        if selected: pygame.draw.rect(s, BLUE, (rect.x, y + 18, 5, rect.h - 36), border_radius=2)
        thumb = pygame.Rect(rect.x + 17, y + (17 if selected else 12), 138 if selected else 67, 138 if selected else 67)
        cover(s, SONGS[index][5], thumb)
        x = thumb.right + 22
        txt(s, title, x, y + (18 if selected else 19), 29 if selected else 20, WHITE if selected else MUTED, selected, rect.right - x - 22)
        if selected:
            txt(s, artist, x, y + 58, 18, MUTED)
            txt(s, "BEST  96,420", x, y + 90, 14, WHITE, True)
            txt(s, "RANK  A", x + 177, y + 90, 14, MUTED, True)
            txt(s, "ACC  96.42%", x + 280, y + 90, 14, MUTED, True)
            for i, (label, c) in enumerate((("EASY", GREEN), ("NORMAL", (110, 173, 185)), ("HARD", BLUE), ("EXTREME", PINK))):
                b = pygame.Rect(x + i * 106, y + 125, 100, 34)
                box(s, b, c if i == 2 else (20, 26, 34), 5, c)
                txt(s, label, b.x + (25 if len(label) <= 4 else 13), b.y + 7, 15, WHITE if i == 2 else c, True)
        else:
            txt(s, artist, x, y + 50, 14, (113, 125, 139))

    row(163, 1, SONGS[1][0], SONGS[1][1])
    row(267, 2, SONGS[2][0], SONGS[2][1], True)
    row(453, 3, SONGS[3][0], SONGS[3][1])
    box(s, (502, 555, 740, 91), PANEL, 12, LINE)
    cover(s, SONGS[4][5], pygame.Rect(519, 567, 67, 67))
    txt(s, SONGS[4][0], 608, 575, 20, MUTED, width=600)
    txt(s, SONGS[4][1], 608, 605, 14, (113, 125, 139))
    footer(s, "ENTER  연주 시작      1 / 2  속도", "↑ ↓  곡 선택       ← →  난이도")
    pygame.image.save(s, str(OUT / "main_proposal.png"))


def settings_screen():
    s = pygame.Surface((W, H))
    background(s)
    header(s, "설정")
    txt(s, "OPTIONS", 37, 91, 13, BLUE, True)
    txt(s, "설정", 37, 110, 29, WHITE, True)
    box(s, (28, 162, 209, 459), PANEL, 12, LINE)
    for i, label in enumerate(("인게임", "노트", "키 설정", "소리", "화면")):
        y = 178 + i * 85
        if i == 1:
            box(s, (39, y, 187, 65), (35, 48, 63), 8)
            pygame.draw.rect(s, BLUE, (39, y + 11, 4, 43), border_radius=2)
        txt(s, f"0{i+1}", 59, y + 21, 14, BLUE if i == 1 else (102, 115, 130), True)
        txt(s, label, 91, y + 17, 21, WHITE if i == 1 else MUTED, i == 1)
    txt(s, "NOTE / DISPLAY", 270, 91, 13, BLUE, True)
    txt(s, "노트 설정", 270, 110, 29, WHITE, True)
    txt(s, "플레이 중 보이는 노트와 판정 위치를 조절합니다.", 270, 151, 15, MUTED)

    items = (
        ("노트 속도", "12.0", "0.1 단위 · 최대 40.0"),
        ("프리뷰 노트", "바", "오른쪽 화면에 한 종류만 표시"),
        ("일반 노트", "바", "인게임 노트 모양"),
        ("롱노트", "일반 노트와 동일", "머리와 끝의 모양"),
        ("원형 노트 크기", "100%", ""),
        ("바 노트 두께", "100%", ""),
    )
    for i, (label, value, hint) in enumerate(items):
        y = 203 + i * 72
        box(s, (270, y, 566, 62), (32, 43, 56) if i == 0 else PANEL, 8, BLUE if i == 0 else (45, 54, 65))
        txt(s, label, 290, y + 9, 18, WHITE, True)
        if hint: txt(s, hint, 290, y + 35, 12, MUTED)
        txt(s, "‹", 655, y + 17, 23, MUTED)
        txt(s, value, 689, y + 16, 17, WHITE, True, 105)
        txt(s, "›", 808, y + 17, 23, MUTED)

    # Right-hand preview uses the game's 360 x 720 lane size.
    lane = pygame.Rect(882, 0, 360, 720)
    pygame.draw.rect(s, (6, 9, 13), lane)
    pygame.draw.line(s, (113, 128, 145), lane.topleft, lane.bottomleft, 2)
    pygame.draw.line(s, (113, 128, 145), lane.topright, lane.bottomright, 2)
    txt(s, "LIVE PREVIEW", 902, 92, 13, BLUE, True)
    for x, y in ((927, 259), (1017, 199), (1107, 323), (1197, 147), (927, 442), (1107, 520)):
        box(s, (x - 39, y - 14, 78, 28), WHITE, 5)
    for x in (927, 1017, 1107, 1197):
        pygame.draw.rect(s, WHITE, (x, 625, 78, 28), 2, border_radius=5)
    for i, key in enumerate(("W", "E", "I", "O")):
        txt(s, key, 923 + i * 90, 680, 16, MUTED, True)
    txt(s, "1 : 1 LANE", 1128, 92, 12, MUTED, True)
    pygame.draw.rect(s, (15, 20, 27), (0, 668, 882, 52))
    pygame.draw.line(s, LINE, (0, 668), (882, 668), 1)
    txt(s, "TAB  분류 이동      ↑ ↓  항목 선택", 37, 685, 15, WHITE, True)
    txt(s, "← →  조절       ESC  돌아가기", 490, 685, 14, MUTED)
    pygame.image.save(s, str(OUT / "settings_proposal.png"))


if __name__ == "__main__":
    main_screen()
    settings_screen()
    print(OUT / "main_proposal.png")
    print(OUT / "settings_proposal.png")

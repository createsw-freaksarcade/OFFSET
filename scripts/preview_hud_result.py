"""Render visual proposals for the play HUD, results, and chart carousel."""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "design_previews"
OUT.mkdir(exist_ok=True)
pygame.init()
pygame.display.set_mode((1, 1))
S = pygame.Surface((1280, 720))
font = lambda n, bold=False: pygame.font.SysFont("malgungothic", n, bold=bold)
WHITE = (241, 243, 246)
MUTED = (147, 157, 172)
BLUE = (48, 131, 238)
COLORS = {"PERFECT": (112, 191, 245), "GREAT": (124, 211, 180), "GOOD": (225, 197, 112), "BAD": (229, 151, 111), "MISS": (215, 105, 115)}

def text(label, x, y, size, color=WHITE, bold=False):
    S.blit(font(size, bold).render(label, True, color), (x, y))

def box(rect, fill, border=(67, 77, 91), radius=10):
    pygame.draw.rect(S, fill, rect, border_radius=radius)
    pygame.draw.rect(S, border, rect, 1, border_radius=radius)

def save(name):
    pygame.image.save(S, OUT / name)

# In-game HUD
S.fill((15, 19, 25))
pygame.draw.rect(S, (28, 34, 42), (0, 0, 1280, 720))
for y in range(0, 720, 70):
    pygame.draw.line(S, (35, 42, 51), (0, y), (1280, y), 1)
pygame.draw.rect(S, (4, 6, 9), (460, 0, 360, 720))
pygame.draw.line(S, (105, 116, 130), (460, 0), (460, 720), 2)
pygame.draw.line(S, (105, 116, 130), (820, 0), (820, 720), 2)
for x, y in ((505, 200), (685, 270), (595, 470)):
    pygame.draw.rect(S, WHITE, (x - 33, y, 66, 14), border_radius=6)
for x in (505, 595, 685, 775):
    pygame.draw.rect(S, WHITE, (x - 33, 633, 66, 15), 2, border_radius=6)
text("PERFECT", 579, 320, 25, COLORS["PERFECT"], True)
text("128", 620, 359, 21, WHITE, True)
text("00076,420", 1010, 24, 31, WHITE, True)
text("98.74%", 1125, 72, 22)
pygame.draw.rect(S, (27, 35, 44), (822, 0, 10, 715))
pygame.draw.rect(S, (101, 190, 163), (822, 202, 10, 513))
text("Retry Now", 30, 667, 16, MUTED, True)
text("02:11 / 03:42", 1125, 667, 15, MUTED)
pygame.draw.rect(S, (50, 58, 69), (0, 715, 1280, 5))
pygame.draw.rect(S, BLUE, (0, 715, 755, 5))
save("hud_proposal.png")

# Result screen
S.fill((12, 17, 23))
text("PLAY RESULT", 64, 40, 15, BLUE, True)
text("연주 결과", 64, 67, 38, WHITE, True)
text("FREEDOM DiVE", 68, 126, 24, WHITE, True)
text("xi    ·    HYPER", 69, 159, 17, MUTED)
pygame.draw.line(S, (67, 77, 91), (64, 203), (1216, 203), 1)
box((64, 229, 699, 232), (21, 27, 35))
text("SCORE", 92, 254, 14, MUTED, True)
text("096,837", 89, 277, 57, WHITE, True)
text("ACCURACY", 94, 366, 14, MUTED, True)
text("96.92%", 94, 386, 33, (116, 196, 213), True)
pygame.draw.line(S, (67, 77, 91), (387, 366), (387, 425), 1)
text("MAX COMBO", 416, 366, 14, MUTED, True)
text("539", 416, 386, 33, WHITE, True)
box((783, 229, 433, 232), (21, 27, 35))
text("JUDGEMENTS", 810, 255, 14, MUTED, True)
for i, (name, value) in enumerate(zip(COLORS, (412, 95, 21, 8, 3))):
    y = 291 + i * 31
    pygame.draw.circle(S, COLORS[name], (818, y + 8), 4)
    text(name, 835, y - 3, 17, WHITE, True)
    text(str(value), 1120, y - 3, 17, COLORS[name], True)
box((64, 484, 1152, 119), (21, 27, 35))
text("판정 분포", 91, 507, 16, WHITE, True)
values = (412, 95, 21, 8, 3)
x = 91
for (name, color), value in zip(COLORS.items(), values):
    width = max(7, round(1098 * value / sum(values)))
    pygame.draw.rect(S, color, (x, 550, width - 3, 18), border_radius=3)
    x += width
text("ENTER  곡 선택으로", 1017, 658, 18, MUTED, True)
save("result_proposal.png")

# Difficulty proposal, in the existing song-select card.
from src.config import SONGS
from src.records import SongRecord
from src.ui import draw_song_select
draw_song_select(S, {}, SongRecord(), 3.0, 2, SONGS, 2, 2.0, 1456)
box((1094, 392, 73, 34), (30, 39, 51), (100, 116, 134), 5)
text("+2  ›", 1107, 398, 16, WHITE, True)
save("difficulty_proposal.png")
print(OUT)

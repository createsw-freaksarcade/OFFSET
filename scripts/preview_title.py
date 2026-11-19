"""Preview the initial title screen before it is connected to the game."""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.config import SONGS
from src.ui import draw_art, draw_background, fitted, ui_font

OUT = ROOT / "design_previews"
OUT.mkdir(exist_ok=True)
pygame.init()
pygame.display.set_mode((1, 1))
screen = pygame.Surface((1280, 720))
draw_background(screen)

# Wide cover art and angled panels give the first screen a distinct identity.
art = pygame.Surface((800, 720))
draw_art(art, art.get_rect(), True, image_path=SONGS[0][5])
art.set_alpha(150)
screen.blit(art, (480, 0))
shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
shade.fill((3, 7, 12, 115))
screen.blit(shade, (0, 0))
pygame.draw.polygon(screen, (10, 15, 23), [(0, 0), (635, 0), (493, 720), (0, 720)])
pygame.draw.polygon(screen, (18, 26, 37), [(523, 0), (551, 0), (409, 720), (381, 720)])
pygame.draw.polygon(screen, (47, 128, 235), [(551, 0), (560, 0), (418, 720), (409, 720)])
for x in (78, 94):
    pygame.draw.polygon(screen, (56, 142, 244) if x == 78 else (243, 246, 249), [(x, 107), (x + 28, 67), (x + 43, 67), (x + 15, 107)])
screen.blit(ui_font(16, True).render("RHYTHM SYSTEM / 04 KEY", True, (115, 157, 208)), (78, 139))
screen.blit(ui_font(58, True).render("4K", True, (244, 246, 249)), (75, 170))
screen.blit(ui_font(39, True).render("RHYTHM", True, (244, 246, 249)), (197, 186))
screen.blit(ui_font(15, True).render("MANIA STYLE RHYTHM GAME", True, (141, 157, 178)), (80, 244))
pygame.draw.line(screen, (83, 145, 215), (80, 285), (457, 285), 2)

items = (("PLAY", "곡 선택"), ("SETTINGS", "환경 설정"), ("RECORDS", "플레이 기록"), ("HELP", "도움말"), ("EXIT", "종료"))
for index, (label, detail) in enumerate(items):
    y = 311 + index * 54
    selected = index == 0
    if selected:
        pygame.draw.polygon(screen, (41, 82, 130), [(78, y), (443, y), (428, y + 43), (78, y + 43)])
        pygame.draw.line(screen, (86, 163, 244), (78, y), (443, y), 2)
    screen.blit(ui_font(21, True).render(label, True, (246, 248, 251) if selected else (177, 188, 202)), (99, y + 9))
    screen.blit(ui_font(14, True).render(detail, True, (190, 213, 235) if selected else (115, 131, 148)), (305, y + 14))

pygame.draw.polygon(screen, (12, 18, 26), [(806, 496), (1248, 496), (1216, 644), (774, 644)])
pygame.draw.line(screen, (95, 153, 224), (807, 496), (1248, 496), 2)
pygame.draw.rect(screen, (59, 143, 239), (842, 525, 4, 80), border_radius=2)
screen.blit(ui_font(11, True).render("TITLE SCREEN BGM", True, (107, 171, 243)), (864, 522))
fitted(screen, SONGS[0][0], ui_font(28, True), 864, 542, 300)
fitted(screen, SONGS[0][1], ui_font(15), 865, 578, 280, (184, 196, 210))
screen.blit(ui_font(12, True).render("●  PREVIEW PLAYING", True, (151, 214, 183)), (865, 610))

pygame.draw.rect(screen, (15, 20, 27), (0, 668, 1280, 52))
pygame.draw.line(screen, (66, 77, 91), (0, 668), (1280, 668), 1)
screen.blit(ui_font(15, True).render("↑ ↓  선택       ENTER  확인", True, (220, 225, 232)), (78, 686))
screen.blit(ui_font(14).render("F11  전체 창 모드", True, (148, 160, 174)), (1061, 686))
pygame.image.save(screen, OUT / "title_proposal.png")

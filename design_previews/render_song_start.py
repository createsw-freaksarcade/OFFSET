"""Render a song-start design preview; this is not connected to gameplay."""

import os
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame
from PIL import Image

from src.config import SONGS


pygame.init()
pygame.display.set_mode((1, 1))
OUT = Path(__file__).resolve().parent
W, H = 1280, 720
song = SONGS[2]
photo = pygame.image.load(str(song[5])).convert()
cover = pygame.transform.smoothscale(photo, (290, 290))
background = pygame.transform.smoothscale(photo, (W, H))
menu = pygame.image.load(str(OUT / "applied_main.png")).convert()


def font(size, bold=False):
    return pygame.font.SysFont("malgungothic", size, bold=bold)


def centered(surface, value, y, size, color=(239, 243, 246), bold=False):
    image = font(size, bold).render(value, True, color)
    surface.blit(image, image.get_rect(center=(W // 2, y)))


def frame(progress):
    surface = pygame.Surface((W, H))
    surface.blit(background, (0, 0))
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((7, 12, 19, 224))
    surface.blit(dim, (0, 0))
    pygame.draw.rect(surface, (88, 143, 210), (44, 39, 4, 27))
    title = font(19, True).render("4K RHYTHM", True, (239, 243, 246))
    surface.blit(title, (63, 39))
    pygame.draw.line(surface, (91, 107, 125), (44, 79), (1236, 79), 1)
    top = font(13, True).render("NOW PLAYING", True, (122, 166, 218))
    surface.blit(top, (44, 104))
    position = round(165 + (1 - progress) * 19)
    size = round(248 + progress * 20)
    art = pygame.transform.smoothscale(cover, (size, size))
    x = (W - size) // 2
    pygame.draw.rect(surface, (0, 0, 0), (x + 9, position + 13, size, size), border_radius=9)
    surface.blit(art, (x, position))
    pygame.draw.rect(surface, (235, 240, 244), (x, position, size, size), 2, border_radius=6)
    pygame.draw.line(surface, (109, 125, 143), (490, 474), (790, 474), 1)
    centered(surface, song[0], 518 + (1 - progress) * 12, 38, bold=True)
    centered(surface, song[1], 563 + (1 - progress) * 12, 20, (165, 178, 193))
    badge = pygame.Rect(571, 603, 138, 37)
    pygame.draw.rect(surface, (26, 40, 58), badge, border_radius=6)
    pygame.draw.rect(surface, (88, 143, 210), badge, 1, border_radius=6)
    centered(surface, "HARD  ·  4K", 621, 15, bold=True)
    pygame.draw.line(surface, (55, 65, 77), (390, 670), (890, 670), 2)
    pygame.draw.line(surface, (120, 168, 220), (390, 670), (390 + round(500 * progress), 670), 2)
    return surface


def composite(t):
    # 0-0.35 s: menu fades into the intro. 1.3-1.7 s: intro fades out.
    progress = min(1.0, max(0.0, (t - .12) / .65))
    surface = frame(progress)
    if t < .35:
        old = menu.copy()
        old.set_alpha(round(255 * (1 - t / .35)))
        surface.blit(old, (0, 0))
    if t > 1.3:
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, round(255 * min(1, (t - 1.3) / .4))))
        surface.blit(overlay, (0, 0))
    return surface


pygame.image.save(frame(1.0), str(OUT / "song_start_proposal.png"))
frames = []
for index in range(34):
    surface = composite(index / 20)
    small = pygame.transform.smoothscale(surface, (640, 360))
    raw = pygame.image.tostring(small, "RGB")
    frames.append(Image.frombytes("RGB", (640, 360), raw).quantize(colors=128))
frames[0].save(OUT / "song_start_proposal.gif", save_all=True, append_images=frames[1:], duration=50, loop=0, optimize=True)
print(OUT / "song_start_proposal.png")
print(OUT / "song_start_proposal.gif")

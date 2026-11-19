"""Preview the song-title marquee during the 3-2-1 countdown."""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.game import RhythmGame
from src.ui import ui_font

OUT = ROOT / "design_previews"
OUT.mkdir(exist_ok=True)
game = RhythmGame()
game.mode = "countdown"
font = ui_font(39, True)
title = game.current_song[0]
image = font.render(title, True, (245, 245, 245))
strip = pygame.Rect(0, 120, 1280, 77)

canvas = pygame.Surface((1920, 410))
canvas.fill((11, 15, 21))
for index, progress in enumerate((.2, .5, .8)):
    game.countdown_start = pygame.time.get_ticks() - (index * 1000 + 500)
    game.draw_countdown()
    frame = game.screen.copy()
    pygame.draw.rect(frame, (2, 4, 7), strip)
    pygame.draw.line(frame, (84, 92, 105), (0, 120), (1280, 120), 1)
    pygame.draw.line(frame, (84, 92, 105), (0, 196), (1280, 196), 1)
    previous = frame.get_clip()
    frame.set_clip(strip)
    x = round(-image.get_width() + (1280 + image.get_width()) * progress)
    frame.blit(image, (x, 134))
    frame.set_clip(previous)
    canvas.blit(pygame.transform.smoothscale(frame, (640, 360)), (index * 640, 0))
    label = ui_font(16, True).render(("3초", "2초", "1초")[index], True, (240, 242, 246))
    canvas.blit(label, (index * 640 + 20, 373))
pygame.image.save(canvas, OUT / "countdown_title_proposal.png")

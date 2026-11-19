"""Storyboard for the revised clear and fail transitions."""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.game import RhythmGame
from src.ui import draw_result, ui_font

OUT = ROOT / "design_previews"
OUT.mkdir(exist_ok=True)
game = RhythmGame()
game.mode = "lead_in"
game.draw_lead_in()
base = game.screen.copy()
game.score_state.score = 92350
game.score_state.total_value = 1000
game.score_state.hit_value = 940
game.score_state.best_combo = 430
game.score_state.counts.update(PERFECT=380, GREAT=40, GOOD=7, BAD=2, MISS=1)
result = pygame.Surface((1280, 720))
draw_result(result, game.fonts, game.score_state, game.current_song[0], game.current_song[1], game.difficulty_name)

canvas = pygame.Surface((1920, 820))
canvas.fill((11, 15, 21))

def frame(row, col, kind, phase):
    image = base.copy()
    accent = (215, 105, 115) if kind == "fail" else (112, 191, 245)
    word = "FAILED" if kind == "fail" else "CLEAR"
    if phase == 0:
        if kind == "fail":
            pygame.draw.rect(image, accent, (822, 0, 10, 715))
        else:
            pygame.draw.rect(image, accent, (0, 715, 1280, 5))
        shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
        shade.fill((*accent, 25))
        image.blit(shade, (0, 0))
    elif phase == 1:
        shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
        shade.fill((1, 4, 8, 120))
        image.blit(shade, (0, 0))
        pygame.draw.rect(image, (15, 20, 27), (0, 0, 300, 720))
        pygame.draw.rect(image, (15, 20, 27), (980, 0, 300, 720))
        text = ui_font(45, True).render(word, True, accent)
        image.blit(text, text.get_rect(center=(640, 340)))
        pygame.draw.line(image, accent, (508, 379), (772, 379), 2)
    else:
        image.blit(result, (0, 0))
        text = ui_font(17, True).render(word, True, accent)
        image.blit(text, text.get_rect(center=(640, 184)))
    canvas.blit(pygame.transform.smoothscale(image, (640, 360)), (col * 640, row * 410))
    title = ("체력 0", "암전 + FAILED", "게임 결과") if kind == "fail" else ("곡 완료", "암전 + CLEAR", "게임 결과")
    label = ui_font(17, True).render(f"{col+1:02}  {title[col]}", True, (241, 243, 247))
    canvas.blit(label, (col * 640 + 18, row * 410 + 374))

for row, kind in enumerate(("fail", "clear")):
    for col in range(3):
        frame(row, col, kind, col)
pygame.image.save(canvas, OUT / "finish_transitions_proposal.png")

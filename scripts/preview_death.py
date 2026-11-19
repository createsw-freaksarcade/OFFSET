"""Three-frame preview of the health-zero transition."""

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
width, height = 640, 360
canvas = pygame.Surface((width * 3, height + 65))
canvas.fill((11, 15, 21))

def caption(index: int, title: str, detail: str) -> None:
    x = index * width + 18
    canvas.blit(ui_font(17, True).render(title, True, (238, 241, 245)), (x, 371))
    canvas.blit(ui_font(13).render(detail, True, (151, 163, 177)), (x, 396))

# 0–0.18s: freeze notes, health line flashes red, short FAILED label.
frame = base.copy()
pygame.draw.rect(frame, (204, 76, 89), (822, 0, 10, 715))
shade = pygame.Surface((1280, 720), pygame.SRCALPHA)
shade.fill((42, 9, 15, 55))
frame.blit(shade, (0, 0))
label = ui_font(34, True).render("FAILED", True, (226, 107, 118))
frame.blit(label, label.get_rect(center=(640, 344)))
canvas.blit(pygame.transform.smoothscale(frame, (width, height)), (0, 0))
caption(0, "01  체력 0", "노트·영상 정지 / 체력바 짧게 점등")

# 0.18–0.55s: narrow lane dims and the score stays in place.
frame = base.copy()
shade.fill((0, 0, 0, 165))
frame.blit(shade, (0, 0))
pygame.draw.rect(frame, (151, 58, 70), (822, 0, 10, 715))
frame.blit(label, label.get_rect(center=(640, 344)))
canvas.blit(pygame.transform.smoothscale(frame, (width, height)), (width, 0))
caption(1, "02  화면 암전", "레인과 배경이 함께 어두워짐")

# 0.55–0.9s: result fades in.
game.score_state.score = 32740
game.score_state.total_value = 1000
game.score_state.hit_value = 710
game.score_state.counts.update(PERFECT=4, GREAT=2, GOOD=1, BAD=1, MISS=2)
draw_result(frame, game.fonts, game.score_state, game.current_song[0], game.current_song[1], game.difficulty_name)
small = ui_font(17, True).render("FAILED", True, (215, 105, 115))
frame.blit(small, small.get_rect(center=(640, 184)))
canvas.blit(pygame.transform.smoothscale(frame, (width, height)), (width * 2, 0))
caption(2, "03  게임 결과", "짧은 페이드로 통계 화면 표시")

pygame.image.save(canvas, OUT / "death_transition_proposal.png")

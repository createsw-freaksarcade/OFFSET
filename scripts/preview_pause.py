"""Preview pause and failed-result screens before enabling them in game."""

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
surface = game.screen

veil = pygame.Surface((1280, 720), pygame.SRCALPHA)
veil.fill((5, 9, 15, 205))
surface.blit(veil, (0, 0))
pygame.draw.rect(surface, (21, 27, 35), (413, 148, 454, 424), border_radius=13)
pygame.draw.rect(surface, (74, 86, 101), (413, 148, 454, 424), 1, border_radius=13)
def centered(value, size, color, y, bold=True):
    image = ui_font(size, bold).render(value, True, color)
    surface.blit(image, image.get_rect(center=(640, y)))
centered("PAUSED", 15, (88, 143, 210), 188)
centered("일시정지", 33, (243, 245, 248), 228)
for index, label in enumerate(("계속하기", "다시하기", "나가기")):
    y = 290 + index * 76
    selected = index == 0
    pygame.draw.rect(surface, (37, 68, 105) if selected else (27, 34, 43), (453, y, 374, 58), border_radius=7)
    pygame.draw.rect(surface, (88, 143, 210) if selected else (75, 87, 101), (453, y, 374, 58), 1, border_radius=7)
    centered(label, 22, (243, 245, 248), y + 29)
centered("↑ ↓ 선택     ENTER 확인     ESC 계속하기", 14, (149, 160, 174), 541, False)
pygame.image.save(surface, OUT / "pause_proposal.png")

game.score_state.health = 0
game.score_state.score = 32740
game.score_state.total_value = 1000
game.score_state.hit_value = 710
game.score_state.counts.update(PERFECT=4, GREAT=2, GOOD=1, BAD=1, MISS=2)
draw_result(surface, game.fonts, game.score_state, game.current_song[0], game.current_song[1], game.difficulty_name)
centered("FAILED", 17, (215, 105, 115), 184)
pygame.image.save(surface, OUT / "fail_result_proposal.png")

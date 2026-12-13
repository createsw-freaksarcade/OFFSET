"""Album reveal between the ready menu and the gameplay countdown."""
from . import gallery
from .rendering import pygame

INTRO_DURATION_MS = 1700


class SongIntro:
    def __init__(self):
        self.black = pygame.Surface((1280, 720))
        self.black.fill((0, 0, 0))

    def draw(self, surface, song, difficulty_name, elapsed_ms, previous):
        t = min(1, max(0, elapsed_ms / 520))
        reveal = 1 - (1 - t) ** 3
        gallery.draw_space(surface)
        rect = pygame.Rect(48, 112, 496, 496)
        art = gallery.jacket(song[5], *rect.size)
        width = round(rect.w * reveal)
        if width:
            surface.blit(art, rect, (0, 0, width, rect.h))
        x = 599 + round(36 * (1 - reveal))
        gallery.label(surface, difficulty_name, x, 220, 600, 19, gallery.ACCENT, True)
        gallery.label(surface, song[0], x, 265, 622, 45, bold=True)
        gallery.label(surface, song[1], x+2, 349, 608, 21, gallery.QUIET)
        pygame.draw.line(surface, gallery.RULE, (x,455),(1218,455))
        gallery.label(surface, "연주 준비", x, 472, 410, 16)
        if previous is not None and t < 1:
            previous.set_alpha(round(255 * (1-reveal)))
            surface.blit(previous,(0,0))
        if elapsed_ms > 1280:
            self.black.set_alpha(min(255, round(255 * (elapsed_ms-1280)/420)))
            surface.blit(self.black,(0,0))


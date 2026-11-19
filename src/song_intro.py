"""The short, photo-based transition between song selection and countdown."""

from __future__ import annotations

from .rendering import pygame, cover_image

from .config import GAME_TITLE, SCREEN_HEIGHT, SCREEN_WIDTH, WHITE
from .ui import fitted_centered, rendered_text, editorial_font, ui_font


INTRO_DURATION_MS = 1700


def _ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1 - (1 - value) ** 3


class SongIntro:
    def __init__(self) -> None:
        self._backgrounds: dict[str, pygame.Surface] = {}
        self._covers: dict[str, pygame.Surface] = {}
        self._black = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self._black.fill((0, 0, 0))

    def _art(self, image_path):
        key = str(image_path)
        if key not in self._backgrounds:
            source = pygame.image.load(key).convert()
            background = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            background.blit(cover_image(source, (SCREEN_WIDTH, SCREEN_HEIGHT)), (0, 0))
            tint = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            tint.fill((19, 20, 21, 232))
            background.blit(tint, (0, 0))
            self._backgrounds[key] = background
            scale = max(290 / source.get_width(), 290 / source.get_height())
            enlarged = pygame.transform.smoothscale(source, (round(source.get_width() * scale), round(source.get_height() * scale)))
            cover = pygame.Surface((290, 290))
            cover.blit(enlarged, ((290 - enlarged.get_width()) // 2, (290 - enlarged.get_height()) // 2))
            self._covers[key] = cover
        return self._backgrounds[key], self._covers[key]

    def draw(self, surface, song, difficulty_name: str, elapsed_ms: int, previous: pygame.Surface | None) -> None:
        elapsed = max(0, min(INTRO_DURATION_MS, elapsed_ms)) / 1000
        reveal = _ease_out((elapsed - .12) / .65)
        background, cover_source = self._art(song[5])
        surface.blit(background, (0, 0))
        ivory = (244, 238, 225)
        blue = (177, 217, 231)
        pygame.draw.line(surface, ivory, (36, 0), (36, SCREEN_HEIGHT), 1)
        pygame.draw.line(surface, ivory, (0, 68), (SCREEN_WIDTH, 68), 1)
        pygame.draw.line(surface, ivory, (0, 674), (SCREEN_WIDTH, 674), 1)
        surface.blit(rendered_text(GAME_TITLE, editorial_font(29, True), ivory), (58, 17))
        surface.blit(rendered_text("곡 선택  /  연주 준비", ui_font(15), blue), (918, 29))
        pygame.draw.line(surface, blue, (78, 114), (1210, 114), 1)
        fitted_centered(surface, "NOW PLAYING", editorial_font(19), SCREEN_WIDTH // 2, 132, 400, ivory)

        size = round(248 + reveal * 20)
        y = round(165 + (1 - reveal) * 19)
        x = (SCREEN_WIDTH - size) // 2
        cover = pygame.transform.smoothscale(cover_source, (size, size))
        pygame.draw.rect(surface, (0, 0, 0), (x + 8, y + 10, size, size))
        surface.blit(cover, (x, y))
        pygame.draw.rect(surface, ivory, (x, y, size, size), 1)
        pygame.draw.line(surface, ivory, (465, 478), (815, 478), 1)
        fitted_centered(surface, song[0], editorial_font(42), SCREEN_WIDTH // 2, round(522 + (1 - reveal) * 12), 900, ivory)
        fitted_centered(surface, song[1], editorial_font(23), SCREEN_WIDTH // 2, round(566 + (1 - reveal) * 12), 900, (190, 193, 192))
        fitted_centered(surface, f"{difficulty_name}   /   4 KEY", editorial_font(17), SCREEN_WIDTH // 2, 620, 400, blue)
        pygame.draw.line(surface, (82, 86, 88), (390, 654), (890, 654), 1)
        pygame.draw.line(surface, blue, (390, 654), (390 + round(500 * min(1, elapsed / 1.3)), 654), 2)

        if previous is not None and elapsed < .35:
            previous.set_alpha(round(255 * (1 - elapsed / .35)))
            surface.blit(previous, (0, 0))
        if elapsed > 1.3:
            self._black.set_alpha(round(255 * min(1.0, (elapsed - 1.3) / .4)))
            surface.blit(self._black, (0, 0))

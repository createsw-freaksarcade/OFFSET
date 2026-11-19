"""Static per-song background renderer.

The Python build intentionally does not decode MP4/AVI files. Every song uses
its imported background image, so note timing and frame delivery never wait for
video decoding.
"""

from pathlib import Path

from .rendering import pygame, cover_image

_image_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}


class VideoBackground:
    def __init__(self, path: Path | None, size: tuple[int, int], image_path: Path | None = None) -> None:
        self.path = None  # Retained for the existing game interface; video is disabled.
        self.size = size
        self.capture = None
        self.frame = None
        self.image = None
        if image_path and image_path.exists():
            key = (str(image_path), size)
            if key not in _image_cache:
                source = pygame.image.load(str(image_path)).convert()
                _image_cache[key] = cover_image(source, size)
            self.image = _image_cache[key]

    def draw_still(self, surface: pygame.Surface | None):
        if surface is not None:
            if self.image:
                surface.blit(self.image, (0, 0))
            else:
                surface.fill((22, 30, 42))
        return self.image

    def draw(self, surface: pygame.Surface | None, song_time_ms: int):
        return self.draw_still(surface)

    def close(self) -> None:
        pass

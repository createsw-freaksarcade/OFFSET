from dataclasses import dataclass

from .rendering import pygame

from .config import LANE_WIDTH, PLAYFIELD_X, WHITE

_target_cache: dict[tuple[bool, int, int, bool], pygame.Surface] = {}


def _target_sprite(is_bar: bool, circle_scale: float, bar_scale: float, pressed: bool) -> pygame.Surface:
    key = (is_bar, round(circle_scale * 100), round(bar_scale * 100), pressed)
    if key not in _target_cache:
        scale = 4
        if is_bar:
            width = int(LANE_WIDTH * .9)
            height = max(8, int(28 * bar_scale))
            sprite = pygame.Surface(((width + 4) * scale, (height + 4) * scale), pygame.SRCALPHA)
            rect = pygame.Rect(2 * scale, 2 * scale, width * scale, height * scale)
            pygame.draw.rect(sprite, WHITE, rect, 0 if pressed else 2 * scale, border_radius=4 * scale)
        else:
            radius = max(1, int(LANE_WIDTH * .42 * circle_scale))
            side = (radius * 2 + 4) * scale
            sprite = pygame.Surface((side, side), pygame.SRCALPHA)
            pygame.draw.circle(sprite, WHITE, (side // 2, side // 2), radius * scale, 0 if pressed else 2 * scale)
        _target_cache[key] = pygame.transform.smoothscale(sprite, (sprite.get_width() // scale, sprite.get_height() // scale))
    return _target_cache[key]


def draw_judgement_targets(surface: pygame.Surface, y: float, is_bar: bool, circle_scale: float = 1.0, bar_scale: float = 1.0, left: float = PLAYFIELD_X, pressed_lanes: set[int] | None = None) -> None:
    for lane in range(4):
        x = round(left + lane * LANE_WIDTH + LANE_WIDTH / 2)
        sprite = _target_sprite(is_bar, circle_scale, bar_scale, bool(pressed_lanes and lane in pressed_lanes))
        surface.blit(sprite, sprite.get_rect(center=(x, round(y))))


@dataclass
class FallingNote:
    time_ms: int
    lane: int
    is_bar: bool
    end_time_ms: int | None = None
    judged: bool = False
    started: bool = False
    next_tick_ms: int | None = None

    @property
    def is_long(self) -> bool:
        return self.end_time_ms is not None and self.end_time_ms > self.time_ms

    @property
    def x(self) -> float:
        return PLAYFIELD_X + self.lane * LANE_WIDTH + LANE_WIDTH / 2

    def y(self, song_time_ms: float, approach_time_ms: float, judgement_y: float) -> float:
        progress = (self.time_ms - song_time_ms) / approach_time_ms
        return judgement_y - progress * (judgement_y + 60)

    def draw(self, surface: pygame.Surface, song_time_ms: float, approach_time_ms: float, judgement_y: float, circle_scale: float = 1.0, bar_scale: float = 1.0, left: float = PLAYFIELD_X, sprite: pygame.Surface | None = None) -> None:
        center_x = left + self.lane * LANE_WIDTH + LANE_WIDTH / 2
        y = self.y(song_time_ms, approach_time_ms, judgement_y)
        if self.is_long:
            tail_y = judgement_y - ((self.end_time_ms - song_time_ms) / approach_time_ms) * (judgement_y + 60)
            if self.started:
                y = judgement_y
            if tail_y >= y:
                if self.started:
                    sprite = sprite or _target_sprite(self.is_bar, circle_scale, bar_scale, True)
                    surface.blit(sprite, sprite.get_rect(center=(round(center_x), round(y))))
                return
            if y < -90 or tail_y > judgement_y + 90:
                return
            width = int(LANE_WIDTH * .9) if self.is_bar else 2 * max(1, int(LANE_WIDTH * .42 * circle_scale))
            body = pygame.Rect(0, round(tail_y), width, max(1, round(y - tail_y)))
            body.centerx = round(center_x)
            pygame.draw.rect(surface, WHITE, body)
            sprite = sprite or _target_sprite(self.is_bar, circle_scale, bar_scale, True)
            for cap_y in (tail_y, y):
                surface.blit(sprite, sprite.get_rect(center=(round(center_x), round(cap_y))))
        else:
            if y < -90 or y > judgement_y + 90:
                return
            sprite = sprite or _target_sprite(self.is_bar, circle_scale, bar_scale, True)
            surface.blit(sprite, sprite.get_rect(center=(round(center_x), round(y))))

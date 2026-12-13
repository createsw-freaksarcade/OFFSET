"""Non-blocking video and still-image backgrounds for gameplay.

OpenCV decoding runs on a daemon thread. The game loop only picks up the newest
small RGB frame and reuses it until another decoded frame is available, so video
decode never blocks input, note updates, or rendering.
"""

from __future__ import annotations

from pathlib import Path
import threading

from .rendering import pygame, cover_image

_image_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}


class VideoBackground:
    def __init__(self, path: Path | None, size: tuple[int, int], image_path: Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.size = size
        self.image = None
        self.frame = None
        self._latest_bytes = None
        self._latest_size = None
        self._latest_index = -1
        self._shown_index = -1
        self._target_ms = 0.0
        self._target_revision = 0
        self._condition = threading.Condition()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        if image_path and Path(image_path).is_file():
            key = (str(Path(image_path)), size)
            if key not in _image_cache:
                try:
                    source = pygame.image.load(str(image_path)).convert()
                    _image_cache[key] = cover_image(source, size)
                except (OSError, pygame.error):
                    pass
            self.image = _image_cache.get(key)

    def start(self) -> None:
        """Begin decoding lazily, after countdown and lead-in."""
        if not self.path or not self.path.is_file() or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._decode, name="song-video-decoder", daemon=True)
        self._thread.start()

    def _decode(self) -> None:
        capture = None
        try:
            import cv2

            cv2.setNumThreads(1)
            capture = cv2.VideoCapture(str(self.path), cv2.CAP_FFMPEG)
            if not capture.isOpened():
                capture.release()
                capture = cv2.VideoCapture(str(self.path))
            if not capture.isOpened():
                return

            fps = float(capture.get(cv2.CAP_PROP_FPS))
            if not 1.0 <= fps <= 120.0:
                fps = 30.0
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            last_decoded = -1
            last_published = -1
            seen_revision = -1

            while not self._stop.is_set():
                with self._condition:
                    self._condition.wait_for(
                        lambda: self._stop.is_set() or self._target_revision != seen_revision,
                        timeout=0.25,
                    )
                    if self._stop.is_set():
                        break
                    target_ms = self._target_ms
                    revision = self._target_revision
                seen_revision = revision

                target_index = max(0, round(target_ms * fps / 1000.0))
                if frame_count > 0:
                    target_index %= frame_count
                if target_index == last_published:
                    continue

                # Prefer sequential reads, seeking only after a loop or when
                # the decoder falls behind the requested song timestamp.
                if target_index <= last_decoded or target_index - last_decoded > max(4, round(fps * .16)):
                    capture.set(cv2.CAP_PROP_POS_FRAMES, target_index)
                    last_decoded = target_index - 1

                decoded = False
                while last_decoded < target_index and not self._stop.is_set():
                    ok, image = capture.read()
                    if not ok:
                        if frame_count > 0:
                            capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            last_decoded = -1
                            continue
                        break
                    last_decoded += 1
                    if last_decoded < target_index:
                        continue

                    height, width = image.shape[:2]
                    scale = min(640 / max(1, width), 360 / max(1, height), 1.0)
                    if scale < 1.0:
                        image = cv2.resize(
                            image,
                            (max(1, round(width * scale)), max(1, round(height * scale))),
                            interpolation=cv2.INTER_AREA,
                        )
                    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                    with self._condition:
                        self._latest_bytes = rgb.tobytes()
                        self._latest_size = (rgb.shape[1], rgb.shape[0])
                        self._latest_index = last_decoded
                    last_published = last_decoded
                    decoded = True

                if not decoded:
                    with self._condition:
                        self._condition.wait(timeout=.05)
        except Exception:
            # Codec support differs between Windows machines; keep the image fallback.
            return
        finally:
            if capture is not None:
                capture.release()

    def draw_still(self, surface: pygame.Surface | None):
        if surface is not None:
            if self.image:
                surface.blit(self.image, (0, 0))
            else:
                surface.fill((22, 30, 42))
        return self.image

    def draw(self, surface: pygame.Surface | None, song_time_ms: int):
        self.start()
        with self._condition:
            self._target_ms = max(0.0, float(song_time_ms))
            self._target_revision += 1
            self._condition.notify()
            index = self._latest_index
            frame_bytes = self._latest_bytes
            frame_size = self._latest_size

        if frame_bytes is not None and index != self._shown_index:
            try:
                decoded = pygame.image.frombuffer(frame_bytes, frame_size, "RGB")
                self.frame = cover_image(decoded, self.size)
                self._shown_index = index
            except (ValueError, pygame.error):
                pass

        result = self.frame or self.image
        if surface is not None:
            if result is not None:
                surface.blit(result, (0, 0))
            else:
                surface.fill((22, 30, 42))
        return result

    def close(self) -> None:
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=.5)

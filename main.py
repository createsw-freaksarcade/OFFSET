import ctypes
import sys

if sys.platform == "win32":
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass

from src.game import RhythmGame
from src.online_ranking import choose_nickname


if __name__ == "__main__":
    choose_nickname()
    RhythmGame().run()

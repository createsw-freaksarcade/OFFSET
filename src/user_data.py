"""Persistent user data shared by installations of OFFSET."""
import os
import shutil
from pathlib import Path

from .config import ROOT
from .runtime import is_release

USER_DATA = Path(os.environ.get("APPDATA") or Path.home() / ".config") / ("OFFSET" if is_release() else "STEL-NOTE-Test")


def user_file(name: str) -> Path:
    USER_DATA.mkdir(parents=True, exist_ok=True)
    target = USER_DATA / name
    legacy = ROOT / name
    if not target.exists() and legacy.is_file() and legacy.resolve() != target.resolve():
        try:
            # Exclusive creation preserves newer data if two versions start together.
            with legacy.open("rb") as source, target.open("xb") as destination:
                shutil.copyfileobj(source, destination)
        except FileExistsError:
            pass
    return target

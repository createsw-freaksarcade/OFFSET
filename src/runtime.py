"""Whether this process is an official packaged game."""
import sys


def is_release():
    return bool(getattr(sys, "frozen", False))

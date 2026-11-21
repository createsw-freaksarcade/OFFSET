"""Bump OFFSET's semantic version and prepend an entry to CHANGELOG.md.

Usage:
    python scripts/new_update.py 0.1.1 "곡 선택 애니메이션 개선" "새 곡 3개 추가"
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "src" / "version.py"
CHANGELOG = ROOT / "CHANGELOG.md"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: python scripts/new_update.py 0.1.1 \"변경 내용\" [\"변경 내용\" ...]")

    version, *changes = sys.argv[1:]
    if not VERSION_PATTERN.fullmatch(version):
        raise SystemExit("버전은 0.0.0 형식이어야 합니다.")

    previous = re.search(r'VERSION = "([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"))
    if previous is None:
        raise SystemExit("src/version.py에서 현재 버전을 찾을 수 없습니다.")
    if version == previous.group(1):
        raise SystemExit("현재 버전과 같은 번호입니다.")

    VERSION_FILE.write_text(f'"""Single source of truth for the game\'s release version."""\n\nVERSION = "{version}"\n', encoding="utf-8")
    changelog = CHANGELOG.read_text(encoding="utf-8")
    section = f"## {version} — {datetime.now():%Y-%m-%d}\n\n" + "\n".join(f"- {change}" for change in changes) + "\n\n"
    index = changelog.find("## ")
    if index < 0:
        raise SystemExit("CHANGELOG.md에 버전 섹션이 없습니다.")
    CHANGELOG.write_text(changelog[:index] + section + changelog[index:], encoding="utf-8")
    print(f"OFFSET v{previous.group(1)} → v{version}")


if __name__ == "__main__":
    main()

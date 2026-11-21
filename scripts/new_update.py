"""Bump OFFSET's semantic version and prepend an entry to CHANGELOG.md.

Usage:
    python scripts/new_update.py 0.1.1 --added "새 곡 3개" --adjusted "판정 조정"
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "src" / "version.py"
CHANGELOG = ROOT / "CHANGELOG.md"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def main() -> None:
    parser = argparse.ArgumentParser(description="버전과 분류된 업데이트 로그를 함께 갱신합니다.")
    parser.add_argument("version")
    parser.add_argument("--added", action="append", default=[], metavar="내용")
    parser.add_argument("--removed", action="append", default=[], metavar="내용")
    parser.add_argument("--changed", action="append", default=[], metavar="내용")
    parser.add_argument("--adjusted", action="append", default=[], metavar="내용")
    parser.add_argument("--fixed", action="append", default=[], metavar="내용")
    args = parser.parse_args()
    version = args.version
    groups = (("추가", args.added), ("삭제", args.removed), ("기능 변경", args.changed), ("조정", args.adjusted), ("수정", args.fixed))
    if not any(items for _, items in groups):
        raise SystemExit("추가·삭제·기능 변경·조정·수정 중 최소 한 항목을 입력하세요.")
    if not VERSION_PATTERN.fullmatch(version):
        raise SystemExit("버전은 0.0.0 형식이어야 합니다.")

    previous = re.search(r'VERSION = "([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"))
    if previous is None:
        raise SystemExit("src/version.py에서 현재 버전을 찾을 수 없습니다.")
    if version == previous.group(1):
        raise SystemExit("현재 버전과 같은 번호입니다.")

    VERSION_FILE.write_text(f'"""Single source of truth for the game\'s release version."""\n\nVERSION = "{version}"\n', encoding="utf-8")
    changelog = CHANGELOG.read_text(encoding="utf-8")
    details = "\n".join(f"### {name}\n\n" + "\n".join(f"- {item}" for item in items) for name, items in groups if items)
    section = f"## {version} — {datetime.now():%Y-%m-%d}\n\n{details}\n\n"
    index = changelog.find("## ")
    if index < 0:
        raise SystemExit("CHANGELOG.md에 버전 섹션이 없습니다.")
    CHANGELOG.write_text(changelog[:index] + section + changelog[index:], encoding="utf-8")
    print(f"OFFSET v{previous.group(1)} → v{version}")


if __name__ == "__main__":
    main()

# -*- mode: python ; coding: utf-8 -*-
import os
import json
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

assets = Path(os.environ.get('STEL_NOTE_BUNDLE_ASSETS', 'assets'))
datas = [('CHANGELOG.md', '.')]
for entry in assets.iterdir():
    if entry.name != 'songs':
        datas.append((str(entry), 'assets/' + entry.name if entry.is_dir() else 'assets'))
song_root = assets / 'songs'
catalog = song_root / 'catalog.json'
datas.append((str(catalog), 'assets/songs'))
for song in json.loads(catalog.read_text(encoding='utf-8-sig')):
    folder = (song_root / str(song['id'])).resolve()
    if folder.parent != song_root.resolve() or not folder.is_dir():
        raise ValueError(f"곡 폴더가 없습니다: {song['id']}")
    datas.append((str(folder), 'assets/songs/' + folder.name))
binaries = []
hiddenimports = []
extra_datas, extra_binaries, extra_imports = collect_all('moderngl')
datas += extra_datas
binaries += extra_binaries
hiddenimports += extra_imports

analysis = Analysis(
    ['main.py'], pathex=[], binaries=binaries, datas=datas,
    hiddenimports=hiddenimports, hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['chardet', 'cv2', 'numpy', 'librosa', 'scipy', 'soundfile', 'yt_dlp'],
    noarchive=False,
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive, analysis.scripts, analysis.binaries, analysis.datas,
    name='STEL NOTE', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=False,
)

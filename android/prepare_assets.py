"""Prepare the original catalogue with charts parsed by OFFSET's own loader."""
import argparse
import json
from pathlib import Path
import shutil
import sys

parser = argparse.ArgumentParser()
parser.add_argument('repository', type=Path)
args = parser.parse_args()
root = args.repository.resolve()
sys.path.insert(0, str(root))
from src.chart import load_osu_chart
source = root / 'assets/songs'
target = Path(__file__).resolve().parent / 'assets/songs'
target.mkdir(parents=True, exist_ok=True)
catalog = json.loads((source / 'catalog.json').read_text())
for entry in catalog:
    folder = target / entry['id']
    folder.mkdir(parents=True, exist_ok=True)
    for i, chart in enumerate(entry['charts']):
        if chart is None:
            raise ValueError(f'Missing chart: {entry["id"]} / {i}')
        notes = load_osu_chart(source / entry['id'] / chart)
        name = f'mobile-chart-{i}.json'
        (folder / name).write_text(json.dumps([[n.lane,n.time_ms,n.end_time_ms or n.time_ms] for n in notes]))
        entry['charts'][i] = name
    renamed = {}
    for audio in entry['audio']:
        if audio and audio not in renamed:
            name = f'audio-{len(renamed)}{Path(audio).suffix.lower()}'
            shutil.copyfile(source / entry['id'] / audio, folder / name)
            renamed[audio] = name
    entry['audio'] = [renamed.get(audio) for audio in entry['audio']]
(target / 'catalog.json').write_text(json.dumps(catalog, ensure_ascii=False))
print(f'Prepared {len(catalog)} songs')

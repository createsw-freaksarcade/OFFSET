"""Convert supported four-lane BMS charts to osu!mania timing."""
from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path


def convert_bms(path: Path, audio_filename: str) -> bytes:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp932"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("BMS 문자 인코딩을 읽을 수 없습니다")
    lines = text.splitlines()
    if any(re.match(r"\s*#(?:RANDOM|SETRANDOM|IF|SWITCH|STOP|SCROLL|WARP)\b", line, re.I) for line in lines):
        raise ValueError("랜덤 분기 또는 정지·스크롤 변속이 있는 BMS는 아직 지원하지 않습니다")
    headers = {}
    measures = {}
    data = []
    for line in lines:
        line = line.strip()
        m = re.match(r"#(\d{3})([0-9A-Za-z]{2}):(.+)$", line)
        if m:
            measure, channel, content = int(m[1]), m[2].upper(), m[3].strip()
            if channel == '02':
                measures[measure] = Fraction(content)
            else:
                if len(content) % 2: raise ValueError('BMS 오브젝트 길이가 올바르지 않습니다')
                data.append((measure, channel, content.upper()))
        else:
            h = re.match(r"#(\w+)\s+(.+)$", line)
            if h: headers[h[1].upper()] = h[2].strip()
    try:
        bpm = float(headers['BPM'])
        if bpm <= 0: raise ValueError()
    except (KeyError, ValueError):
        raise ValueError('BMS의 BPM 값이 올바르지 않습니다')
    channels = sorted({ch[1] for _, ch, content in data if ch[0] in '15' and ch[1] in '123456789' and any(content[i:i+2] != '00' for i in range(0,len(content),2))})
    if len(channels) != 4 or any(ch.startswith(('2','6')) for _,ch,_ in data):
        raise ValueError(f'정확히 4개 레인을 사용하는 BMS만 지원합니다 (감지: {len(channels)}개)')
    if headers.get('LNTYPE', '1') != '1':
        raise ValueError('LNTYPE 1 롱노트만 지원합니다')
    lane_index = {channel: i for i, channel in enumerate(channels)}
    max_measure = max((m for m, _, _ in data), default=0)
    starts = [Fraction(0)]
    for measure in range(max_measure + 1):
        starts.append(starts[-1] + 4 * measures.get(measure, Fraction(1)))
    events = []
    for measure, channel, content in data:
        if channel == '09':
            raise ValueError('STOP 타이밍이 있는 BMS는 아직 지원하지 않습니다')
        count = len(content)//2
        if not count: continue
        for index in range(count):
            value = content[index*2:index*2+2]
            if value == '00': continue
            beat = starts[measure] + Fraction(index, count) * 4 * measures.get(measure, Fraction(1))
            if channel == '03':
                events.append((beat, 0, 'bpm', int(value, 16)))
            elif channel == '08':
                key = 'BPM' + value
                if key not in headers: raise ValueError(f'정의되지 않은 BPM: {value}')
                events.append((beat, 0, 'bpm', float(headers[key])))
            elif channel[0] in '15' and channel[1] in lane_index:
                events.append((beat, 1, channel, value))
    events.sort(key=lambda item: (item[0], item[1]))
    elapsed, previous, current_bpm = 0.0, Fraction(0), bpm
    notes = []
    holds = {}
    last_tap = {}
    lnobj = headers.get('LNOBJ', '').upper()
    for beat, _, channel, value in events:
        elapsed += float(beat - previous) * 60000 / current_bpm
        previous = beat
        if channel == 'bpm':
            if value <= 0: raise ValueError('BPM 변경 값이 0 이하입니다')
            current_bpm = value
            continue
        lane = lane_index[channel[1]]
        timestamp = round(elapsed)
        if channel[0] == '5':
            if lane in holds:
                start = holds.pop(lane)
                if timestamp <= start: raise ValueError('롱노트 길이가 올바르지 않습니다')
                notes.append((start, lane, timestamp))
            else:
                holds[lane] = timestamp
        elif lnobj and value == lnobj:
            if lane not in last_tap: raise ValueError('LNOBJ 시작 노트를 찾을 수 없습니다')
            index = last_tap.pop(lane)
            start, _, _ = notes[index]
            if timestamp <= start: raise ValueError('롱노트 길이가 올바르지 않습니다')
            notes[index] = (start, lane, timestamp)
        else:
            last_tap[lane] = len(notes)
            notes.append((timestamp, lane, None))
    if holds: raise ValueError('끝나지 않은 롱노트가 있습니다')
    if not notes: raise ValueError('4키 노트가 없습니다')
    title = headers.get('TITLE', path.stem).replace('\n', ' ')
    artist = headers.get('ARTIST', 'Unknown').replace('\n', ' ')
    version = headers.get('SUBTITLE', headers.get('PLAYLEVEL', 'BMS'))
    result = ['osu file format v14', '', '[General]', f'AudioFilename: {audio_filename}', 'Mode:3', '',
              '[Metadata]', f'Title:{title}', f'Artist:{artist}', f'Version:{version}', '', '[Difficulty]',
              'CircleSize:4', 'OverallDifficulty:8', '', '[TimingPoints]', f'0,{60000/bpm},4,2,0,100,1,0', '', '[HitObjects]']
    for start, lane, end in sorted(notes):
        x = 64 + lane * 128
        result.append(f'{x},192,{start},128,0,{end}:0:0:0:0:' if end is not None else f'{x},192,{start},1,0,0:0:0:0:')
    return ('\n'.join(result) + '\n').encode('utf-8')

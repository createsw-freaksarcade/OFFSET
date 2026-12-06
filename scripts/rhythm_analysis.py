"""Extract audible attacks, sustained pitches and a local beat grid for 4K charting."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from scipy import ndimage, signal
from scipy.fft import rfft

SAMPLE_RATE = 22050
HOP = 128
FRAME = HOP / SAMPLE_RATE


@dataclass(frozen=True)
class Attack:
    time: float
    strength: float
    accent: float
    register: int
    layers: int
    release: float


@dataclass(frozen=True)
class Rhythm:
    duration: float
    attacks: tuple[Attack, ...]
    # Beat number is the index; adjacent entries can have different durations.
    beats: np.ndarray
    # (time in seconds, seconds per beat), directly exportable as osu red lines.
    timing: tuple[tuple[float, float], ...]
    confidence: float
    meters: tuple[int, ...]
    reference: bool

    @property
    def bpm(self):
        return 60 / np.median(np.diff(self.beats))


def _features(audio):
    """Block FFT keeps memory bounded on long songs and avoids seams between blocks."""
    count = len(audio) // HOP + 1
    padded = np.pad(audio, (1024, 1024))
    short_window = signal.windows.hann(1024, sym=False).astype('f')
    long_window = signal.windows.hann(2048, sym=False).astype('f')
    freq = np.fft.rfftfreq(1024, 1 / SAMPLE_RATE)
    bands = np.searchsorted(freq, [35, 180, 800, 3200, 10500])
    # Log-spaced pitch bands, about two semitones wide above the FFT resolution.
    pitch_edges = np.unique(np.round(np.geomspace(5, 430, 43)).astype(int))
    flux = np.zeros((count, 4), dtype='f')
    tone = np.zeros((count, len(pitch_edges) - 1), dtype='f')
    level = np.zeros(count, dtype='f')
    last = np.zeros(513, dtype='f')
    for start in range(0, count, 512):
        end = min(start + 512, count)
        block = padded[start * HOP:(end - 1) * HOP + 2048]
        windows = np.lib.stride_tricks.sliding_window_view(block, 2048)[::HOP]
        short = windows[:, 512:-512]
        level[start:end] = np.sqrt(np.mean(short[:, 384:-384] ** 2, axis=1))
        magnitude = np.abs(rfft(short * short_window, axis=1))
        compressed = np.log1p(3 * magnitude)
        novelty = np.maximum(0, np.diff(compressed, axis=0, prepend=last[None, :]))
        last = compressed[-1].copy()
        for band, (a, b) in enumerate(zip(bands, bands[1:])):
            flux[start:end, band] = novelty[:, a:b].mean(axis=1)
        spectrum = np.abs(rfft(windows * long_window, axis=1))
        # A narrow peak above its spectral neighbourhood is evidence of a pitched voice.
        floor = ndimage.minimum_filter1d(spectrum, size=9, axis=1)
        tonal = np.maximum(0, spectrum - 2 * floor)
        tone[start:end] = np.maximum.reduceat(tonal[:, :pitch_edges[-1]], pitch_edges[:-1], axis=1)
    return flux, tone, level


def _relative_flux(flux):
    # Normalise against nearby music so a quiet verse can survive a loud chorus.
    baseline = ndimage.uniform_filter1d(flux, size=round(2 / FRAME), axis=0, mode='nearest')
    scale = np.maximum(np.percentile(flux, 95, axis=0), np.max(flux, axis=0) * .025)
    normalised = flux / np.maximum(baseline + scale * .15, 1e-5)
    return np.sqrt(np.minimum(normalised, 60))


def _attacks(flux, tone, level, duration):
    relative = _relative_flux(flux)
    envelope = relative.max(axis=1) * .6 + relative.mean(axis=1) * .4
    # Pad both ends so a transient precisely on sample zero remains eligible.
    local = ndimage.uniform_filter1d(envelope, size=round(.20 / FRAME))
    peaks = signal.find_peaks(np.pad(envelope, 1), distance=round(.038 / FRAME),
                              prominence=.24)[0] - 1
    peaks = peaks[(peaks >= 0) & (peaks < len(level))]
    # Ignore leakage at the edge of long silences and tiny decoder noise.
    audible = ndimage.maximum_filter1d(level, size=7) > max(1e-5, np.max(level) * .0008)
    peaks = peaks[audible[peaks] & (envelope[peaks] > np.maximum(.50, local[peaks] * 1.15))]
    attacks = []
    section_peak = ndimage.maximum_filter1d(level, size=round(2 / FRAME))
    smooth_tone = ndimage.median_filter(tone, size=(5, 1), mode="nearest")
    for frame in peaks:
        # Locate the leading edge instead of the flux maximum on a slow attack.
        edge = frame
        while edge > max(0, frame - 3) and envelope[edge-1] > envelope[frame] * .50:
            edge -= 1
        # The short centred FFT sees the transient a little before its actual start.
        onset = min(frame * FRAME + .006, edge * FRAME + .014)
        if frame < 3:
            onset = 0.
        after = tone[frame:min(len(tone), frame+12)]
        before = tone[max(0, frame-11):max(0, frame-3)]
        base = np.median(before, axis=0) if len(before) else np.zeros(tone.shape[1])
        peak = np.percentile(after, 70, axis=0)
        rise = np.maximum(0, peak - base * 1.35)
        voice = int(np.argmax(rise))
        prior_level = level[max(0, frame-3)]
        next_level = level[min(len(level)-1, frame+3)]
        # Tighten the attack timestamp when the waveform rises cleanly from its baseline.
        a = max(0, frame-4)
        contour = level[a:min(len(level), frame+6)]
        if len(contour) >= 3 and contour.max() > 3 * max(.0001, contour[0]):
            threshold = contour[0] + .36 * (contour.max()-contour[0])
            crossing = int(np.argmax(contour >= threshold))
            if crossing:
                lo, hi = contour[crossing-1:crossing+1]
                estimate = (a + crossing - 1 + (threshold-lo)/(hi-lo)) * FRAME
                if abs(estimate-onset) <= .016:
                    onset = max(0., estimate)
        if next_level < prior_level * .40 or (rise[voice] < .10 * peak.max() and envelope[frame] < .82):
            continue
        if next_level < max(1e-5, np.max(level[max(0, frame-5):frame+1]) * .24) and rise[voice] < .2 * peak.max():
            continue
        release = onset
        if rise[voice] > max(1e-3, .30 * peak.max()) and len(after) >= 8:
            # Track this pitch, not the total mix. Stop at its decay or next attack.
            gate = max(base[voice] * 1.12, peak[voice] * .32)
            tail = frame + 8
            while tail < len(tone):
                below = np.flatnonzero(smooth_tone[tail:tail+256, voice] < gate)
                if len(below):
                    tail += int(below[0])
                    break
                tail += 256
            if (tail-frame) * FRAME >= .22:
                release = min(duration, tail * FRAME)
        channels = relative[frame]
        # Require a distinct bass/treble attack or two separated pitch peaks at the onset.
        bass_attack = rise[:10].max() > .28 * rise[voice] and rise[:10].max() > 1e-3
        treble_attack = flux[frame, 3] > .15 * flux[frame].max() and channels[3] > 1.25
        voices = signal.find_peaks(np.pad(rise, 1), height=max(.32 * rise[voice], .001), distance=5)[0] - 1
        layers = 1 + int((bass_attack and treble_attack) or len(voices) >= 2)
        accent = envelope[frame] * (1 + min(2., max(0., next_level-prior_level) / max(.01, prior_level)))
        accent *= .40 + .60 * np.sqrt(next_level / max(1e-5, section_peak[frame]))
        register = voice if rise[voice] > .18 * peak.max() else -1
        # Reconcile two peaks belonging to the same attack before cutting holds at rearticulations.
        if attacks and 0 <= register == attacks[-1].register and onset - attacks[-1].time < .046:
            prev = attacks[-1]
            if min(prev.strength, envelope[frame]) < max(prev.strength, envelope[frame]) * .55:
                attacks[-1] = Attack(prev.time, max(prev.strength, float(envelope[frame])),
                                     max(prev.accent, float(accent)), register, max(prev.layers, layers),
                                     max(prev.release, release))
                continue
        attacks.append(Attack(onset, float(envelope[frame]), float(accent), register, layers, release))
    # A re-struck note of the same pitch terminates the previous hold even over accompaniment.
    next_time = {}
    for index in range(len(attacks)-1, -1, -1):
        hit = attacks[index]
        if hit.register >= 0:
            next_start = min(next_time.get(v, duration) for v in range(hit.register-1, hit.register+2))
            if hit.release > next_start:
                attacks[index] = Attack(hit.time, hit.strength, hit.accent, hit.register, hit.layers, next_start)
            next_time[hit.register] = hit.time
    return tuple(attacks), relative


def _local_tempi(relative, attacks):
    """Score periodicities in overlapping windows; track a consistent pulse across windows."""
    centers = np.arange(0, len(relative), max(1, round(2 / FRAME)))
    bpms = np.arange(48., 301., .5)
    lags = 60 / (bpms * FRAME)
    scores = []
    half = round(4.0 / FRAME)
    times = np.asarray([a.time for a in attacks])
    periods = 60 / bpms
    for center in centers:
        data = relative[max(0, center-half):center+half]
        data = np.maximum(0, data - data.mean(axis=0))
        corr = sum(signal.correlate(col, col, mode='full', method='fft')[len(col)-1:]
                   for col in data.T)
        corr = np.maximum(0, corr / np.maximum(1, len(data)-np.arange(len(data))))
        corr = ndimage.gaussian_filter1d(corr, 1.25)
        axis = np.arange(len(corr))
        score = sum(w * np.interp(lags*k, axis, corr, right=0)
                    for k, w in ((1, .55), (2, .28), (3, .17)))
        # Prefer the shortest repeating pulse over its multiples when equally well supported.
        score -= .17 * np.interp(lags * .5, axis, corr)
        score = score / max(np.max(score), .002)
        window = np.searchsorted(times, (center + np.array([-half, half])) * FRAME)
        gaps = np.diff(times[window[0]:window[1]])
        if len(gaps) >= 4:
            typical = np.median(gaps)
            regularity = np.mean(np.abs(gaps-typical) <= typical*.085)
            if regularity > .55:
                # Unaccented sparse clicks have equal autocorrelation at several multiples.
                # Their actual inter-attack interval disambiguates slow/fast passages.
                score += .48 * regularity * np.exp(-.5 * ((periods-typical) / (.035*typical))**2)
        scores.append(score)
    scores = np.asarray(scores)
    # A weak metrical prior only breaks ties. Strong fast or slow passages can win.
    evidence = scores.max(axis=1, keepdims=True)
    consensus = np.mean(scores, axis=0)
    scores = np.minimum(scores, .95 * evidence) + evidence * .22 * consensus
    scores -= .028 * evidence * np.log2(bpms / 132) ** 2
    jump = np.abs(np.log2(bpms[:, None] / bpms[None, :]))
    cost = np.minimum(5 * jump, 1.05) + .18 * (jump > .65)
    back = np.empty(scores.shape, dtype=np.int32)
    value = scores[0].copy()
    for i in range(1, len(scores)):
        choices = value[:, None] - cost
        back[i] = np.argmax(choices, axis=0)
        value = scores[i] + choices[back[i], np.arange(len(bpms))]
    path = [int(np.argmax(value))]
    for i in range(len(scores)-1, 0, -1):
        path.append(back[i, path[-1]])
    return centers * FRAME, bpms[path[::-1]]


def _timing_map(attacks, relative, duration):
    times = np.array([a.time for a in attacks])
    weights = np.array([a.accent for a in attacks])
    centers, tempi = _local_tempi(relative, attacks)
    # Group local estimates into tempo sections, allowing for small measurement noise.
    splits = [0]
    for i in range(1, len(centers)):
        representative = np.median(tempi[max(splits[-1], i-4):i])
        if abs(tempi[i] / representative - 1) > .022:
            splits.append(i)
    starts = [0.] + [float((centers[i-1] + centers[i]) / 2) for i in splits[1:]]
    sections = []
    for group, start in enumerate(starts):
        stop = starts[group+1] if group+1 < len(starts) else duration + FRAME
        mask = (times >= start) & (times < stop)
        t, w = times[mask], weights[mask]
        bpm = np.median(tempi[splits[group]:splits[group+1] if group+1 < len(splits) else None])
        period = 60 / bpm
        origin = t[0] if len(t) else start
        if len(t) >= 3:
            # A phase histogram chooses a real beat even when strong offbeats cancel its phasor.
            # Refine period first on short windows, then across the entire section so the
            # finite tempo search resolution cannot accumulate drift in a long track.
            for window in (12., 48., float('inf')):
                active = (t - t[0] <= window)
                tx, wx = t[active] - t[0], w[active]
                if len(tx) < 3:
                    break
                best = -1.
                for trial in np.linspace(period * .988, period * 1.012, 61):
                    bins = np.floor((tx / trial % 1) * 64).astype(int) % 64
                    hist = ndimage.gaussian_filter1d(np.bincount(bins, weights=wx, minlength=64),
                                                       2.0, mode='wrap')
                    peak = int(np.argmax(hist))
                    if hist[peak] > best:
                        best = hist[peak]
                        candidate = trial, t[0] + ((peak + .5) / 64) * trial
                period, origin = candidate
                # Refine using actual attack times near the fitted pulse.
                for _ in range(2):
                    k = np.rint((t[active] - origin) / period)
                    aligned = np.abs(t[active] - (origin + k * period)) < min(.040, period * .10)
                    if aligned.sum() >= 3 and np.ptp(k[aligned]) >= 2:
                        p, o = np.polyfit(k[aligned], t[active][aligned], 1, w=np.sqrt(wx[aligned]))
                        if abs(p / period - 1) < .012:
                            period, origin = p, o
        sections.append((float(origin), float(period)))
    # Find each changeover near the coarse window boundary by comparing which pulse
    # explains the observed attacks on each side. Place the new red line on its own beat.
    timing = [(sections[0][0] % sections[0][1], sections[0][1])]
    if timing[0][0] > timing[0][1] - .010:
        timing[0] = (0., timing[0][1])
    for i, (origin, period) in enumerate(sections[1:], 1):
        old_origin, old_period = sections[i-1]
        near = np.abs(times - starts[i]) <= 3.0
        tx, wx = times[near], weights[near]
        def mismatch(o, p):
            residual = np.abs((tx - o + p*.5) % p - p*.5)
            return np.minimum(residual, .065) * wx
        old_error, new_error = mismatch(old_origin, old_period), mismatch(origin, period)
        first = int(np.ceil((max(timing[-1][0] + .05, starts[i]-2.)-origin)/period))
        last = int(np.floor((min(duration-.05, starts[i]+2.)-origin)/period))
        if first > last:
            continue
        candidates = origin + period * np.arange(first, last+1)
        # A shared boundary attack fits both tempi. Prefer the beat at which both
        # grids meet over delaying the change until the following new-tempo beat.
        seam = np.abs((candidates-old_origin + old_period/2) % old_period - old_period/2)
        loss = [np.where(tx < c-.018, old_error, new_error).sum() for c in candidates]
        loss = np.asarray(loss) + .85 * seam + .002 * abs(candidates-starts[i])
        timing.append((float(candidates[np.argmin(loss)]), period))
    beats = _expand_timing(timing, duration)
    idx = np.clip(np.searchsorted(beats, times), 1, len(beats)-1)
    dist = np.minimum(abs(times - beats[idx]), abs(times - beats[idx-1]))
    confidence = float(np.average(dist < .035, weights=weights))
    return beats, tuple(timing), confidence


def _meter(attacks, beats):
    # Decide between common three- and four-beat groupings only if accents recur
    # in the same place across several bars. Ambiguous material keeps osu's 4/4 default.
    pulse = np.zeros(len(beats))
    for hit in attacks:
        right = min(max(1, np.searchsorted(beats, hit.time)), len(beats)-1)
        nearest = min((right-1, right), key=lambda k: abs(beats[k]-hit.time))
        if abs(beats[nearest]-hit.time) < min(.060, .15*(beats[right]-beats[right-1])):
            pulse[nearest] = max(pulse[nearest], hit.accent)
    best_score, best_meter = 0., 4
    for meter in (4, 3):
        count = len(pulse) // meter
        bars = pulse[:count*meter].reshape(count, meter)
        bars = bars[np.count_nonzero(bars, axis=1) >= meter-1]
        if len(bars) < 5:
            continue
        normalized = bars / bars.max(axis=1, keepdims=True)
        profile = np.mean(normalized, axis=0)
        phase = int(np.argmax(profile))
        contrast = profile[phase] - np.median(np.delete(profile, phase))
        consistency = np.mean(np.argmax(normalized, axis=1) == phase)
        score = contrast * consistency
        if score > best_score + .035:
            best_score, best_meter = score, meter
    return best_meter if best_score >= .14 else 4


def _expand_timing(timing, duration):
    pulses = []
    for i, (origin, period) in enumerate(timing):
        stop = timing[i+1][0] if i+1 < len(timing) else duration + period
        start = origin if i else origin - np.ceil(max(0., origin) / period) * period - period
        section = np.arange(start, stop - .0001, period)
        if pulses and len(section) and section[0]-pulses[-1] < min(.10, period*.4):
            pulses.pop()
        pulses.extend(section)
    return np.asarray(pulses)


def _reference_sources(audio):
    # Imported packs may rename the audio on disk. Their catalog binds each difficulty
    # to a specific recording (including sped-up versions) independently of its title.
    library = Path(__file__).resolve().parents[1] / "assets" / "songs"
    if audio.parent.parent == library:
        try:
            entries = json.loads((library / "catalog.json").read_text(encoding="utf-8-sig"))
            for item in entries:
                if item.get("id") == audio.parent.name:
                    charts = [audio.parent / chart for chart, name in zip(item["charts"], item["audio"])
                              if name.casefold() == audio.name.casefold()]
                    return [(p, True) for p in charts if p.is_file()]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
    return [(p, False) for p in sorted(audio.parent.glob("*.osu"))]


def _read_reference(source, audio, catalog_bound):
    fields = {}
    points = []
    section = ""
    try:
        with source.open(encoding="utf-8-sig", errors="replace") as stream:
            for line in stream:
                line = line.strip()
                if line == "[HitObjects]":
                    break
                if line.startswith("["):
                    section = line
                elif section in ("[General]", "[Metadata]", "[Difficulty]") and ":" in line:
                    key, value = line.split(":", 1)
                    fields[key] = value.strip()
                elif section == "[TimingPoints]" and line and not line.startswith("//"):
                    parts = line.split(",")
                    if len(parts) >= 2 and (len(parts) < 7 or parts[6].strip() == "1"):
                        time, period = float(parts[0]) / 1000, float(parts[1]) / 1000
                        meter = int(parts[2]) if len(parts) > 2 else 4
                        if not np.isfinite(time) or not .075 <= period <= 4.0 or not 1 <= meter <= 32:
                            return ()
                        points.append((round(time, 5), round(period, 9), meter))
        if fields.get("Mode") != "3" or float(fields.get("CircleSize", 0)) != 4 or fields.get("Creator") == "OFFSET Auto":
            return ()
        if not catalog_bound and (source.parent / fields.get("AudioFilename", "")).resolve() != audio:
            return ()
        return tuple(points) if all(b[0] > a[0] for a, b in zip(points, points[1:])) else ()
    except (OSError, ValueError, IndexError):
        return ()


@lru_cache(maxsize=1)
def _analyze_file(path, size, modified, references):
    import librosa
    audio, sr = librosa.load(path, sr=None, mono=False)
    if audio.ndim == 2:
        # Phase-inverted stereo masters can cancel out when averaged. In that
        # case use the strongest intact channel before resampling the waveform.
        sample = audio[:, ::16]
        energy = np.mean(sample**2, axis=1) if sample.size else np.zeros(len(audio))
        mixed = np.mean(audio, axis=0)
        if mixed.size and np.mean(mixed[::16]**2) < .10 * energy.max():
            audio = audio[np.argmax(energy)]
        else:
            audio = mixed
    duration = len(audio) / sr
    if duration < 2:
        raise ValueError("2초 이상의 음원이 필요합니다.")
    if sr != SAMPLE_RATE:
        audio = librosa.resample(audio, orig_sr=sr, target_sr=SAMPLE_RATE)
    flux, tone, level = _features(audio)
    attacks, relative = _attacks(flux, tone, level, duration)
    if len(attacks) < 3 or attacks[-1].time - attacks[0].time < .5:
        raise ValueError("박자를 추정할 만큼 뚜렷한 타격이 없습니다.")
    # Use an original timing map only when the charts for this exact audio agree.
    maps = {_read_reference(p, Path(path), catalog) for p, catalog, _, _ in references}
    maps.discard(())
    if len(maps) == 1:
        points = [point for point in maps.pop() if point[0] < duration]
        if points:
            timing = tuple((t, period) for t, period, _ in points)
            beats = _expand_timing(timing, duration)
            return Rhythm(duration, attacks, beats, timing, 1., tuple(p[2] for p in points), True)
    beats, timing, confidence = _timing_map(attacks, relative, duration)
    meter = _meter(attacks, beats)
    return Rhythm(duration, attacks, beats, timing, confidence, (meter,) * len(timing), False)


def analyze(path):
    path = Path(path).resolve()
    stat = path.stat()
    references = []
    for p, catalog in _reference_sources(path):
        try:
            info = p.stat()
        except FileNotFoundError:
            continue
        references.append((p, catalog, info.st_size, info.st_mtime_ns))
    return _analyze_file(str(path), stat.st_size, stat.st_mtime_ns, tuple(references))

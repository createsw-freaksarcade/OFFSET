"""Audio-only regressions use known sample positions, independent of a mapper's BPM."""
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import soundfile as sf

from scripts.auto_chart import DIFFICULTIES, analyze, arrange, generate
from src.chart import load_osu_chart


class AutoChartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def recording(self, events, name="source.wav"):
        rate = 22050
        duration = max((t + length for t, length, _, _ in events), default=1) + 2
        audio = np.zeros(round(duration * rate), dtype="f")
        for t, length, freq, volume in events:
            x = np.arange(round(rate * length)) / rate
            amp = volume * np.minimum(1, x / .002) * np.minimum(1, (length - x) / .006)
            a = round(t * rate)
            audio[a:a+len(x)] += np.sin(2*np.pi*freq*x) * amp
        path = self.folder / name
        sf.write(path, audio, rate)
        return path

    def test_tempo_change_is_exported_and_audio_stays_aligned(self):
        times = np.r_[.4 + np.arange(16) * .5, 8.4 + np.arange(28) * .375]
        path = self.recording([(t, .035, 1500, .70 if t < 8 else .12) for t in times])
        r = analyze(path)
        self.assertFalse(r.reference)
        np.testing.assert_allclose([60/p for _, p in r.timing], [120, 160], atol=.6)
        self.assertAlmostEqual(r.timing[1][0], 8.4, delta=.025)
        np.testing.assert_allclose([h.time for h in r.attacks], times, atol=.018)
        self.assertTrue(all(h.release == h.time for h in r.attacks))
        target = self.folder / 'result.osz'
        _, count = generate(path, 'music', 'test', 'MAXIMUM', target)
        with ZipFile(target) as archive:
            chart = Path(archive.extract('MAXIMUM.osu', self.folder))
            self.assertEqual(archive.read(path.name), path.read_bytes())
        notes = load_osu_chart(chart)
        self.assertEqual(len(notes), count)
        red_lines = chart.read_text().split('[TimingPoints]\n')[1].split('\n\n')[0].splitlines()
        self.assertEqual(len(red_lines), 2)
        self.assertLessEqual(max(min(abs(times - n.time_ms / 1000)) for n in notes), .022)

    def test_hold_releases_and_no_stacking_in_any_difficulty(self):
        starts = [1.4, 3.4, 7.4, 11.4]
        events = [(t, .03, 1700, .4) for t in np.arange(.4, 16, .5)]
        path = self.recording(events + [(t, .85, 275, .25) for t in starts])
        r = analyze(path)
        for difficulty in DIFFICULTIES:
            with self.subTest(difficulty=difficulty):
                notes = arrange(r, difficulty, chords=False)
                holds = [(t, t+d) for t, _, d in notes if d > 0]
                np.testing.assert_allclose(holds, [(t, t+.85) for t in starts], atol=.040)
                self.assertEqual(notes, arrange(r, difficulty, chords=False))
                self.assertEqual(len({t for t, _, _ in notes}), len(notes))
                ends = [-1.] * 4
                for t, lane, d in notes:
                    self.assertGreater(t, ends[lane])
                    ends[lane] = t+d

    def test_swing_and_triplets_keep_their_performed_timing(self):
        for offset in (.31, 1/3):
            with self.subTest(offset=offset):
                times = sorted(.4 + i*.5 + f for i in range(28) for f in (0, offset))
                p = self.recording([(t, .025, 900, .7 if i%2 == 0 else .28)
                                    for i, t in enumerate(times)], f'{offset}.wav')
                notes = np.asarray([t for t, _, _ in arrange(analyze(p), 'MAXIMUM', chords=False)])
                self.assertGreaterEqual(len(notes), .90*len(times))
                self.assertLess(max(min(abs(notes-t)) for t in times), .025)

    def test_uniform_accelerando_tracks_local_pulse(self):
        times = .3 + np.cumsum(np.linspace(.56, .37, 70))
        rhythm = analyze(self.recording([(t, .03, 800, .6) for t in times]))
        self.assertGreater(len(rhythm.timing), 2)
        error = [min(abs(rhythm.beats-t)) for t in times]
        self.assertLess(np.percentile(error, 95), .045)

    def test_repeated_three_beat_accents(self):
        events = [(.4 + i*.5, .030, 840, .85 if i%3 == 0 else .15) for i in range(45)]
        rhythm = analyze(self.recording(events))
        self.assertEqual(rhythm.meters, (3,))
        self.assertAlmostEqual(rhythm.bpm, 120, delta=.6)

    def test_reference_binding_consensus_and_cache_invalidation(self):
        path = self.recording([(t, .035, 800, .6) for t in np.arange(.4, 8, .5)])
        def chart(name, audio, period):
            (self.folder/name).write_text(
                f'[General]\nMode:3\nAudioFilename:{audio}\n[Difficulty]\nCircleSize:4\n'
                f'[TimingPoints]\n400,{period},3,2,1,70,1,0\n600,-50,4,2,1,70,0,0\n[HitObjects]\n')
        chart('other.osu', 'sped-up.wav', 375)
        self.assertFalse(analyze(path).reference)
        chart('one.osu', path.name, 500)
        chart('two.osu', path.name, 500.00000004)
        self.assertTrue(analyze(path).reference)
        self.assertEqual(analyze(path).meters, (3,))
        self.assertIs(analyze(path), analyze(path))
        chart('two.osu', path.name, 510)
        self.assertFalse(analyze(path).reference)

    def test_phase_inverted_stereo_preserves_attacks(self):
        times = .4 + np.arange(20)*.5
        path = self.recording([(t, .035, 800, .6) for t in times])
        audio, sr = sf.read(path)
        sf.write(path, np.column_stack((audio, -audio)), sr)
        rhythm = analyze(path)
        np.testing.assert_allclose([h.time for h in rhythm.attacks], times, atol=.018)
        self.assertAlmostEqual(rhythm.bpm, 120, delta=.5)

    def test_silent_audio_has_no_chart(self):
        with self.assertRaises(ValueError):
            analyze(self.recording([]))


if __name__ == '__main__':
    unittest.main()

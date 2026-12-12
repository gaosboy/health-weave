import json
import math
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from core.config import RuntimePaths
from core.language.health import entities as e
from core.language.models import HealthError, TimeRange
from core.language.health.observation import Observation


class LanguageTests(unittest.TestCase):
    def test_time_requires_timezone_and_range_is_half_open(self):
        with self.assertRaises(HealthError):
            TimeRange('2026-01-01T00:00:00', '2026-01-02T00:00:00Z')
        with self.assertRaises(HealthError):
            TimeRange('2026-01-02T00:00:00Z', '2026-01-01T00:00:00Z')
        window = TimeRange('2026-01-01T08:00:00+08:00', '2026-01-02T00:00:00Z')
        self.assertEqual(window.start, '2026-01-01T00:00:00Z')
        self.assertFalse(window.contains('2026-01-02T00:00:00Z'))

    def test_observation_keeps_zero_but_rejects_invalid_numbers_and_units(self):
        self.assertEqual(Observation('resting_heart_rate', 0, 'bpm', 'synthetic', '2026-01-01T00:00:00Z').value, 0)
        for value in [True, math.nan, math.inf, -1, '60']:
            with self.subTest(value=value), self.assertRaises(HealthError):
                Observation('resting_heart_rate', value, 'bpm', 'synthetic', '2026-01-01T00:00:00Z')
        with self.assertRaises(HealthError):
            Observation('resting_heart_rate', 60, 'kcal', 'synthetic', '2026-01-01T00:00:00Z')

    def test_runtime_paths_do_not_depend_on_current_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = RuntimePaths.resolve(tmp)
            self.assertEqual(paths.data, Path(tmp).resolve() / 'data')
            self.assertEqual(paths.output, Path(tmp).resolve() / 'output')
            self.assertEqual(RuntimePaths.resolve(tmp, output_dir='exports').output, Path(tmp).resolve() / 'exports')

    def test_subsecond_time_ranges_compare_instants_not_text(self):
        window = TimeRange('2026-01-01T00:00:00Z', '2026-01-01T00:00:00.500000Z')
        self.assertTrue(window.contains('2026-01-01T00:00:00.250000Z'))
        item = Observation('resting_heart_rate', 60, 'bpm', 'synthetic', window.start, window.end)
        self.assertEqual(item.end, '2026-01-01T00:00:00.500000Z')

    def test_runtime_and_output_cannot_live_inside_the_package(self):
        import core
        package = Path(core.__file__).parent
        with tempfile.TemporaryDirectory() as tmp:
            for root, output in [(package / 'data', None), (tmp, package), (tmp, package / 'generated')]:
                with self.subTest(root=root, output=output), self.assertRaises(HealthError):
                    RuntimePaths.resolve(root, output_dir=output)


class HeartRateTests(unittest.TestCase):
    start = '2026-01-01T08:00:00+08:00'
    end = '2026-01-01T00:02:00Z'

    def test_sample_and_window_boundaries(self):
        for payload, end in (
            (e.HeartRate('point', 0), None),
            (e.HeartRate('interval_value', 72.5), self.end),
            (e.HeartRate('window_summary', mean_bpm=72.5), self.end),
            (e.HeartRate('window_summary', maximum_bpm=80, window_open=True), None),
        ):
            with self.subTest(payload=payload):
                e.Projection('hr', 'heart_rate', payload, self.start, end)
                with self.assertRaises(ValueError):
                    e.Projection('hr', 'heart_rate', payload, self.start, None if end else self.end)
                with self.assertRaises(ValueError):
                    e.Projection('hr', 'heart_rate', payload, self.start, '2026-01-01T00:00:00Z')

    def test_representative_is_independent_of_standard_bounds(self):
        window = e.HeartRate('window_summary', minimum_bpm=60, representative_bpm=50)
        self.assertEqual(e.decode_payload('heart_rate', asdict(window)), window)
        for changes in (dict(median_bpm=50), dict(bpm=60), dict(mean_bpm=True),
                        dict(maximum_bpm=math.inf), dict(representative_bpm=-1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                e.decode_payload('heart_rate', asdict(window) | changes)

    def test_estimate_location_is_independent_of_input_samples_and_lookback(self):
        sample = e.EntityRelation('derived_from', e.SourceReference('demo', 'samples', '1'))
        event = e.EntityRelation('assessment_of', e.SourceReference('demo', 'sessions', '2'))
        estimate = e.HeartRateEstimate('resting', 60, 7, (sample,))
        with self.assertRaises(ValueError):
            e.Projection('weekly', 'heart_rate_estimate', estimate)
        dated = e.Projection('weekly', 'heart_rate_estimate', estimate, reporting_date='2026-01-01')
        self.assertIsNone(dated.start)
        walking = e.HeartRateEstimate('walking', 80, relations=(sample, event))
        decoded = e.decode_payload('heart_rate_estimate', json.loads(json.dumps(asdict(walking))))
        self.assertEqual(decoded, walking)
        e.Projection('walk', 'heart_rate_estimate', decoded)
        with self.assertRaises(ValueError):
            e.Projection('walk', 'heart_rate_estimate', decoded, end=self.end)

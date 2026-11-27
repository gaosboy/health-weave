import math
import tempfile
import unittest
from pathlib import Path

from health_app.config import RuntimePaths
from health_app.language.models import HealthError, TimeRange
from health_app.language.health.observation import Observation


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
        import health_app
        package = Path(health_app.__file__).parent
        with tempfile.TemporaryDirectory() as tmp:
            for root, output in [(package / 'data', None), (tmp, package), (tmp, package / 'generated')]:
                with self.subTest(root=root, output=output), self.assertRaises(HealthError):
                    RuntimePaths.resolve(root, output_dir=output)

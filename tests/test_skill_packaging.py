import importlib.util
from pathlib import Path
import tempfile
import subprocess
import sys
import tomllib
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class SkillPackagingTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('skill_build', ROOT / 'ops/skills/build.py')
        self.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.builder)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.version = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['version']

    def wheel(self, version, name='health-weave'):
        wheel = self.root / f'health_weave-{version}-py3-none-any.whl'
        with zipfile.ZipFile(wheel, 'w') as archive:
            archive.writestr(f'health_weave-{version}.dist-info/METADATA', f'Name: {name}\nVersion: {version}\n')
            archive.writestr('core/__init__.py', '')
        return wheel

    def test_package_is_self_contained_versioned_and_excludes_neighbor_files(self):
        wheel = self.wheel(self.version)
        (self.root / 'private-config.json').write_text('synthetic private configuration')
        result = self.builder.package_skill(wheel, self.root / 'output')
        self.assertEqual(result.name, f'health-weave-{self.version}.skill.zip')
        with zipfile.ZipFile(result) as archive:
            names = set(archive.namelist())
            self.assertEqual(names, {'health-weave/SKILL.md', 'health-weave/scripts/install.py',
                                     'health-weave/assets/' + wheel.name})
            self.assertEqual(archive.read('health-weave/assets/' + wheel.name), wheel.read_bytes())
            skill = archive.read('health-weave/SKILL.md').decode()
            self.assertIn(f'version: "{self.version}"', skill)
            self.assertNotIn('${version}', skill)

    def test_mismatched_version_does_not_publish_a_package(self):
        with self.assertRaises(ValueError):
            self.builder.package_skill(self.wheel('99.0.0'), self.root / 'output')
        self.assertFalse((self.root / 'output').exists())

    def test_wrong_distribution_does_not_publish_a_package(self):
        with self.assertRaises(ValueError):
            self.builder.package_skill(self.wheel(self.version, 'other-app'), self.root / 'output')
        self.assertFalse((self.root / 'output').exists())

    def test_installer_preserves_non_environment_directory(self):
        result = self.builder.package_skill(self.wheel(self.version), self.root / 'output')
        with zipfile.ZipFile(result) as archive:
            archive.extractall(self.root / 'unpacked')
        prefix = self.root / 'existing'
        prefix.mkdir()
        sentinel = prefix / 'keep.txt'
        sentinel.write_text('synthetic user file')
        completed = subprocess.run([sys.executable, str(self.root / 'unpacked/health-weave/scripts/install.py'), '--prefix', str(prefix)], capture_output=True, text=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn('nonempty', completed.stderr)
        self.assertEqual(sentinel.read_text(), 'synthetic user file')

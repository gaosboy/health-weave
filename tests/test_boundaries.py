import ast
from importlib.util import resolve_name
from pathlib import Path
import unittest


class DependencyTests(unittest.TestCase):
    def test_language_engine_and_applications_keep_dependency_direction(self):
        root = Path(__file__).resolve().parents[1] / 'core'
        for file in root.rglob('*.py'):
            relative = file.relative_to(root)
            parts = ('core',) + relative.with_suffix('').parts
            package = '.'.join(parts[:-1])
            layer = relative.parts[0]
            for node in ast.walk(ast.parse(file.read_text())):
                names = []
                if isinstance(node, ast.ImportFrom):
                    names = [resolve_name('.' * node.level + (node.module or ''), package) if node.level else node.module or '']
                elif isinstance(node, ast.Import):
                    names = [entry.name for entry in node.names]
                for name in names:
                    with self.subTest(file=str(relative), dependency=name):
                        self.assertFalse(name.startswith(('oura_app', 'archive')))
                        if layer == 'language' and name.startswith('core.'):
                            self.assertTrue(name.startswith('core.language'))
                        if layer == 'engine':
                            self.assertFalse(name.startswith(('core.applications', 'core.adapters', 'core.toolchain', 'core.bootstrap')))
                        if layer == 'applications':
                            self.assertFalse(name.startswith(('core.engine', 'core.adapters')))

import ast
from importlib.util import resolve_name
from pathlib import Path
import unittest


class DependencyTests(unittest.TestCase):
    def test_language_engine_and_applications_keep_dependency_direction(self):
        root = Path(__file__).resolve().parents[1] / 'health_app'
        for file in root.rglob('*.py'):
            relative = file.relative_to(root)
            parts = ('health_app',) + relative.with_suffix('').parts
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
                        if layer == 'language' and name.startswith('health_app.'):
                            self.assertTrue(name.startswith('health_app.language'))
                        if layer == 'engine':
                            self.assertFalse(name.startswith(('health_app.applications', 'health_app.adapters', 'health_app.toolchain', 'health_app.bootstrap')))
                        if layer == 'applications':
                            self.assertFalse(name.startswith(('health_app.engine', 'health_app.adapters')))

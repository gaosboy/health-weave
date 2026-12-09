from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest

from core.applications.cli.oura import guide
from core.language.models import HealthError


class LocalReferences(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'img':
            self.images.append(values)
        if tag in ('a', 'link') and values.get('href'):
            self.links.append(values['href'])


class SharedResourceTests(unittest.TestCase):
    def test_exported_guide_languages_share_images_and_links_work(self):
        with tempfile.TemporaryDirectory() as root:
            for language, filename in [('zh', 'oura-registration-zh.html'), ('en', 'oura-registration.html')]:
                result = guide(Path(root), language=language, open_browser=lambda url: False)
                path = Path(result['path'])
                self.assertEqual(path.name, filename)
                html = path.read_text()
                parsed = LocalReferences()
                parsed.feed(html)
                self.assertEqual(len(parsed.images), 4)
                self.assertEqual([image['src'] for image in parsed.images],
                                 ['imgs/img-1.png', 'imgs/img-2.png', 'imgs/img-3.png', 'imgs/img-4.png'])
                for element in parsed.images:
                    self.assertTrue(element.get('alt'))
                    self.assertTrue((path.parent / element['src']).is_file())
                for href in parsed.links:
                    if href.startswith(('#', 'https:', 'data:')):
                        continue
                    self.assertTrue((path.parent / href.split('#')[0]).is_file(), href)
                opposite = 'oura-registration.html' if language == 'zh' else 'oura-registration-zh.html'
                self.assertIn(opposite, parsed.links)
            self.assertEqual(len(list((Path(root) / 'guides/imgs').glob('*.png'))), 4)
            self.assertFalse((Path(root) / 'guides/__init__.py').exists())

    def test_invalid_language_does_not_create_output_files(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(HealthError):
                guide(Path(root), language='../private', open_browser=lambda url: False)
            self.assertEqual(list(Path(root).iterdir()), [])

import tempfile
import unittest

from core.bootstrap import bootstrap
from core.adapters.link.demo import DemoLink
from core.applications.plugins import load_applications
from core.applications.analyzers.summary import SummaryAnalyzer
from core.language.models import HealthError


class ComponentTests(unittest.TestCase):
    def test_adapter_side_rejects_duplicate_or_incompatible_components(self):
        class FutureLink(DemoLink):
            contract_version = '99'

        for factories, code in [((DemoLink, DemoLink), 'DUPLICATE_COMPONENT'), ((FutureLink,), 'CONTRACT_INCOMPATIBLE')]:
            with tempfile.TemporaryDirectory() as root, self.assertRaises(HealthError) as error:
                bootstrap(root, demo_keys=True, link_factories=factories)
            self.assertEqual(error.exception.code, code)

    def test_application_side_rejects_incompatible_or_incomplete_components(self):
        class FutureAnalyzer(SummaryAnalyzer):
            contract_version = '99'

        class IncompleteAnalyzer(SummaryAnalyzer):
            run = None

        for component in [FutureAnalyzer, IncompleteAnalyzer]:
            with self.subTest(component=component):
                with self.assertRaises(HealthError) as error:
                    load_applications(analyzer_factories=[component])
                self.assertEqual(error.exception.code, 'CONTRACT_INCOMPATIBLE')

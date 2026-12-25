"""The portal, the guides and the folder of the earlier client give the same command to install `kairos-mem`: one version, the one of `recommendedKairosMem`."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
GUIDES = ('docs/install.md', 'docs/install.es.md', 'client/README.md', 'client/README.es.md')
PACKAGE = re.compile(r'releases/download/kairos-mem--v(\d+\.\d+\.\d+)/daycry-kairos-mem-(\d+\.\d+\.\d+)\.tgz')


def packages(text):
    return PACKAGE.findall(text)


class RecommendedKairosMemTests(unittest.TestCase):
    def test_the_guides_install_the_version_that_the_portal_recommends(self):
        panel = (ROOT / 'web/src/agent-panel.ts').read_text(encoding='utf-8')
        version = re.search(r"^export const recommendedKairosMem = '(\d+\.\d+\.\d+)';", panel, re.MULTILINE)
        self.assertIsNotNone(version, 'agent-panel.ts no longer exports recommendedKairosMem')
        for name in GUIDES:
            with self.subTest(guide=name):
                found = packages((ROOT / name).read_text(encoding='utf-8'))
                self.assertTrue(found, 'the guide no longer gives the command: take it out of GUIDES')
                self.assertEqual(set(found), {(version[1], version[1])})

    def test_a_link_with_two_different_versions_is_read_as_it_is(self):
        self.assertEqual(packages('x/releases/download/kairos-mem--v1.2.3/daycry-kairos-mem-1.2.4.tgz'), [('1.2.3', '1.2.4')])


if __name__ == '__main__':
    unittest.main()

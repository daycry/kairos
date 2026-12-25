"""T-96: a comment, a message or a configuration file that sends the reader to a page of `docs/` names one that exists and, when it also names the section, a heading of that page.
`docs/operations.md` became the index of the guides: it holds no detail, so nothing sends there for one."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
# What an operator opens, and the code that explains itself with the guides. `schema_history.py` keeps the text of earlier releases, and the tests and the portal have their own readers.
FILES = sorted({ROOT / name for name in ('.env.example', '.github/workflows/ci.yml', '.github/workflows/e2e.yml', '.github/workflows/dependency-audit.yml', '.github/e2e/Dockerfile',
                                         '.github/workflows/publish-images.yml', 'server/memory_platform/Caddyfile.example', 'server/memory_platform/schema.sql', 'server/memory_platform/Dockerfile')}
               | set(ROOT.glob('docker-compose*.yml')) | {path for folder in ('scripts', 'server/memory_platform', 'mcp/kairos_mcp', 'packaging/standalone') for path in (ROOT / folder).glob('*.py')})
PAGE = re.compile(r'(?<![\w/.-])docs/([a-z][a-z-]*(?:\.es)?\.md)`?(?:(?:,| \()\s*(?:#\s*)?["«]([^"»]+)["»])?')


def references(text):
    return [(match[1], match[2]) for match in PAGE.finditer(text)]


def headings(page):
    return [re.sub(r'<[^>]*>|`', '', line).strip() for line in re.findall(r'^#+ (.+?)\s*$', (ROOT / 'docs' / page).read_text(encoding='utf-8'), re.MULTILINE)]


class DocReferenceTests(unittest.TestCase):
    def test_the_pages_and_the_sections_that_the_code_names_exist(self):
        found = 0
        for path in FILES:
            for page, section in references(path.read_text(encoding='utf-8')):
                found += 1
                with self.subTest(file=path.relative_to(ROOT).as_posix(), page=page, section=section):
                    self.assertTrue((ROOT / 'docs' / page).is_file())
                    self.assertNotEqual(page, 'operations.md', 'the index has no details: name the page and the section')
                    if section:
                        self.assertTrue(any(heading.startswith(section) for heading in headings(page)), f'no heading of docs/{page} starts with it')
        self.assertGreater(found, 20, 'the pattern no longer reads the references')

    def test_a_reference_is_read_with_its_section_also_across_two_lines_of_a_comment(self):
        self.assertEqual(references('see docs/a-b.md, "One".\n  # docs/c.md,\n  # "Two") and (`docs/d.es.md` («Tres»), docs/roadmap/x/e.md, docs/contracts/f.json'),
                         [('a-b.md', 'One'), ('c.md', 'Two'), ('d.es.md', 'Tres')])


if __name__ == '__main__':
    unittest.main()

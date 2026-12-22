"""Every public page exists in English (`X.md`, the default) and in Spanish (`X.es.md`), with the same headings, and its relative links lead somewhere.

A page still in one language is listed in PENDING. The list can only shrink: the test also fails when a listed page already has its pair.
"""
import importlib.util
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]

# Second batch: when a page gets its `X.es.md`, remove it from here. The goal is an empty set.
PENDING = {
    'client/README.md',
    'docs/cli-parser-research.md',
    'docs/code-analysis.md',
    'docs/configuration.md',
    'docs/identity.md',
    'docs/integration.md',
    'docs/manual.md',
    'docs/operations.md',
    'docs/release-cli.md',
    'mcp/README.md',
    'packaging/standalone/README.md',
}

# Not pages of the public documentation, each with its reason.
EXCLUDED = {
    'CLAUDE.md': 'instructions for agents',
    'docs/contracts/fixtures/kairos-mem/README.md': 'vendored from daycry/kairos-mem: index.json pins its SHA-256 and test_capture_fixtures.py the exact set of files; '
                                                    'docs/contracts/README.md describes the events in both languages',
    'server/memory_platform/tests/retrieval_eval/README.md': 'notes of a test data set',
}
EXCLUDED_FOLDERS = ('docs/roadmap/', 'docs/knowledge/')  # work ledgers and project memory
CHANGELOG = 'CHANGELOG.md'  # it links its other language in the introduction, not in the first line

FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
HEADING = re.compile(r'^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$')
LINK = re.compile(r'!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)|(?:src|href)="([^"]+)"')


def tracked_pages():
    """The Markdown files that git tracks or would track (never ignored ones), so a new page cannot escape the check."""
    listing = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', '*.md'],
                             capture_output=True, check=True).stdout.decode('utf-8')
    return sorted({name for name in listing.split('\0') if name and (ROOT / name).is_file()})


def public_pages():
    return [name for name in tracked_pages() if name not in EXCLUDED and not name.startswith(EXCLUDED_FOLDERS)]


def spanish(name):
    return name.removesuffix('.md') + '.es.md'


def prose(text):
    """The lines outside the fenced blocks."""
    fence = None
    for line in text.splitlines():
        match = FENCE.match(line)
        if match and (fence is None or line.strip().startswith(fence)):
            fence = match.group(1) if fence is None else None
        elif fence is None:
            yield line


def headings(text):
    return [(len(match.group(1)), match.group(2)) for match in map(HEADING.match, prose(text)) if match]


def anchors(text):
    """The anchors GitHub gives to the headings of a page."""
    found, seen = set(), {}
    for _, title in headings(text):
        title = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', title)
        slug = re.sub(r'[^\w\- ]', '', title.lower()).replace(' ', '-')
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        found.add(f'{slug}-{count}' if count else slug)
    return found


def links(text):
    """The relative targets of a page; a code span is not a link."""
    body = re.sub(r'(`+)(?:(?!\1).)*\1', 'code', '\n'.join(prose(text)))
    for match in LINK.finditer(body):
        target = match.group(1) or match.group(2)
        if not re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:|//', target):
            yield target


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


class BilingualDocsTests(unittest.TestCase):
    def setUp(self):
        self.pages = public_pages()
        self.english = [name for name in self.pages if not name.endswith('.es.md')]
        self.done = [name for name in self.english if name not in PENDING]

    def test_the_lists_name_real_pages(self):
        self.assertIn('README.md', self.done)
        for name in sorted(PENDING | set(EXCLUDED)):
            self.assertTrue((ROOT / name).is_file(), f'{name} does not exist: remove it from the list')

    def test_every_page_has_its_pair(self):
        for name in self.pages:
            with self.subTest(page=name):
                if name.endswith('.es.md'):
                    self.assertTrue((ROOT / (name.removesuffix('.es.md') + '.md')).is_file(), f'{name} has no English page')
                elif name in PENDING:
                    self.assertFalse((ROOT / spanish(name)).is_file(), f'{name} has its Spanish page: remove it from PENDING')
                else:
                    self.assertTrue((ROOT / spanish(name)).is_file(), f'{name} has no Spanish page ({spanish(name)})')

    def test_the_first_line_links_the_other_language(self):
        for name in self.done:
            if name == CHANGELOG or not (ROOT / spanish(name)).is_file():
                continue
            with self.subTest(page=name):
                stem = Path(name).stem
                self.assertEqual(read(name).splitlines()[0], f'**English** · [Español]({stem}.es.md)')
                self.assertEqual(read(spanish(name)).splitlines()[0], f'[English]({stem}.md) · **Español**')

    def test_both_languages_have_the_same_headings(self):
        for name in self.done:
            if not (ROOT / spanish(name)).is_file():
                continue
            with self.subTest(page=name):
                levels = [[level for level, _ in headings(read(page))] for page in (name, spanish(name))]
                self.assertEqual(levels[0], levels[1], f'{name} and {spanish(name)} do not have the same headings')

    def test_relative_links_exist(self):
        """In every page the target must exist. In a finished page its anchor too, and a Spanish page links the Spanish edition when there is one."""
        finished = set(self.done) | {spanish(name) for name in self.done}
        for name in self.pages:
            folder = (ROOT / name).parent
            for target in links(read(name)):
                with self.subTest(page=name, link=target):
                    path, _, anchor = target.partition('#')
                    file = (folder / unquote(path)).resolve() if path else ROOT / name
                    self.assertTrue(file.exists(), f'{name} links {target}, which does not exist')
                    self.assertTrue(file.is_relative_to(ROOT), f'{name} links {target}, outside the repository')
                    if name not in finished or name.startswith('CHANGELOG'):
                        continue
                    if anchor and file.suffix == '.md':
                        self.assertIn(unquote(anchor), anchors(file.read_text(encoding='utf-8')), f'{name} links {target}: no heading has that anchor')
                    own = file == (ROOT / (name.removesuffix('.es.md') + '.md')).resolve()  # the language link of the first line
                    if name.endswith('.es.md') and file.suffix == '.md' and not file.name.endswith('.es.md') and not own:
                        self.assertFalse(file.with_name(file.stem + '.es.md').exists(), f'{name} links {target}, which has a Spanish edition')


class HandbookLanguageTests(unittest.TestCase):
    """The handbook of the portal is in Spanish: it takes the Spanish edition of each page when there is one."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('build_handbook', ROOT / 'scripts/build-handbook.py')
        cls.handbook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.handbook)

    def test_it_takes_the_spanish_edition(self):
        for name in self.handbook.PAGES:
            with self.subTest(page=name):
                expected = spanish(name) if (ROOT / 'docs' / spanish(name)).is_file() else name
                self.assertEqual(self.handbook.edition(ROOT / 'docs', name), expected)
        self.assertEqual(self.handbook.edition(ROOT / 'docs', 'index.md'), 'index.es.md')

    def test_the_language_line_and_the_marks_are_not_printed(self):
        self.assertEqual(self.handbook.LANGUAGE_LINE.sub('', '[English](index.md) · **Español**\n\n# Kairos\n'), '# Kairos\n')
        self.assertEqual(self.handbook.COMMENT_LINE.sub('', 'a\n\n<!-- H2: login -->\nb\n'), 'a\n\nb\n')

    def test_an_anchor_with_accents_reaches_its_heading(self):
        self.assertEqual(self.handbook.slugify('búsqueda-vectorial-pgvector'), self.handbook.slugify('Búsqueda vectorial (pgvector)'))
        self.assertEqual(self.handbook.slugify('se-retira-en-la-050'), self.handbook.slugify('se retira en la 0.5.0'))


if __name__ == '__main__':
    unittest.main()

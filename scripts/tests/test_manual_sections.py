"""The user manual follows the menu of the portal (T-94), and no guide sends the reader to a view of the menu it replaced.

The entries and their subpages are read from `web/src/portal-routes.ts`: one that is added there needs its section in `docs/manual.md` and in `docs/manual.es.md`.
In the English page the heading keeps the Spanish label, which is what the screen shows, with its translation in brackets.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTES = ROOT / 'web/src/portal-routes.ts'
MANUALS = {'en': ROOT / 'docs/manual.md', 'es': ROOT / 'docs/manual.es.md'}
# The labels that only the menu of 0.7.0 and earlier had. «Operaciones», «Memoria» and «Sesiones» are not here: the new menu keeps them.
OLD_LABELS = ('Mi trabajo', 'Memoria y aprendizajes', 'Observaciones', 'Reglas del proyecto', 'Actividad', 'Consultar corpus', 'Buscar y contexto', 'Sesiones y agentes',
              'Historia', 'Mapa', 'Configuración', 'Tokens y claves', 'Mis tokens y claves', 'Claves para agentes', 'Proyectos y políticas')
OLD_LABEL = re.compile(r'(?:\*\*|<strong>|→ )(' + '|'.join(OLD_LABELS) + r')(?=\*\*|</strong>| →)')
EARLIER = re.compile(r'\b0\.[1-7]\.\d+\b')  # a line that names an earlier version gives the name it had then
HISTORY = ('docs/roadmap/', 'docs/knowledge/', 'CHANGELOG')


def menu(source):
    """[(title of the entry, [titles of its tabs])] of `entries` in portal-routes.ts, without «Mi cuenta», which is in the header."""
    block = re.search(r'^export const entries\b.*?= \{\n(.*?)^\};', source, re.S | re.M).group(1)
    entries = []
    for part in re.split(r'^  (?=\w+: \{)', block, flags=re.M)[1:]:
        view, title = re.match(r"(\w+): \{ title: '([^']+)'", part).groups()
        tabs = re.findall(r"\{ id: '[^']+', title: '([^']+)'", part)
        if len(tabs) != part.count('{ id:'):
            raise ValueError('A tab of ' + view + ' cannot be read')
        if view != 'account':
            entries.append((title, tabs))
    return entries


def sections(text):
    """[(heading of level 2, [its headings of level 3])], without the translation in brackets nor what is inside a code block."""
    text = re.sub(r'^```.*?^```', '', text.replace('\r\n', '\n'), flags=re.S | re.M)
    found = []
    for level, heading in re.findall(r'^(##|###) (.+)$', text, re.M):
        name = re.sub(r' \([^)]*\)$', '', heading.strip())
        if level == '##':
            found.append((name, []))
        elif found:
            found[-1][1].append(name)
    return found


def missing(entries, text):
    """What the menu has and the manual does not: `Entry` or `Entry → Tab`."""
    written = sections(text)
    absent = []
    for title, tabs in entries:
        own = [children for name, children in written if name == title]
        if len(own) != 1:
            absent.append(title)
            continue
        absent += [title + ' → ' + tab for tab in tabs if tab not in own[0]]
    return absent


class ManualSectionsTests(unittest.TestCase):
    def setUp(self):
        self.entries = menu(ROUTES.read_text(encoding='utf-8'))
        self.manuals = {language: path.read_text(encoding='utf-8') for language, path in MANUALS.items()}

    def test_the_menu_is_read_whole_from_the_code(self):
        views = re.search(r'^export type View = (.+);$', ROUTES.read_text(encoding='utf-8'), re.M).group(1).count("'") // 2
        self.assertEqual(len(self.entries), views - 1, 'every view but «Mi cuenta» is an entry of the menu')
        self.assertIn(('Memoria', ['Memorias', 'Reglas', 'Documentos', 'Papelera']), self.entries)

    def test_every_entry_and_subpage_has_its_section_in_both_languages(self):
        for language, text in self.manuals.items():
            with self.subTest(language=language):
                self.assertEqual(missing(self.entries, text), [], 'docs/' + MANUALS[language].name + ' has no section for these pages of the portal')

    def test_the_sections_follow_the_order_of_the_menu(self):
        titles = [title for title, _ in self.entries]
        for language, text in self.manuals.items():
            with self.subTest(language=language):
                self.assertEqual([name for name, _ in sections(text) if name in titles], titles)

    def test_a_missing_entry_or_subpage_is_found(self):
        page = '## Inicio (Home)\n\n## Buscar (Search)\n\n### Contexto (Context)\n\n```\n## Memoria\n```\n'
        self.assertEqual(missing([('Inicio', []), ('Buscar', ['Contexto', 'Preguntar']), ('Memoria', ['Reglas'])], page), ['Buscar → Preguntar', 'Memoria'])

    def test_no_guide_sends_to_a_view_of_the_old_menu(self):
        listed = subprocess.run(['git', 'ls-files', '-z', '*.md', 'web/*.html'], cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8').split('\0')
        guides = [name for name in listed if name and not name.startswith(HISTORY)]
        self.assertIn('docs/manual.md', guides)
        stale = [f'{name}:{number} {match.group(1)}' for name in guides for number, line in enumerate((ROOT / name).read_text(encoding='utf-8').splitlines(), 1)
                 for match in OLD_LABEL.finditer(line) if not EARLIER.search(line)]
        self.assertEqual(stale, [])


if __name__ == '__main__':
    unittest.main()

"""The redaction reads a secret name with Markdown marks as it reads the same name without them. Every value is synthetic."""
import itertools
import json
import re
import unittest
from pathlib import Path

from memory_platform.errors import MemoryError
from memory_platform.observability import redact_log
from memory_platform.privacy import REDACTED, _sanitize_text, has_sensitive, sanitize_payload, work_units


CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/redaction-cases.json'
NAMES = ('password', 'DB_PASSWORD', 'apiKey', 'client-secret', '_auth', 'key', 'username', 'authorization')
MARKS = (('**', '**'), ('*', '*'), ('_', '_'), ('__', '__'), ('`', '`'), ('***', '***'),
         ('**`', '`**'), ('_**', '**_'), ('**_', '_**'), ('`**', '**`'))
# (separator without marks, and whether the marks can close after it: `**name:** v`)
SEPARATORS = ((': ', True), (':\n', True), ('=', False), (' = ', False), (' => ', False), ('\uff1a', False))
VALUES = (
    'Qx7aWv8b', 'Qx7a Wv8b', 'Qx7a,Wv8b;c', '"Qx7a Wv8b"', "'Qx7a'", 'Bearer Qx7aWv8bZz', '[Qx7a, b]', '{"a": 1}', '$(cat f)',
    '${X}', 'changeme', 'true', 'aB3dE6gH9jK2mN5pQ8sT1vW4', '|\n  Qx7a\n  b', '- Qx7a b\n- c', '* Qx7a b\n* c', '1. Qx7a b\n2. c',
    '1) Qx7a', '\u2022 Qx7a', '+ Qx7a', '> Qx7a b', '> - Qx7a', '; Qx7a', '`Qx7a`', '**Qx7a**', '`` Qx7a ``', '```\nQx7a\n```', '"Qx7a',
)
CONTEXTS = (('', ''), ('- ', '\nnext: line'), ('see the ', ' tail'), ('x `y`, ', ' and token=Zz9y'))


def scan(text):
    try:
        return _sanitize_text(text)[0]
    except MemoryError as error:
        return error.code


def without_marks_around_markers(text):
    """The marks around a value stay after a name with marks, and go with the value after a plain name."""
    return re.sub(r'[*_`]+\s*(' + re.escape(REDACTED) + r')\s*[*_`]+', r'\1', text)


class MarkdownNamesTests(unittest.TestCase):
    def test_a_name_with_marks_gives_the_result_of_the_name_without_them(self):
        compared = 0
        for index, (name, (opens, closes), (separator, after), value) in enumerate(itertools.product(NAMES, MARKS, SEPARATORS, VALUES)):
            before, tail = CONTEXTS[(index + index // len(VALUES)) % len(CONTEXTS)]  # each value in every context
            plain = scan(before + name + separator + value + tail)
            heads = [opens + name + closes + separator]
            if after:
                heads.append(opens + name + separator[0] + closes + separator[1:])
            for head in heads:
                text = before + head + value + tail
                output = scan(text)
                compared += 1
                if output == plain:  # refused with the same code
                    continue
                self.assertTrue(output.startswith(before + head), text)
                output = before + name + separator + output[len(before + head):]
                self.assertEqual(without_marks_around_markers(output), without_marks_around_markers(plain), text)
        self.assertGreater(compared, 15000)

    def test_every_public_function_agrees_and_a_second_pass_changes_nothing(self):
        for name, (opens, closes), value in itertools.product(('password', 'key', 'username'), MARKS, VALUES):
            text = opens + name + ':' + closes + ' ' + value + ' tail'
            with self.subTest(text=text):
                output = scan(text)
                if output == 'invalid_secret_assignment':
                    self.assertEqual(redact_log(text), REDACTED)
                    continue
                self.assertEqual(scan(output), output)
                self.assertEqual(has_sensitive(text), output != text)
                self.assertFalse(has_sensitive(output))
                self.assertEqual(redact_log(text), output)
                self.assertEqual(sanitize_payload({'content': text}), ({'content': output}, output != text))
                self.assertEqual(json.loads(scan(json.dumps({'note': text})))['note'], output)

    def test_marks_that_do_not_open_on_the_line_are_not_marks(self):
        for text, expected in (
            ('PASSWORD=*** USER=bob', 'PASSWORD=' + REDACTED + ' USER=bob'),
            ('**title**\nPASSWORD=** USER=bob', '**title**\nPASSWORD=' + REDACTED + ' USER=bob'),
            ('a ** b PASSWORD=** USER=bob', 'a ** b PASSWORD=' + REDACTED + ' USER=bob'),
            ('snake_case TOKEN=_ next', 'snake_case TOKEN=' + REDACTED + ' next'),
            ('**title**\npassword**: Qx7a', '**title**\npassword**: Qx7a'),
            ('*password**: Qx7a', '*password**: Qx7a'),
            ('x __y__ __auth_: Qx7a', 'x __y__ __auth_: ' + REDACTED),
            ('__x _auth__: Qx7a', '__x _auth__: ' + REDACTED),
            ('_x_ **password**: * keep', '_x_ **password**: ' + REDACTED + ' keep'),
            ('`**password**: Qx7a` and more', '`**password**: ' + REDACTED + '` and more'),
            ('Set `token=` then restart', 'Set `token=` then restart'),
        ):
            with self.subTest(text=text):
                self.assertEqual(scan(text), expected)

    def test_a_value_over_two_lines_that_joins_them_is_stable(self):
        text = '**pwd: "Qx7a\nWv8b" token**: Zz9y'
        output = scan(text)
        self.assertEqual(output, '**pwd: "' + REDACTED + '" token**: ' + REDACTED)
        self.assertEqual(scan(output), output)

    def test_a_yaml_block_that_starts_with_a_quote_mark_is_still_a_block(self):
        self.assertEqual(scan('password:\n>\n  Qx7a Wv8b\n  Zz9y\nnext'), 'password:\n>\n  ' + REDACTED + '\nnext')
        self.assertEqual(scan('password: >\n  Qx7a Wv8b\nnext'), 'password: >\n  ' + REDACTED + '\nnext')

    def test_a_list_ends_where_another_kind_of_list_or_a_sibling_starts(self):
        for text, expected in (
            ('* Password:\n* User: bob', '* Password:\n' + REDACTED + ' User: bob'),
            ('1. Password:\n* Qx7a\n2. User: bob', '1. Password:\n* ' + REDACTED + '\n2. User: bob'),
            ('Password:\n- Qx7a\n* keep', 'Password:\n- ' + REDACTED + '\n* keep'),
            ('Password:\n1. Qx7a\n1) keep', 'Password:\n1. ' + REDACTED + '\n1) keep'),
        ):
            with self.subTest(text=text):
                self.assertEqual(scan(text), expected)

    def test_what_is_outside_the_rules_stays_as_it_was(self):
        for text in ('| password | Qx7a |', '### Password\nQx7a', 'the **password** is Qx7a', '**API key:** Qx7a'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), text)

    def test_the_shared_cases_give_one_result_in_every_path(self):
        cases = [case for case in json.loads(CONTRACT.read_text(encoding='utf-8'))['cases'] if case['id'].startswith('markdown-')]
        self.assertGreaterEqual(len(cases), 50)
        for case in cases:
            with self.subTest(case=case['id']):
                output = scan(case['input'])
                self.assertEqual(has_sensitive(case['input']), bool(case['must_remove']))
                self.assertEqual(redact_log(case['input']), output)


class MarkdownCostTests(unittest.TestCase):
    """The marks are read once: the work grows with the text, and a long hostile text is far from its budget or is refused."""

    FAMILIES = {
        'asterisks': lambda size: '*' * size, 'backticks': lambda size: '`' * size, 'underscores': lambda size: '_' * size,
        'spaced asterisks': lambda size: '** ' * (size // 3), 'asterisks after a name': lambda size: 'password:' + '*' * size,
        'backticks after a name': lambda size: 'password:' + '`' * size, 'quote marks': lambda size: 'password:\n' + '> ' * (size // 2),
        'empty quotes': lambda size: 'password:\n' + '>\n' * (size // 2), 'marks far from their name': lambda size: '*x ' * (size // 3) + 'pwd:* v',
        'bold names': lambda size: '**password:** x ' * (size // 16), 'names that nothing opens': lambda size: 'pwd**: x ' * (size // 9),
        'code names': lambda size: '`token`: v ' * (size // 11), 'list': lambda size: 'password:\n' + '1. x\n' * (size // 5),
    }

    def test_the_units_grow_with_the_text(self):
        for family, make in self.FAMILIES.items():
            with self.subTest(family=family):
                small, large = work_units(make(8000)), work_units(make(128000))
                self.assertLessEqual(large, 16 * small + 20000)
                self.assertLess(large, 128 * 128000)

    def test_two_hundred_thousand_marks_are_answered(self):
        for family, make in self.FAMILIES.items():
            with self.subTest(family=family):
                self.assertNotIn(scan(make(200000)), ('redaction_budget_exceeded', 'invalid_capture_text'))


if __name__ == '__main__':
    unittest.main()

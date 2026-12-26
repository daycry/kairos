"""The pass that reads the secret names with Markdown format, and the values below their YAML properties, after every other rule. Every value is synthetic."""
import itertools
import json
import random
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_platform import privacy
from memory_platform.errors import MemoryError
from memory_platform.observability import redact_log
from memory_platform.privacy import REDACTED, _sanitize_text, has_sensitive, sanitize_payload


CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/redaction-cases.json'
FIRST, SECOND = 'aB3dE6gH9jK2mN5pQ8sT1vW4', 'Zc4Xv7Bn1Mq8Lk5Jh2Gf9Dp3'
NAMES = ('password', 'DB_PASSWORD', 'apiKey', 'client-secret', 'authorization', 'key')
MARKS = (('**', '**'), ('*', '*'), ('_', '_'), ('__', '__'), ('`', '`'), ('***', '***'), ('**`', '`**'), ('_**', '**_'), ('**"', '"**'))
SEPARATORS = (': ', ':\n', ':\n\n', ':\r\n', ' = ', ' => ', '\uff1a')
VALUES = (
    '%s', '%s tail', '%s,%s;c', '"%s %s"', "'%s'", 'Bearer %s', '[%s, %s]', '{"a": "%s"}', '$(cat %s)', '- %s\n- %s', '* %s\n* %s',
    '1. %s\n2. %s', '1) %s', '\u2022 %s', '+ %s', '> %s', '> - %s', '`%s`', '**%s**', '`` %s ``', '```\n%s\n```', '~~~sh\n%s\n~~~', '(%s)',
    '<%s>', '%s.', '@%s', '*%s', '#%s', '- %s', '&a %s', '!t %s',
)
CONTEXTS = (('', ''), ('- ', '\nnext: line'), ('see the ', ' tail'), ('x `y`, ', ' and token=Zz9y'), ('> ', '\n> more'))


def scan(text):
    try:
        return _sanitize_text(text)[0]
    except MemoryError as error:
        return error.code


def without_the_pass():
    """The other rules by themselves."""
    return patch.object(privacy, '_redact_marked', lambda text, source, redact_keys: text)


class MarkdownNamesTests(unittest.TestCase):
    def test_what_goes_with_a_plain_name_goes_with_the_name_with_marks(self):
        compared = 0
        for index, (name, (opens, closes), separator, value) in enumerate(itertools.product(NAMES, MARKS, SEPARATORS, VALUES)):
            if (index + index // len(VALUES)) % 2:
                continue  # half of them, with every value after every name, mark and separator in turn
            before, tail = CONTEXTS[(index + index // len(VALUES)) % len(CONTEXTS)]
            value = value.replace('%s', FIRST, 1).replace('%s', SECOND, 1)
            with without_the_pass():
                plain = scan(before + name + separator + value + tail)
            text = before + opens + name + closes + separator + value + tail
            output = scan(text)
            for secret in (FIRST, SECOND):
                if secret in value and secret not in plain and not (name == 'key' and value.startswith(('-', '*', '1', '&', '!'))):
                    compared += 1
                    self.assertNotIn(secret, output, text)
        self.assertGreater(compared, 3500)

    def test_the_marks_can_close_after_the_separator(self):
        for name, (opens, closes), value in itertools.product(('password', 'DB_PASSWORD'), MARKS[:8], VALUES):
            value = value.replace('%s', FIRST, 1).replace('%s', SECOND, 1)
            for blank in ('\n', '\n\n') if '\n-' in value or '\n*' in value or '\n2' in value else (' ', '\n', '\n\n'):
                text = opens + name + ':' + closes + blank + value
                output = scan(text)
                self.assertNotIn(FIRST, output, text)
                self.assertNotIn(SECOND, output, text)

    def test_every_public_function_agrees_and_a_second_pass_changes_nothing(self):
        for name, (opens, closes), value in itertools.product(('password', 'key', 'username'), MARKS[:8], VALUES):
            text = opens + name + ':' + closes + ' ' + value.replace('%s', FIRST) + ' tail'
            with self.subTest(text=text):
                output = scan(text)
                self.assertEqual(scan(output), output)
                self.assertEqual(has_sensitive(text), output != text)
                self.assertFalse(has_sensitive(output))
                self.assertEqual(redact_log(text), output)
                self.assertEqual(sanitize_payload({'content': text}), ({'content': output}, output != text))
                self.assertEqual(json.loads(scan(json.dumps({'note': text})))['note'], output)

    def test_a_value_below_the_properties_of_its_name_is_hidden(self):
        properties = ('&a', '!t', '!!str', '&a !t')
        gaps = ('\n  ', '\n\n  ', '\r\n  ', '\n  # note\n  ', ' # note\n  ')
        values = ('%s', '"%s %s"', '- %s\n  - %s', '|\n    %s\n    %s', '>-\n    %s', '[%s,\n   %s]', '{a: %s}')
        for name, first, gap, second, value in itertools.product(('password', '"token"', '`pwd`', 'key'), properties, gaps, properties, values):
            if name == 'key' and value[0] not in '%-':
                continue  # the entropy of a value is asked of the first one
            value = value.replace('%s', FIRST, 1).replace('%s', SECOND, 1)
            for text in (name + ':\n  ' + first + gap + value, name + ': ' + first + gap + second + '\n  ' + value):
                output = scan(text + '\nuser: bob')
                self.assertNotIn(FIRST, output, text)
                if name != 'key':
                    self.assertNotIn(SECOND, output, text)
                self.assertTrue(output.endswith('\nuser: bob'), text)
                self.assertEqual(scan(output), output, text)

    def test_marks_that_do_not_open_on_the_line_are_not_marks(self):
        for text, expected in (
            ('PASSWORD=*** USER=bob', 'PASSWORD=' + REDACTED + ' USER=bob'),
            ('**title**\nPASSWORD=** USER=bob', '**title**\nPASSWORD=' + REDACTED + ' USER=bob'),
            ('snake_case TOKEN=_ next', 'snake_case TOKEN=' + REDACTED + ' next'),
            ('password**: Qx7a', 'password**: Qx7a'),
            ('Set `token=` then restart', 'Set `token=` then restart'),
        ):
            with self.subTest(text=text):
                self.assertEqual(scan(text), expected)

    def test_what_is_outside_the_rules_stays_as_it_was(self):
        for text in ('| **password** | Qx7a |', '### Password\nQx7a', 'the **password** is Qx7a', '**API key:** Qx7a',
                     '**password (prod)**: Qx7a', '`token`: the one of the header', '- **Password**:\n- another item'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), text)

    def test_the_type_of_a_field_is_not_its_value(self):
        for text in ('- `token`: string, required', '| `token`: | session id |', '`POST /oauth/token`: returns a session',
                     'Uso de `refresh_token`: opcional', '- `password`: string', '**secret**: Boolean.', '`token`: string | null',
                     '`token` = "string"', '`password`: obligatorio; `secret`: string (required)', '- `token`: string \u2013 the one of the user'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), text)
                self.assertFalse(has_sensitive(text))
        for value in ('string-' + FIRST, 'text)' + FIRST, 'date|' + FIRST, 'strings', 'required' + FIRST, 'string:' + FIRST):
            with self.subTest(value=value):
                self.assertEqual(scan('`password`: ' + value), '`password`: ' + REDACTED)

    def test_the_steps_under_a_title_stay(self):
        steps = ('Open the settings page', 'Select a name for it', 'Copy the new value now')
        for title in ('**Create a token:**', 'How to rotate the `token`:', '### **Change the password:**', '**Cambiar el token:**'):
            for body in ('1. %s\n2. %s\n3. %s\n4. ' + FIRST, '* %s\n* %s\n* %s\n* ' + FIRST, '```sh\n%s\n%s\n%s\n' + FIRST + '\n```'):
                text = title + '\n\n' + body % steps + '\n\nNext part'
                output = scan(text)
                with self.subTest(text=text):
                    for step in (*steps, 'Next part'):
                        self.assertIn(step, output)
                    self.assertNotIn(FIRST, output)
                    self.assertEqual(scan(output), output)
        for name in ('**password:**', '**The password:**', '> `password`:'):  # not a title
            output = scan(name + '\n\n1. one two three four\n2. ' + FIRST)
            self.assertNotIn('two', output)
            self.assertNotIn(FIRST, output)

    def test_only_a_procedure_makes_a_title(self):
        values = ('hunterxyz', '93847162', '4821', 'S3cr!', 'pa$$word!', 'P4s5W', 'Hunter-Two', 'aB3/xY9/Qw2')
        bodies = ('1. the word is %s now', '* the word is %s now', '```\nthe word is %s now\n```', '%s is the word now')
        for name, body, value in itertools.product(
                ('New password:', '**Root password:**', 'MySQL root password:', '**Backup secret:**', 'La contrase\u00f1a/password:', '### Nueva password:',
                 'Create user bob, password:'), bodies, (*values, 'horse')):
            text = name + '\n' + body % value
            with self.subTest(text=text):
                output = scan(text)
                self.assertNotIn(value, output)
                self.assertEqual(scan(output), output)
        for title in ('**Create a token:**', 'How to rotate the token:', 'C\u00f3mo crear el `token`:'):
            for body, value in itertools.product(bodies[:3], values):
                if value not in ('hunterxyz', 'Hunter-Two'):  # words like any other: a declared limit
                    self.assertNotIn(value, scan(title + '\n' + body % value))

    def test_the_lines_after_a_value_are_not_taken_one_by_one(self):
        rest = '\n\nnginx\nredis\npostgres\ncaddy\n\nThe text goes on\n'
        for text in ('Packages\n\npassword: &nbsp;' + rest, '**pwd**: &a' + rest, 'pwd:\n  &a\n  ' + FIRST + rest, 'pwd: &a # note' + rest,
                     'Password: !' + FIRST + rest, 'Password:\n!' + FIRST + rest):
            with self.subTest(text=text):
                output = scan(text)
                self.assertTrue(output.endswith(rest), output)
                self.assertNotIn(FIRST, output)
                self.assertEqual(scan(output), output)

    def test_a_text_that_does_not_settle_keeps_what_has_no_value(self):
        turns = iter(range(100))
        with patch.object(privacy._MarkedText, 'hide', lambda read, leads: read.text + ' ' + REDACTED + str(next(turns))):
            output = scan('**password**: x and the rest')
        self.assertTrue(output.startswith('**password**: x and the rest ' + REDACTED))

    def test_an_output_of_json_can_be_encoded(self):
        for text in ('{"note":"**password**: Hunter2x cut \\ud83d"}', '{"note":"password:\\n  &a\\n  Hunter2x \\ud83d","b":"\u00e9 \\ud83d"}'):
            with self.subTest(text=text):
                output = scan(text)
                output.encode()
                self.assertNotIn('Hunter2x', output)
                self.assertTrue(json.loads(output)['note'].endswith('\ud83d'))

    def test_the_strings_of_a_json_text_are_read_and_the_others_stay_as_they_are_written(self):
        text = '{"a": "\\u0041 b",  "note": "**password**: Qx7a\\ntail"}'
        self.assertEqual(scan(text), '{"a": "\\u0041 b",  "note": "**password**: ' + REDACTED + '\\ntail"}')
        self.assertEqual(json.loads(json.loads(scan(json.dumps({'x': text})))['x'])['note'], '**password**: ' + REDACTED + '\ntail')

    def test_the_shared_cases_give_one_result_in_every_path(self):
        cases = [case for case in json.loads(CONTRACT.read_text(encoding='utf-8'))['cases'] if case['id'].startswith('markdown-')]
        self.assertGreaterEqual(len(cases), 50)
        for case in cases:
            with self.subTest(case=case['id']):
                output = scan(case['input'])
                self.assertEqual(has_sensitive(case['input']), bool(case['must_remove']))
                self.assertEqual(redact_log(case['input']), output)


class OnlyMoreIsHiddenTests(unittest.TestCase):
    """The pass runs over the output of the other rules and only writes markers: nothing that they hide comes back, and no text that
    they accept is refused."""

    PIECES = ('**', '*', '_', '`', '``', '```\n', '- ', '* ', '1. ', '> ', '|', '>', '|-', '"', "'", '[', ']', '{', '}', '${X}', '$(', '\\', ',',
              ';', ' ', ' ', '  ', '\t', '\n', '\n', '\r\n', '\r', '\n  ', '\n    ', '#', ' # c', '&a ', '!t ', '&a\n  ', '!t\n', '&a # c\n  ', '!t\r\n  # c\n  - ', 'changeme', 'the ', 'x ', REDACTED,
              '<private>', '</private>', 'Bearer ', 'Basic ', 'curl -u a:', 'set ')
    NAMES = ('password', 'pwd', 'Credentials', 'DB_PASSWORD', '_auth', 'key', 'signature', 'auth', 'pat', 'sig', 'hmac', 'API key', 'user')
    ENDS = (':', ': ', ':\n', ' = ', '=', ' => ', '\uff1a')

    def text(self, draw):
        secrets, parts = [], []
        for _ in range(draw.randint(2, 14)):
            kind = draw.random()
            if kind < 0.3:
                (opens, closes), name, end = draw.choice(MARKS + (('', ''),)), draw.choice(self.NAMES), draw.choice(self.ENDS)
                parts.append(opens + name + draw.choice((closes + end, end.rstrip() + closes + draw.choice((' ', '\n', '')))))
            elif kind < 0.5:
                secrets.append(''.join(draw.choices('ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789', k=draw.choice((12, 28)))))
                parts.append(secrets[-1])
            else:
                parts.append(draw.choice(self.PIECES))
        text = ''.join(parts)
        return (json.dumps({'note': text}) if draw.random() < 0.05 else text), secrets

    def test_nothing_that_the_other_rules_hide_comes_back(self):
        draw = random.Random(20261225)
        hidden = more = 0
        for _ in range(6000):
            text, secrets = self.text(draw)
            with without_the_pass():
                try:
                    before = _sanitize_text(text)[0]
                except MemoryError as error:
                    self.assertEqual(scan(text), error.code)
                    continue
            after = _sanitize_text(text)[0]  # it does not raise
            for secret in secrets:
                if secret not in before:
                    hidden += 1
                    self.assertNotIn(secret, after, text)
                elif secret not in after:
                    more += 1
            if after != before:
                self.assertEqual(scan(after), after, text)
        self.assertGreater(hidden, 500)
        self.assertGreater(more, 1000)

    def test_a_long_text_that_changes_in_few_places_is_settled_too(self):
        draw = random.Random(20261226)
        lines = ('Some words here.', 'Some words here.', '- one item', '  more text', '', 'key: 3', '```', '> quoted', 'name: |', '  "a', "'", '&b',
                 'password: Zk9mQ2xLp4', '**Note:** see it')
        for _ in range(400):
            text, secrets = self.text(draw)
            before, after = ('\n'.join(draw.choices(lines[:draw.choice((1, len(lines)))], k=30)) for _ in range(2))
            text = before + '\n' + text + '\n' + after
            with without_the_pass():
                plain = scan(text)
            output = scan(text)
            for secret in secrets:
                if secret not in plain:
                    self.assertNotIn(secret, output, text)
            self.assertEqual(scan(output), output, text)

    def test_a_piece_that_hides_a_delimiter_makes_the_whole_text_be_read_again(self):
        gap = 'A line of text\n' * 20
        for piece in ('`token`: x<y\n', '**pwd**:\n<<EOF\n', '**pwd:** a<b\n', '`secret`:\n- x<y\n'):
            text = '<password>\nHunter2x\n' + gap + piece + gap + '</password>\n' + gap
            with self.subTest(piece=piece):
                output = scan(text)
                self.assertNotIn('Hunter2x', output)
                self.assertEqual(scan(output), output)

    def test_the_lines_near_a_change_give_what_the_whole_text_gives(self):
        draw = random.Random(20261227)
        lines = ('Some words here.',) * 150 + ('it says "a', "it's", '{', '}', '[', '"""', '<password>', '</password>', '<<EOF', 'EOF', 'token: [', 'pwd: |', '  text')
        pieces = ('**password**: Hunter2x', '`token`: "Hunter2x" and "more', '`token`: x<y', '**pwd:** a}b', '**pwd**: &a\nHunter2x', '`secret`:\n- Hunter2x')
        near, shortcut = 0, privacy._stable_near
        for _ in range(300):
            text = '\n'.join('\n'.join(draw.choices(lines, k=draw.randint(14, 60))) + '\n' + draw.choice(pieces) for _ in range(2)) + '\n' + 'x\n' * 70
            answers = []
            with patch.object(privacy, '_stable_near', lambda text, places: answers.append(shortcut(text, places)) or answers[-1]):
                output = scan(text)
            near += any(answers)
            with patch.object(privacy, '_stable_near', lambda text, places: False):
                self.assertEqual(scan(text), output, text)
        self.assertGreater(near, 30)

    def test_an_output_that_cannot_be_scanned_again_is_hidden_whole(self):
        refused = MemoryError('invalid_secret_assignment', 'x', 422)
        with patch.object(privacy, '_rescan', side_effect=refused):
            self.assertEqual(_sanitize_text('**password**: Qx7a'), (REDACTED, True))


class MarkdownCostTests(unittest.TestCase):
    """The time grows with the text: every shape at 60 KB is answered, as the other rules answer it."""

    FAMILIES = {
        'asterisks': lambda size: '*' * size, 'backticks': lambda size: '`' * size, 'spaced asterisks': lambda size: '** ' * (size // 3),
        'marks after a name': lambda size: 'password:' + '*' * size, 'quote marks': lambda size: '`pwd`:\n' + '> ' * (size // 2),
        'empty quotes': lambda size: '`pwd`:\n' + '>\n' * (size // 2), 'marks far from their name': lambda size: '*x ' * (size // 3) + 'pwd:* v',
        'bold names': lambda size: '**password:** x ' * (size // 16), 'code names': lambda size: '`token`: v ' * (size // 11),
        'list': lambda size: '`pwd`:\n' + '1. x\n' * (size // 5), 'names over fields': lambda size: '`pwd`:\n* a: b\n' * (size // 14),
        'names over blank lines': lambda size: '**pwd**: ' * (size // 18) + '\n' * (size // 2),
        'names over a block': lambda size: '`pwd`: |' * (size // 16) + '\n' + '  x\n' * (size // 8),
        'names that only call for entropy': lambda size: '**key:** [' * (size // 10), 'open containers': lambda size: '`pwd`: [' * (size // 8),
        'open fences': lambda size: '`pwd`:\n```\n' * (size // 11), 'open quotes': lambda size: '`pwd`: "\n' * (size // 9),
        'names that share the properties below them': lambda size: '&pwd:' * (size // 10) + '\n &a\n ${' + 'A' * (size // 2) + '}',
        'names in a run of properties': lambda size: '&pwd: ' * (size // 12) + '\n' + '!t\n' * (size // 6) + 'changeme',
        'names in the comments of properties': lambda size: 'pwd: &a # ' * (size // 20) + '\n' + ' # c\n' * (size // 10) + ' changeme',
        'names over a long word': lambda size: '&pwd:' * (size // 10) + '\n &a\n' + 'a' * (size // 2),
        'steps under titles': lambda size: '**Create a token:**\n1. Open the settings page\n2. x\n' * (size // 50),
        'a title over many steps': lambda size: 'Create the `pwd`:' + ' `pwd`:' * (size // 14) + '\n' + '* one two three\n' * (size // 32),
        'a title over a long word': lambda size: 'Create the `pwd`:\none two three ' + 'a' * size,
        'types': lambda size: '`token`: ' + 'string, ' * (size // 8) + 'x', 'names of a type': lambda size: '`token`: string ' * (size // 16),
        'json': lambda size: json.dumps(['**pwd**: x'] * min(9000, size // 14)),
    }

    def test_long_texts_are_answered(self):
        for family, make in self.FAMILIES.items():
            with self.subTest(family=family):
                text = make(60000)
                started = time.process_time()
                output = scan(text)
                self.assertLess(time.process_time() - started, 8)
                with without_the_pass():
                    before = scan(text)
                refusals = ('redaction_budget_exceeded', 'invalid_capture_text', 'invalid_secret_assignment')
                self.assertEqual(output in refusals, before in refusals)


if __name__ == '__main__':
    unittest.main()

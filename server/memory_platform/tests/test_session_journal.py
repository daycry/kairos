"""The published schema of the journal of a session (`session-journal.v1`) and the check of the ingestion say the same.

A client depends on this closed list field by field: a session with one field outside it is refused whole. The schema is what
clients read and `_session_journal` is what decides, so a field, a type or a limit that only one of the two has must fail here.
Declared and not compared: `3.0` in `turnos`, that only the schema takes, and the size of the whole text, that `models.Payload` limits.
"""
import json
import unittest

from jsonschema import Draft202012Validator

from memory_platform import store_ingest
from memory_platform.schemas import contracts_dir
from memory_platform.store_ingest import _session_journal

# Sent by kairos-mem 1.11 and earlier, and never accepted.
NEVER_ACCEPTED = ('captura_hasta', 'idioma', 'resultado', 'resumen_previo', 'commits', 'continuidad')
MINIMAL = {'fecha': '2026-12-17', 'runtime': 'claude', 'turnos': 0, 'decisiones': []}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


class SessionJournalContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load(contracts_dir() / 'session-journal.v1.schema.json')
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def agree(self, body):
        """Both checks give the same answer, which is returned."""
        accepted = _session_journal(body)
        self.assertEqual(self.validator.is_valid(body), accepted, body)
        return accepted

    def test_the_examples(self):
        for kind, count, accepted in (('valid', 3, True), ('invalid', 9, False)):
            found = sorted((contracts_dir() / 'examples/session-journal.v1' / kind).glob('*.json'))
            self.assertEqual(len(found), count, kind)
            for path in found:
                with self.subTest(example=path.name):
                    self.assertIs(self.agree(load(path)), accepted)

    def test_the_same_fields(self):
        properties = self.schema['properties']
        self.assertEqual(set(properties), {'turnos'} | store_ingest.JOURNAL_TEXTS | store_ingest.JOURNAL_LISTS | store_ingest.JOURNAL_RECORDS.keys())
        self.assertEqual(set(self.schema['required']), store_ingest.JOURNAL_REQUIRED)
        for name, keys in store_ingest.JOURNAL_RECORDS.items():
            self.assertEqual(set(properties[name]['items']['properties']), keys, name)

    def test_the_same_answer_for_every_field_and_kind_of_value(self):
        keys = set().union(*store_ingest.JOURNAL_RECORDS.values()) | {'titulo'}
        values = [None, '', 'text', 0, 3, -1, 1.5, True, {}, {'path': 'a'}, [], ['text'], [''], [None], [1], ['text', None], [['text']], [{}], 'x' * 20_000, ['x' * 20_000], ['text'] * 500, [{'path': 'x' * 20_000}] * 500, [{'id': 'x' * 20_000}] * 500]
        values += [[{key: value}] for key in sorted(keys) for value in ('text', None, 1, ['text'])]
        accepted = set()
        for name in sorted(self.schema['properties']) + [*NEVER_ACCEPTED, 'titulo', 'tool', 'summary', 'schema_version', 'inventado', '']:
            for value in values:
                if self.agree({**MINIMAL, name: value}):
                    accepted.add(name)
        self.assertEqual(accepted, set(self.schema['properties']))

    def test_what_is_required(self):
        self.assertTrue(self.agree(MINIMAL))
        for name in MINIMAL:
            self.assertFalse(self.agree({key: value for key, value in MINIMAL.items() if key != name}), name)
        for body in (None, [], 'text', 3, {}):
            self.assertFalse(self.agree(body))


if __name__ == '__main__':
    unittest.main()

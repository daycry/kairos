import unittest
from pathlib import Path


class PrivacyBudgetCasesTests(unittest.TestCase):
    def test_server_and_client_use_identical_budget_cases(self):
        root = Path(__file__).resolve().parents[2]
        fixture = 'privacy-budget-cases.json'
        self.assertEqual((root / 'client/tests' / fixture).read_bytes(),
                         (root / 'server/memory_platform/tests' / fixture).read_bytes())

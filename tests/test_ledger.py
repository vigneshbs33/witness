import tempfile
import unittest
from pathlib import Path

from witness.ledger import Ledger, PROPOSED, PROVEN, SHARED, REVOKED


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "ledger.jsonl"
        self.ledger = Ledger(self.path)

    def test_ids_increment(self):
        self.ledger.append("proposed", "R-001", text="a", check="true")
        self.assertEqual(self.ledger.next_id(), "R-002")

    def test_replay_reaches_last_state(self):
        self.ledger.append("proposed", "R-001", text="money is decimal", check="true")
        self.assertEqual(self.ledger.rule("R-001").state, PROPOSED)
        self.ledger.append("proven", "R-001", proof={"passed": True, "commit": "abc"})
        self.assertEqual(self.ledger.rule("R-001").state, PROVEN)
        self.ledger.append("shared", "R-001", promoted_id="mem-1")
        self.assertEqual(self.ledger.rule("R-001").state, SHARED)
        self.ledger.append("revoked", "R-001", reason="drift", commit="def")
        rule = self.ledger.rule("R-001")
        self.assertEqual(rule.state, REVOKED)
        self.assertEqual(rule.revoked["reason"], "drift")

    def test_ledger_survives_reload(self):
        self.ledger.append("proposed", "R-001", text="t", check="true")
        again = Ledger(self.path)
        self.assertEqual(len(again.events), 1)
        self.assertEqual(again.rule("R-001").text, "t")


if __name__ == "__main__":
    unittest.main()

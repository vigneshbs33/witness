import unittest

from witness.config import Config
from witness.gate import Gate, GateError
from witness.ledger import Ledger, PROPOSED, SHARED
from witness.store import LocalStore

from .helpers import CHECK_DISCOUNT, CHECK_MONEY, apply_recording, make_repo


class GateTest(unittest.TestCase):
    def setUp(self):
        self.root, self.repo = make_repo()
        self.cfg = Config(root=self.repo, store="local", datapack="witness-test")
        self.cfg.save()
        self.store = LocalStore(self.cfg.dir / "local_store.json")
        self.ledger = Ledger(self.cfg.ledger_path)
        self.gate = Gate(self.cfg, self.store, self.ledger, repo=str(self.repo))

    def test_a_rule_needs_a_check(self):
        with self.assertRaises(GateError):
            self.gate.propose("money is decimal", "")

    def test_unproven_rule_cannot_be_shared(self):
        rule = self.gate.propose("Money is Decimal.", CHECK_MONEY, agent="design")
        with self.assertRaises(GateError) as caught:
            self.gate.share(rule.id)
        self.assertIn("only a proven rule", str(caught.exception))

    def test_a_failing_check_never_becomes_shareable(self):
        rule = self.gate.propose("Discounts apply before tax.", CHECK_DISCOUNT, agent="design")
        self.gate.prove(rule.id)
        self.assertEqual(self.ledger.rule(rule.id).state, PROPOSED)
        with self.assertRaises(GateError):
            self.gate.share(rule.id)

    def test_proven_rule_is_promoted_and_served(self):
        rule = self.gate.propose("Money is Decimal.", CHECK_MONEY, agent="design")
        self.gate.prove(rule.id)
        self.gate.share(rule.id)
        self.assertEqual(self.ledger.rule(rule.id).state, SHARED)
        self.assertEqual([item["id"] for item in self.store.promoted()], [rule.memory_id])
        self.assertIn(rule.id, self.gate.context_for("claude"))
        self.assertIn("check:", self.gate.context_for("claude"))

    def test_drift_revokes_and_stops_serving(self):
        rule = self.gate.propose("Money is Decimal.", CHECK_MONEY, agent="design")
        self.gate.prove(rule.id)
        self.gate.share(rule.id)

        apply_recording(self.repo, "drift-float.json")
        revoked = self.gate.recheck()

        self.assertEqual([item.id for item in revoked], [rule.id])
        self.assertEqual(self.ledger.rule(rule.id).state, "revoked")
        self.assertEqual(self.store.promoted(), [])
        self.assertNotIn(rule.id, self.gate.context_for("claude"))
        tombstones = [m for m in self.store._data["memories"] if m["metadata"].get("witness") == "tombstone"]
        self.assertEqual(len(tombstones), 1)
        self.assertIn("REVOKED", tombstones[0]["text"])

    def test_a_vacuous_check_is_not_evidence(self):
        rule = self.gate.propose("Everything is fine.", "python3 -m unittest tests.nothing_here -q")
        self.gate.prove(rule.id)
        self.assertNotEqual(self.ledger.rule(rule.id).state, "proven")

    def test_a_check_that_runs_nothing_is_rejected(self):
        rule = self.gate.propose("Empty suite.", "python3 -m unittest discover -s tests -p test_missing.py -q")
        self.gate.prove(rule.id)
        self.assertNotEqual(self.ledger.rule(rule.id).state, "proven")

    def test_trace_records_every_transition(self):
        rule = self.gate.propose("Money is Decimal.", CHECK_MONEY, agent="design")
        self.gate.prove(rule.id, agent="gate")
        self.gate.share(rule.id, agent="gate")
        self.gate.revoke(rule.id, "human said so", agent="human")
        events = [event["event"] for event in self.gate.trace(rule.id)]
        self.assertEqual(events, ["proposed", "proven", "shared", "revoked"])


if __name__ == "__main__":
    unittest.main()

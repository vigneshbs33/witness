"""The whole loop through the command line: two agents, one shared memory, one revocation."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from .helpers import (CHECK_DISCOUNT, CHECK_DOCSTRINGS, CHECK_MONEY, CHECK_TAX,
                      RECORDINGS, make_repo)

PROJECT = Path(__file__).resolve().parents[1]


def witness(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(PROJECT), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(
        [sys.executable, "-m", "witness.cli", "--root", str(repo), *args],
        capture_output=True, text=True, env=env, timeout=300,
    )


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.root, self.repo = make_repo()
        self.assertEqual(witness(self.repo, "init", "--store", "local").returncode, 0)

    def share(self, text: str, check: str) -> str:
        proposed = witness(self.repo, "propose", "--text", text, "--check", check, "--agent", "design-agent")
        self.assertEqual(proposed.returncode, 0, proposed.stdout + proposed.stderr)
        rule_id = [line.split()[0] for line in proposed.stdout.splitlines() if line.startswith("R-")][0]
        self.assertEqual(witness(self.repo, "prove", rule_id, "--agent", "gate").returncode, 0)
        self.assertEqual(witness(self.repo, "share", rule_id, "--agent", "gate").returncode, 0)
        return rule_id

    def test_two_agents_and_one_revocation(self):
        money = self.share("Money is Decimal, never float.", CHECK_MONEY)
        docstrings = self.share("Every public function has a docstring.", CHECK_DOCSTRINGS)
        self.share("Tax is charged on the subtotal, rounded half up.", CHECK_TAX)

        # Agent one designs the rule for work that does not exist yet.
        proposed = witness(self.repo, "propose", "--agent", "design-agent",
                           "--text", "Discounts come off the subtotal before tax and never make a total negative.",
                           "--check", CHECK_DISCOUNT)
        self.assertIn("does not pass yet", proposed.stdout)
        discount = [line.split()[0] for line in proposed.stdout.splitlines() if line.startswith("R-")][0]

        # Agent two implements it, with the shared rules served to it.
        run = witness(self.repo, "run", "--agent", "replay",
                      "--recording", str(RECORDINGS / "discount.json"),
                      "--task", "Add discount codes to invoicer.")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("running replay with 3 shared rule(s)", run.stdout)

        self.assertEqual(witness(self.repo, "prove", discount).returncode, 0)
        self.assertEqual(witness(self.repo, "share", discount).returncode, 0)

        served = witness(self.repo, "serve", "--agent", "codex")
        self.assertIn(discount, served.stdout)
        self.assertIn(money, served.stdout)

        # Drift: an agent that reaches for floats. The gate revokes the rule by itself.
        drift = witness(self.repo, "run", "--agent", "replay",
                        "--recording", str(RECORDINGS / "drift-undocumented.json"),
                        "--task", "Add a reporting module.")
        self.assertEqual(drift.returncode, 1, drift.stdout + drift.stderr)
        self.assertIn("revoked by this run", drift.stdout)

        served_after = witness(self.repo, "serve", "--agent", "codex").stdout
        self.assertNotIn(docstrings, served_after)
        self.assertIn(money, served_after)
        self.assertIn(discount, served_after)

        status = witness(self.repo, "status").stdout
        self.assertIn("revoked", status)
        trace = witness(self.repo, "trace", docstrings).stdout
        self.assertIn("revoked", trace)
        self.assertIn("check failed at", trace)


if __name__ == "__main__":
    unittest.main()

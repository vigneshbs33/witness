"""The gate: the only thing allowed to put a rule into shared memory, and the only thing
allowed to take it out.

    propose  a rule arrives as a private memory plus a check command
    prove    the check is executed against a real commit; passing makes the rule provable
    share    the gate promotes it into the datapack's collective memory, with its evidence
    recheck  every shared rule's check runs again; a failure revokes the rule
    revoke   the memory is deleted from the collective memory and a tombstone is written

The invariant that matters: nothing reaches shared memory without a passing execution, and
nothing stays there after a failing one.
"""

from __future__ import annotations

import json

from . import proof as proof_mod
from .inject import render
from .ledger import (PROPOSED, PROVEN, REJECTED, REVOKED, SHARED, Ledger, Rule)


class GateError(RuntimeError):
    pass


def rule_memory_text(rule: Rule) -> str:
    """How a rule is written into memory, so a human reading the datapack can see the proof."""
    return (
        f"[WITNESS {rule.id}] {rule.text} "
        f"Verify with: {rule.check}"
    )


class Gate:
    def __init__(self, config, store, ledger: Ledger, repo: str | None = None):
        self.config = config
        self.store = store
        self.ledger = ledger
        self.repo = repo or str(config.root)

    # -- lifecycle ---------------------------------------------------------
    def propose(self, text: str, check: str, scope: str = "**", agent: str = "", rule_id: str | None = None) -> Rule:
        if not text.strip():
            raise GateError("a rule needs text")
        if not check.strip():
            raise GateError("a rule needs a check: a command that passes when the rule holds")
        rule_id = rule_id or self.ledger.next_id()
        if self.ledger.rule(rule_id):
            raise GateError(f"{rule_id} already exists")
        memory_id = self.store.remember(
            agent or "witness:cli",
            rule_memory_text(Rule(id=rule_id, text=text, check=check)),
            {"witness": "rule", "rule_id": rule_id, "state": PROPOSED, "scope": scope},
        )
        baseline = proof_mod.run_check(check, self.repo)
        self.ledger.append(
            "proposed", rule_id, agent or "witness:cli",
            text=text, check=check, scope=scope, memory_id=memory_id, baseline=baseline,
        )
        return self.ledger.rule(rule_id)

    def prove(self, rule_id: str, agent: str = "") -> Rule:
        rule = self._require(rule_id)
        if rule.state in (SHARED, REVOKED):
            raise GateError(f"{rule_id} is {rule.state}; nothing to prove")
        result = proof_mod.run_check(rule.check, self.repo)
        if result["passed"] and result["vacuous"]:
            result["passed"] = False
            result["reason"] = "the check exited 0 without running anything (vacuous check)"
        if result["passed"]:
            self._store_evidence(rule, result)
            self.ledger.append("proven", rule_id, agent or "witness:cli", proof=result)
        else:
            self.ledger.append("prove-failed", rule_id, agent or "witness:cli", proof=result)
        return self.ledger.rule(rule_id)

    def share(self, rule_id: str, agent: str = "") -> Rule:
        rule = self._require(rule_id)
        if rule.state != PROVEN:
            raise GateError(
                f"{rule_id} is {rule.state}: only a proven rule can be shared. "
                "Run `witness prove " + rule_id + "` first."
            )
        if not (rule.proof or {}).get("passed"):
            raise GateError(f"{rule_id} has no passing proof")
        if (rule.proof or {}).get("vacuous"):
            raise GateError(f"{rule_id} was proven by a check that ran nothing")
        promoted = self.store.promote([rule.memory_id])
        if not promoted:
            raise GateError(f"Meko did not promote {rule.memory_id}")
        self.ledger.append(
            "shared", rule_id, agent or "witness:cli",
            promoted_id=promoted[0], commit=(rule.proof or {}).get("commit", ""),
        )
        return self.ledger.rule(rule_id)

    def recheck(self, agent: str = "witness:gate") -> list[Rule]:
        """Re-run every shared rule. A rule that no longer passes is revoked."""
        revoked = []
        for rule in self.ledger.rules().values():
            if rule.state != SHARED:
                continue
            result = proof_mod.run_check(rule.check, self.repo)
            self.ledger.append("rechecked", rule.id, agent, proof=result)
            if not result["passed"]:
                revoked.append(self.revoke(
                    rule.id,
                    reason=f"check failed at {result['commit'][:12] or 'HEAD'}",
                    agent=agent,
                    commit=result["commit"],
                    proof=result,
                ))
        return revoked

    def revoke(self, rule_id: str, reason: str, agent: str = "", commit: str = "", proof: dict | None = None) -> Rule:
        rule = self._require(rule_id)
        if rule.state == REVOKED:
            raise GateError(f"{rule_id} is already revoked")
        deleted = False
        if rule.promoted_id:
            deleted = self.store.revoke(rule.promoted_id)
        tombstone = self.store.remember(
            agent or "witness:gate",
            f"[WITNESS {rule_id}] REVOKED: {rule.text} Do not follow this rule. "
            f"Reason: {reason}. Re-propose it with a passing check if it is still true.",
            {"witness": "tombstone", "rule_id": rule_id, "state": REVOKED, "reason": reason},
        )
        self.ledger.append(
            "revoked", rule_id, agent or "witness:gate",
            reason=reason, commit=commit or proof_mod.git_commit(self.repo),
            promoted_id=rule.promoted_id, deleted=deleted, tombstone_memory_id=tombstone,
        )
        return self.ledger.rule(rule_id)

    # -- read paths --------------------------------------------------------
    def context_for(self, agent: str) -> str:
        """The rule block handed to a coding agent."""
        return render(self.ledger.rules())

    def status(self) -> list[Rule]:
        return sorted(self.ledger.rules().values(), key=lambda item: item.id)

    def trace(self, rule_id: str) -> list[dict]:
        return self.ledger.trace(rule_id)

    # -- helpers -----------------------------------------------------------
    def _require(self, rule_id: str) -> Rule:
        rule = self.ledger.rule(rule_id)
        if not rule:
            raise GateError(f"no rule {rule_id}")
        return rule

    def _store_evidence(self, rule: Rule, result: dict) -> str:
        text = proof_mod.evidence_text(rule, result)
        return self.store.put_artifact(
            f"witness-{rule.id}-{result['commit'][:12] or 'nogit'}.txt",
            text.encode("utf-8"),
            "text/plain",
        )

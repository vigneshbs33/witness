"""What a coding agent actually receives.

Witness serves rules from the shared set only: shared in Meko, present in the ledger,
not revoked. The block is small and every line names the check that proves it, so an
agent can run the proof itself instead of trusting the sentence.
"""

from __future__ import annotations

from .ledger import Rule

HEADER = """## Team rules for this repository (Witness)

These rules come from the team's shared memory. Each one was executed against this
repository before it was shared. Run a rule's check before you rely on it, and do not
break one silently: if a rule is wrong for this change, say so instead of working
around it.
"""


def select_rules(rules: dict[str, Rule]) -> list[Rule]:
    return [rule for rule in rules.values() if rule.served]


def render(rules: dict[str, Rule], budget_chars: int = 6000) -> str:
    served = select_rules(rules)
    if not served:
        return ""
    lines = [HEADER]
    used = len(HEADER)
    for rule in sorted(served, key=lambda item: item.id):
        proof = rule.proof or {}
        block = (
            f"\n- {rule.id}: {rule.text}\n"
            f"  check: `{rule.check}`\n"
            f"  proven at {proof.get('commit', 'unknown')[:12] or 'unknown'} "
            f"({proof.get('ran_at', 'unknown')})\n"
        )
        if used + len(block) > budget_chars:
            lines.append(f"\n(more rules omitted for length; run `witness status` to see them.)\n")
            break
        lines.append(block)
        used += len(block)
    return "".join(lines)


def withheld(rules: dict[str, Rule]) -> list[Rule]:
    """Rules an agent is not told, with the state that explains why."""
    return [rule for rule in rules.values() if rule.state != "shared"]

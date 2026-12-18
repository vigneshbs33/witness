"""The rule ledger: append-only JSONL, replayed into rule state.

The ledger is committed with the code, so a rule's history sits in the same git log as
the change it governs. Meko holds the shared memory; the ledger holds the decisions that
let a memory be shared, and that take it back.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROPOSED = "proposed"
PROVEN = "proven"
REJECTED = "rejected"
SHARED = "shared"
REVOKED = "revoked"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Rule:
    id: str
    text: str
    check: str
    scope: str = "**"
    state: str = PROPOSED
    owner: str = ""
    memory_id: str | None = None
    promoted_id: str | None = None
    proof: dict | None = None
    revoked: dict | None = None
    created_at: str = ""
    updated_at: str = ""

    @property
    def served(self) -> bool:
        return self.state == SHARED


@dataclass
class Ledger:
    path: Path
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        if self.path.exists():
            self.events = [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def append(self, event: str, rule_id: str, agent: str = "", **data) -> dict:
        record = {"ts": utc_now(), "event": event, "rule_id": rule_id, "agent": agent, **data}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self.events.append(record)
        return record

    def rules(self) -> dict[str, Rule]:
        rules: dict[str, Rule] = {}
        for event in self.events:
            rule_id = event.get("rule_id", "")
            kind = event.get("event")
            if kind == "proposed":
                rules[rule_id] = Rule(
                    id=rule_id,
                    text=event.get("text", ""),
                    check=event.get("check", ""),
                    scope=event.get("scope", "**"),
                    owner=event.get("agent", ""),
                    memory_id=event.get("memory_id"),
                    created_at=event.get("ts", ""),
                    updated_at=event.get("ts", ""),
                )
            elif rule_id in rules:
                rule = rules[rule_id]
                rule.updated_at = event.get("ts", rule.updated_at)
                if kind == "proven":
                    rule.state, rule.proof = PROVEN, event.get("proof")
                elif kind == "rejected":
                    rule.state, rule.proof = REJECTED, event.get("proof")
                elif kind == "shared":
                    rule.state = SHARED
                    rule.promoted_id = event.get("promoted_id")
                elif kind == "revoked":
                    rule.state = REVOKED
                    rule.revoked = {k: event.get(k) for k in ("reason", "commit", "ts", "by")}
                elif kind == "rechecked":
                    rule.proof = event.get("proof", rule.proof)
        return rules

    def rule(self, rule_id: str) -> Rule | None:
        return self.rules().get(rule_id)

    def next_id(self) -> str:
        existing = [key for key in self.rules() if key.startswith("R-")]
        numbers = [int(key.split("-")[1]) for key in existing if key.split("-")[1].isdigit()]
        return f"R-{max(numbers, default=0) + 1:03d}"

    def trace(self, rule_id: str) -> list[dict]:
        return [event for event in self.events if event.get("rule_id") == rule_id]

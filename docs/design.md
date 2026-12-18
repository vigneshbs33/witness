# Design

## Why a gate, and why on Meko

Meko already solves distribution: one datapack, many agents, one memory. What it does not
solve is admission and exit. Two facts from Meko's own surface, checked against
`meko 1.20261215.0` on 2026-12-18:

1. `memory_promote` says of itself: *"Promote memories into the datapack's collective
   memory... It can't be undone."*
2. `memory_delete_by_id` on a promoted memory returns
   `memory_is_promoted`: *"This memory was promoted to the datapack's collective memory, so
   it can't be changed here. Manage it with the collective memories in the web UI."*

So the only path out of collective memory is a human in a web UI, and the only path in is
any agent's judgement. That is the gap Witness fills:

- admission costs an execution,
- exit costs nothing but a failing check,
- and both are recorded.

The delete does exist in Meko's REST API (`DELETE /api/v1/promoted-memories/{id}` with
`datapack_id`), which is what its own web UI calls. The gate holds that token. Agents do
not.

## State machine

```
                 propose                prove                    share
  (no rule) ───────────────▶ proposed ──────────▶ proven ──────────────▶ shared
                                 │  ▲                 │                     │
                    check fails  │  │ check passes    │ recheck fails       │ recheck fails
                                 ▼  │ later           ▼                     ▼
                              proposed            revoked ◀─────────────────┘
```

Events written to `.witness/ledger.jsonl`: `proposed`, `prove-failed`, `proven`, `shared`,
`rechecked`, `revoked`. State is always a replay of the ledger, never a stored flag.

### Invariants

1. `share` is refused unless the last proof passed. A rule that cannot demonstrate itself
   stays `proposed` forever.
2. A passing check that ran nothing is not a proof. `proof.is_vacuous` rejects output such as
   `Ran 0 tests`, `no tests ran`, `0 passed`.
3. A `shared` rule whose check fails at HEAD is revoked by `recheck`, automatically, with no
   human in the loop.
4. What an agent is served is the intersection of the ledger and the store: a rule must be
   `shared` in the ledger and present in the datapack's collective memory. A stale memory
   that survives in Meko cannot be served.
5. Every transition is attributable: the ledger records which agent proposed, proved, shared
   or revoked, and Meko records the same agent id on the memory.

## What lives where

| Fact | Home | Why |
| --- | --- | --- |
| the rule sentence and its check | private memory in Meko | agents can search it, nobody is bound by it yet |
| the proof (exit code, commit, duration, output digest) | Meko artifact, keyed by content hash | travels with the datapack, readable by any member |
| the decision history | `.witness/ledger.jsonl`, committed | same git history as the code it governs |
| what an agent may be told | computed: ledger ∩ collective memory | one place to reason about trust |

## Meko calls Witness makes

| Step | Call | Notes |
| --- | --- | --- |
| open a session | `conversation_create` | every Meko tool needs a `conversation_id`; one per agent session, so Meko's traces show who did what |
| find or make the datapack | `datapack_list`, `datapack_create` | matched by name |
| propose | `memory_add` with `metadata.witness = "rule"` | private memory, `state = proposed` |
| prove | `artifact_put` | the evidence, `text/plain`, named `witness-<rule>-<commit>.txt` |
| share | `memory_promote` | the only promotion call in the codebase |
| read the shared set | `memory_get_all` with `promoted = true` | used by `status` and reconciliation |
| revoke | `DELETE /api/v1/promoted-memories/{id}?datapack_id=...` | MCP cannot do this |
| tombstone | `memory_add` with `metadata.witness = "tombstone"` | so a search finds the retraction, not silence |
| recall | `context_search` | for showing what the datapack holds |

The MCP client is about 120 lines of standard library (`witness/mcp.py`): JSON-RPC 2.0 over
Streamable HTTP, both JSON and server-sent-event replies, `User-Agent` and bearer token as
Meko requires.

## Running agents

`witness run` builds the prompt (task + served rules), writes it to `.witness/prompts/`,
connects the agent to the same datapack (`claude mcp add`, `codex mcp add`, or
`opencode.json`), runs it, then rechecks every shared rule. Anything the run broke is
revoked before the next agent reads the memory.

The `replay` agent applies a recorded edit from `fixtures/recordings/*.json`. It exists so the
gate can be demonstrated and tested without a model: the code changes are real, the checks
are real, only the author is deterministic.

## Known limits, stated plainly

- **The extractor is a side door.** If Meko's memory extractor or an agent writes directly
  to the datapack with its own token, that memory never passes the gate. Witness is a
  policy layer, not a sandbox: it works because agents are given the gate's token, not their
  own. Closing the side door properly means per-agent tokens without promote rights.
- **A weak check proves a weak rule.** The gate guarantees a rule was executed, not that the
  check is a good test of the sentence. The vacuity guard catches the empty case only.
- **Revocation is not retraction of belief.** Deleting a memory and writing a tombstone does
  not unlearn anything an agent already read. The gate's job is to stop the next read.
- **Concurrency is optimistic.** Two runs revoking the same rule produce two `revoked`
  events; the second finds the memory already gone and records `deleted: false`.
- **The ledger is editable.** It is a file in a git repository. Tampering is possible and
  visible in history; it is not cryptographically prevented.
- **Promotion is per-memory, not per-rule-set.** Witness promotes one rule at a time, so a
  partially correct rule set can be shared. Versioning a whole rule set is future work.

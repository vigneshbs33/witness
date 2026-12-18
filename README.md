# Witness

**Execution-gated team memory with revocation, on Meko datapacks.**

A team's coding agents share memory through Meko: one datapack, every agent reading and
writing the same facts. That works until a fact is wrong. A convention that was true last
month, a rule nobody checked, a lesson from an agent that was guessing: it gets promoted
into the collective memory, every agent inherits it, and nothing takes it back. Meko's own
tools say so: *promotion can't be undone*.

Witness is the missing gate. A rule may only enter shared memory after a run has executed
its check against the repository, and the rule is revoked the moment that check fails.

- No proof, no sharing.
- Proof is an execution, not a sentence: exit code, commit, duration, output digest, stored
  as an artifact next to the memory.
- Revocation is real: the memory leaves the collective memory, a tombstone replaces it, and
  agents stop receiving the rule.
- The whole lifecycle is an append-only ledger committed with the code, so a memory has a
  `git blame`.

## The problem, stated narrowly

Coding agents do not share a memory by default. Each session starts from zero, so the same
convention gets re-derived, mis-remembered, or silently dropped. Meko fixes the sharing
problem: a datapack is a shared space of memories, conversations and files, reachable over
MCP by any agent.

Sharing creates a second problem that memory products do not solve. A shared memory is
authority without evidence. An agent that reads "all money is `Decimal`" has no way to know
whether that is true today, whether anyone ever verified it, or whether the codebase has
since moved on. Worse, the store makes promotion irreversible, so the only way to correct a
bad memory is for a human to go into a web UI and delete it by hand.

Witness treats a memory as a claim with a check attached, and makes the check the price of
admission.

## How it works

A **rule** is a sentence plus a shell command that passes when the sentence holds.

```
propose ──▶ prove ──▶ share ──▶ recheck ──▶ revoke
   │           │         │          │          │
 private     check    promoted   check again  memory deleted,
 memory      runs     to shared  at HEAD      tombstone written
             and      memory
             passes
```

| State | Where it lives | What an agent sees |
| --- | --- | --- |
| `proposed` | a private memory in the datapack | nothing |
| `proven` | private memory + evidence artifact | nothing |
| `shared` | the datapack's collective memory | the rule, its check, and the commit it was proven at |
| `revoked` | deleted from collective memory + a tombstone memory | the tombstone only |

The gate is the only component holding a token that may promote or delete. Agents get Meko
through the gate; they never get the promote call themselves.

## What runs today

| Piece | State |
| --- | --- |
| Gate: propose / prove / share / recheck / revoke | **working**, 16 tests |
| Rule ledger, replayable state, decision trace | **working** |
| Proof runner (real subprocess, real exit codes, vacuous-check guard) | **working** |
| Local store backend (no server, for tests and offline demos) | **working** |
| Meko store backend: `memory_add`, `memory_promote`, `memory_get_all`, `artifact_put` | **working against a local Meko 1.20261215.0** |
| Meko revocation: `DELETE /api/v1/promoted-memories/{id}` | **working** (MCP refuses this call; the gate uses the REST route Meko's own UI uses) |
| Rule injection into a coding agent's prompt | **working** |
| `replay` agent (deterministic, applies a recorded edit) | **working**, drives the offline demo |
| Gemini CLI (free tier) driving a real task | **working** (gemini 0.74.1, model `gemini-3.5-flash-lite`) |
| OpenCode driving a real task on the same datapack | **working** (opencode 1.19.6, same free key) |
| Two different real agents on one datapack, feature from design to merged code | **done 2026-12-18**, see below |
| Claude Code and Codex adapters | **written, flags verified against the CLIs**, live run blocked on a login |
| Benchmark numbers | **none yet**. No measurement is claimed in this repo until it is rerun and recorded here |

## Quickstart: the offline demo (no account, no key, no network)

```sh
git clone <this repo> && cd witness
./scripts/demo.sh
```

The script copies `fixtures/invoicer` to `/tmp/witness-demo`, makes it a git repository,
proposes three rules the code already satisfies and one it does not, runs a deterministic
agent to implement the missing one, proves and shares it, then runs a second agent that
breaks a rule and shows the gate revoke it.

## Quickstart: with Meko

Meko is open source (Apache-2.0), one binary, no account needed:

```sh
curl -fsSL https://mekodata.ai/install.sh | sh -s -- --non-interactive --no-service
meko start
meko agent connect          # prints the MCP URL and a token
```

Then point Witness at it:

```sh
witness init --store meko --meko-url http://127.0.0.1:7777/mcp --token <token> --datapack witness
witness doctor
```

`witness doctor` reports whether Meko is reachable and how many shared memories the datapack
holds. Meko Cloud works the same way with `--meko-url https://mcp.mekodata.ai/mcp` and a
`mko_tkn_...` key.

## Two agents, one datapack, one feature (the real run)

Run on 2026-12-18 against a local Meko datapack named `witness-team`, with a free Gemini API
key (free tier, no billing) as the only credential:

| Step | Agent | What happened |
| --- | --- | --- |
| 1 | human/CLI | three existing conventions proposed, proven, shared (R-001 money is Decimal, R-002 docstrings, R-003 tax rounding) |
| 2 | **Gemini CLI** (design) | wrote `tests/test_discount.py` for a feature that did not exist: the test failed, as it should |
| 3 | gate | R-004 proposed against that test; baseline failed; `share` refused |
| 4 | **OpenCode** (implementation) | with the three shared rules served into its prompt, wrote `invoicer/discounts.py` and `Invoice.discounted_total`; all 12 tests passed |
| 5 | gate | R-004 proven by execution, then shared: four rules in the datapack |
| 6 | git | committed as one change, so the rule and the code that proves it land together |

Free-tier cost of the whole run, from AI Studio's own rate-limit page: **23 of 500 requests
per day** on `gemini-3.5-flash-lite`, peak 206K of 250K tokens per minute, peak 7 of 15
requests per minute. No billing account, no payment method.

```sh
# the two runs, on a repository already wired to a Meko datapack
witness run --agent gemini   --task "You are the design agent. Write only the failing test for ..."
witness propose --text "Discounts come off the subtotal before tax and never make a total negative." \
                --check "python3 -m unittest tests.test_discount -q"
witness run --agent opencode --task "You are the implementation agent. Make tests/test_discount.py pass ..."
witness prove R-004 && witness share R-004
```

## The five-minute demo

```sh
witness propose --text "Money is Decimal, never float." \
                --check "python3 -m unittest tests.test_money -q" --agent design-agent
witness prove R-001
witness share R-001                 # now every agent on this datapack receives it

witness propose --text "Discounts come off the subtotal before tax and never make a total negative." \
                --check "python3 -m unittest tests.test_discount -q" --agent design-agent
#   baseline check does not pass yet: this is the design handoff, not a shared rule
witness run --agent replay --recording fixtures/recordings/discount.json \
            --task "Add discount codes to invoicer."
witness prove R-004 && witness share R-004

witness serve --agent codex         # what the second agent is handed
witness run --agent replay --recording fixtures/recordings/drift-undocumented.json \
            --task "Add a reporting module."
witness status                      # R-002 revoked, the rest still shared
witness trace R-002                 # propose -> prove -> share -> recheck -> revoke
```

## Using it on a real repository

1. `witness init --store meko ...` in the repository you want guarded.
2. Propose rules whose checks already exist (your test suite is the best source).
3. Run your coding agent through `witness run --agent claude --task "..."`, or just let it
   read `witness serve --agent claude` output through your own harness.
4. Put `witness recheck` in CI. A rule that no longer holds is revoked by the pipeline, not
   by someone remembering to clean up.

The MCP wiring for each agent is in `witness/agents/`: `claude mcp add --transport http`,
`codex mcp add --url`, or an `opencode.json` entry, all pointing at the same datapack.

## Repository map

```
witness/            the gate, the ledger, the Meko client, the agent adapters
fixtures/invoicer/  a small real package with three conventions and their checks
fixtures/recordings deterministic agent edits used by the demo and the tests
tests/              16 tests: ledger, gate invariants, MCP decoding, full CLI loop
scripts/demo.sh     the offline demo above
docs/design.md      state machine, Meko integration, threat model, limits
docs/demo.md        shot-by-shot plan for the walkthrough video
```

## Design notes worth knowing

- **A check that runs nothing is not evidence.** A passing check whose output says it ran no
  tests is rejected (`witness/proof.py`). This came from a real failure in this repo: a
  `unittest discover` pattern matched no files and exited 0.
- **Revocation is two writes.** Delete the promoted memory, then write a tombstone memory so
  an agent searching memory finds the retraction instead of silence.
- **The ledger, not the store, is authoritative for what may be served.** If Meko and the
  ledger disagree, the gate serves the intersection, so a stale memory cannot leak back in.
- **Rules are cheap; proof is not.** `propose` is one line of text and one command, so a
  design agent can hand work to an implementation agent as a rule that does not pass yet.

## License

MIT. Meko itself is Apache-2.0 and is not vendored here.

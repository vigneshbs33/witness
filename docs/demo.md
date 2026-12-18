# Walkthrough plan (under five minutes)

Not a script to read aloud; the beats and what must be on screen for each.

**0:00 - 0:25 | The problem.**
Two terminal panes. Left: an agent session that re-derives a convention from scratch.
Right: `witness status`, showing four rules and their proof commits. Line to land: "the
memory is not the interesting part; the fact that every line was executed before it was
shared is."

**0:25 - 0:50 | Meko holds the memory.**
`meko status`, then the datapack's collective memory in the Meko UI, showing the rules with
their `[WITNESS R-00x]` prefix and the agent id that proposed each. Say the constraint out
loud: Meko's own `memory_promote` cannot be undone, so promotion is the moment that matters.

**0:50 - 1:30 | A rule that does not pass yet.**
`witness propose` for the discount rule. Baseline check fails: this is a design agent
handing work to an implementation agent as a test that does not exist yet. Show that nothing
is shared.

**1:30 - 2:20 | Agent two implements it.**
`witness run --agent replay --recording fixtures/recordings/discount.json --task "..."`.
Show the served rules block in the prompt file, the files it wrote, then `witness prove` and
`witness share`. The rule appears in Meko's collective memory with the commit it was proven
at.

**2:20 - 2:50 | The same memory, a different agent.**
`witness serve --agent codex` prints exactly what a second agent receives: one shared
memory, every coding agent, in one command.

**2:50 - 3:40 | Drift, and revocation without a human.**
Run the undocumented-function edit. `witness run` rechecks every shared rule; R-002 fails and
is revoked in the same breath. Cut to `witness serve` again: the rule is gone. Cut to Meko's
UI: the collective memory entry is gone, and a tombstone memory explains why.

**3:40 - 4:20 | The trace.**
`witness trace R-002`: proposed, proven, shared, rechecked, revoked, with commits and agents.
`git log -- .witness/ledger.jsonl`: the memory's history is in the repository's history.

**4:20 - 4:45 | What it costs.**
Honest numbers from the run just shown: checks take about 0.05 s each here; a real suite is
seconds to minutes. No benchmark claims until they are measured and committed.

**Close.** The repo, the setup command, the two files to read (`witness/gate.py`,
`witness/store.py`).

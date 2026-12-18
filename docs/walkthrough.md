# Walkthrough script: under five minutes

Target runtime 4:35. Narration is written to be read aloud at a normal pace; timings are
for the edit, not for a live take.

## Before recording

```sh
# 1. Meko running locally, no account
meko status
# 2. A clean demo repository with a Meko-backed datapack, four shared rules
rm -rf /tmp/witness-demo && cp -r fixtures/invoicer /tmp/witness-demo/invoicer
cd /tmp/witness-demo/invoicer && git init -q && git add -A && git commit -qm "initial invoicer"
export PYTHONPATH=/path/to/witness
python3 -m witness.cli --root . init --store meko \
  --meko-url http://127.0.0.1:7777/mcp --token "$(meko agent connect | awk '/Token/{print $2}')" \
  --datapack witness-team
```

Terminal: 16-18pt monospace, dark background, window 1280x720 or wider. Clear the screen
between segments. Never show `meko agent connect` output or any token on camera.

## Segments

### 0:00-0:30 | The problem
On screen: two panes. Left, an agent session starting cold. Right, `witness status`.
Narration:
> Every coding agent starts from zero. Meko fixes that: one datapack, one memory, every
> agent reads and writes it. But a shared memory is authority without evidence. Nobody
> knows whether it was ever true, or whether it still is. Witness makes a memory prove
> itself before it is shared, and takes it back when the proof stops holding.

### 0:30-1:00 | The gate in one picture
On screen: `docs/design.md`, the state diagram.
Narration:
> A rule is a sentence plus a command that passes when the sentence holds. Propose writes
> it as a private memory. Prove executes the check and records the exit code, the commit
> and the output digest. Only then can the gate promote it into the datapack's collective
> memory. Recheck runs every shared rule again, and a failure revokes the rule on the spot.
> Meko's own promote cannot be undone over MCP. The gate is the only thing holding a token
> that can un-promote, and agents never get that token.

### 1:00-1:40 | Sharing three rules
On screen: propose, prove, share for R-001 to R-003.
```sh
witness propose --text "Money is Decimal, never float." \
  --check "python3 -m unittest tests.test_money -q" --agent design-agent
witness prove R-001 && witness share R-001
witness status
```
Narration:
> Three conventions this codebase already keeps. Each one is proposed with its check, then
> proven by running that check against the current commit. Watch the last column: the rule
> only becomes shared after the execution, and the shared entry carries the commit it was
> proven at.

### 1:40-2:20 | A rule that cannot pass yet
On screen: propose R-004, show the failing baseline.
```sh
witness propose --text "Discounts come off the subtotal before tax and never make a total negative." \
  --check "python3 -m unittest tests.test_discount -q" --agent design-agent
```
Narration:
> Here is the interesting case. A design agent wants a rule for a feature that does not
> exist. Its check fails today, so the rule stays proposed. That is the design handoff: a
> sentence, and the test that will prove it, with nothing shared and no agent misled.

### 2:20-3:10 | The implementation agent
On screen: `witness run --agent opencode ...`, then the diff, then the tests passing.
Narration:
> The implementation agent is a different tool, on the same datapack. It receives the
> three shared rules with their checks, writes the feature, and runs the suite. Then the
> design rule is proven by the code that landed, and shared. The same memory, two agents,
> one feature, and the proof is the test that went from red to green.

### 3:10-3:50 | Revocation without a human
On screen: `witness run` with the undocumented-function edit, then `witness serve`.
Narration:
> Now drift. An agent adds a public function with no docstring. The gate rechecks every
> shared rule after the run, the docstring rule fails, and it is revoked in the same breath:
> deleted from the collective memory, replaced by a tombstone, and gone from what the next
> agent is served. No human cleaned up, and no agent inherited a rule that no longer holds.

### 3:50-4:20 | The trace
On screen: `witness trace R-002`, then `git log -- .witness/ledger.jsonl`.
Narration:
> Every transition is one line in an append-only ledger that is committed with the code.
> Proposed, proven, shared, rechecked, revoked, each with a commit and an agent. The
> memory's history sits in the same git log as the change it governs.

### 4:20-4:35 | Close
On screen: the repository root, then the quickstart line.
Narration:
> Two commands to run it yourself: install Meko, then `./scripts/demo.sh`. The gate, the
> ledger and the Meko client are about sixteen hundred lines of standard-library Python.

## Voiceover sheet

Record as one file, or per segment named by start time. Mux with:

```sh
ffmpeg -i walkthrough.mp4 -i voiceover.wav -c:v copy -c:a aac -shortest walkthrough-vo.mp4
```

| Start | Words | Segment |
| --- | --- | --- |
| 0:00 | 74 | The problem |
| 0:30 | 88 | The gate in one picture |
| 1:00 | 76 | Sharing three rules |
| 1:40 | 62 | A rule that cannot pass yet |
| 2:20 | 63 | The implementation agent |
| 3:10 | 65 | Revocation without a human |
| 3:50 | 55 | The trace |
| 4:20 | 33 | Close |

## What must be visible, or the video is not evidence

- the shared count changing only after a passing execution
- the failing baseline for R-004, and that `share` refuses it
- two different agent names in the same datapack's memory
- the revocation line, and the rule missing from `witness serve` afterwards
- the trace with real commit hashes

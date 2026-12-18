"""witness: a command line over the gate."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .agents import get_agent
from .config import Config
from .gate import Gate, GateError
from .inject import render
from .ledger import Ledger, SHARED
from .store import StoreError, open_store


# -- helpers ---------------------------------------------------------------
def _open(args, require_store: bool = True):
    cfg = Config.load(getattr(args, "root", ".") or ".")
    if cfg.store == "meko" and not cfg.meko_token:
        raise SystemExit(
            "store is set to meko but no token is configured.\n"
            "Run: witness init --store meko --meko-url http://127.0.0.1:7777/mcp --token <token>\n"
            "or set WITNESS_MEKO_TOKEN. `meko agent connect` prints the URL and token."
        )
    store = open_store(cfg) if require_store else None
    ledger = Ledger(cfg.ledger_path)
    gate = Gate(cfg, store, ledger, repo=str(cfg.root))
    return cfg, store, ledger, gate


def _table(rows: list[list[str]], headers: list[str]) -> str:
    widths = [max(len(str(row[i])) for row in [headers] + rows) for i in range(len(headers))]
    out = ["  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))]
    out.append("  ".join("-" * width for width in widths))
    for row in rows:
        out.append("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)))
    return "\n".join(out)


def _print_rule(rule, verbose: bool = False) -> None:
    print(f"{rule.id}  {rule.state.upper():9} {rule.text}")
    print(f"      check: {rule.check}")
    if rule.proof:
        proof = rule.proof
        print(f"      last run: exit {proof.get('exit_code')} in {proof.get('duration_s')}s "
              f"at {(proof.get('commit') or 'no-git')[:12]} ({proof.get('ran_at')})")
    if rule.revoked:
        print(f"      revoked: {rule.revoked.get('reason')}")
    if verbose and rule.proof:
        print("      output tail:")
        for line in (rule.proof.get("output_tail") or "").splitlines()[-6:]:
            print(f"        {line}")


# -- commands --------------------------------------------------------------
def cmd_init(args) -> int:
    cfg = Config.load(args.root)
    cfg.store = args.store
    if args.meko_url:
        cfg.meko_url = args.meko_url
    if args.token:
        cfg.meko_token = args.token
    if args.datapack:
        cfg.datapack = args.datapack
    cfg.save()
    print(f"witness: wrote {cfg.config_path}")
    print(f"store: {cfg.store}" + (f"  datapack: {cfg.datapack}" if cfg.store == "meko" else ""))
    if cfg.store == "meko":
        print(f"meko: {cfg.meko_url}")
    return 0


def cmd_doctor(args) -> int:
    cfg = Config.load(args.root)
    rows = [["root", str(cfg.root)], ["store", cfg.store], ["datapack", cfg.datapack]]
    if cfg.store == "meko":
        rows.append(["meko url", cfg.meko_url])
        rows.append(["token", "set" if cfg.meko_token else "MISSING"])
        try:
            store = open_store(cfg)
            promoted = store.promoted()
            rows.append(["meko reachable", f"yes, {len(promoted)} shared memories"])
        except StoreError as exc:
            rows.append(["meko reachable", f"NO: {exc}"])
    for name, agent in [("claude", "claude"), ("codex", "codex"), ("opencode", "opencode")]:
        ok, detail = get_agent(name).available()
        rows.append([f"agent {name}", detail])
    print(_table(rows, ["thing", "value"]))
    return 0


def cmd_propose(args) -> int:
    cfg, store, ledger, gate = _open(args)
    try:
        rule = gate.propose(args.text, args.check, scope=args.scope, agent=args.agent, rule_id=args.id)
    except GateError as exc:
        print(f"witness: {exc}")
        return 2
    _print_rule(rule, verbose=True)
    baseline = ledger.trace(rule.id)[-1].get("baseline", {})
    verdict = "passes today" if baseline.get("passed") else "does not pass yet"
    print(f"\nbaseline check {verdict} (exit {baseline.get('exit_code')}). "
          f"{rule.id} stays proposed until `witness prove {rule.id}` records a passing run.")
    return 0


def cmd_prove(args) -> int:
    cfg, store, ledger, gate = _open(args)
    try:
        rule = gate.prove(args.rule_id, agent=args.agent)
    except GateError as exc:
        print(f"witness: {exc}")
        return 2
    _print_rule(rule, verbose=True)
    if rule.state == "proven":
        print(f"\n{rule.id} is proven. `witness share {rule.id}` puts it in shared memory.")
        return 0
    print(f"\n{rule.id} is still {rule.state}: the check did not pass, so it is not shared.")
    return 1


def cmd_share(args) -> int:
    cfg, store, ledger, gate = _open(args)
    try:
        rule = gate.share(args.rule_id, agent=args.agent)
    except (GateError, StoreError) as exc:
        print(f"witness: {exc}")
        return 2
    _print_rule(rule)
    print(f"\n{rule.id} is shared in datapack '{cfg.datapack}'. "
          "Every agent reading this datapack now receives it.")
    return 0


def cmd_recheck(args) -> int:
    cfg, store, ledger, gate = _open(args)
    revoked = gate.recheck(agent=args.agent or "witness:gate")
    if not revoked:
        print("every shared rule still passes.")
        return 0
    for rule in revoked:
        _print_rule(rule)
    print(f"\n{len(revoked)} rule(s) revoked and removed from shared memory.")
    return 1


def cmd_revoke(args) -> int:
    cfg, store, ledger, gate = _open(args)
    try:
        rule = gate.revoke(args.rule_id, args.reason, agent=args.agent)
    except (GateError, StoreError) as exc:
        print(f"witness: {exc}")
        return 2
    _print_rule(rule)
    print(f"\n{rule.id} is revoked: removed from shared memory, tombstone written.")
    return 0


def cmd_status(args) -> int:
    cfg, store, ledger, gate = _open(args, require_store=False)
    rules = gate.status()
    if not rules:
        print("no rules yet. `witness propose --text ... --check ...`")
        return 0
    rows = []
    for rule in rules:
        proof = rule.proof or {}
        rows.append([
            rule.id, rule.state, rule.text[:52],
            (proof.get("commit") or "")[:12],
            f"{proof.get('duration_s')}s" if proof else "",
        ])
    print(_table(rows, ["rule", "state", "text", "proven at", "check time"]))
    shared = [rule for rule in rules if rule.state == SHARED]
    print(f"\n{len(shared)} shared, {len(rules) - len(shared)} not shared.")
    if cfg.store == "meko":
        try:
            live = store or open_store(cfg)
            print(f"meko datapack '{cfg.datapack}': {len(live.promoted())} shared memories")
        except StoreError as exc:
            print(f"meko: {exc}")
    return 0


def cmd_serve(args) -> int:
    cfg, store, ledger, gate = _open(args, require_store=False)
    block = render(ledger.rules())
    if not block:
        print("(no shared rules)")
    else:
        print(block)
    return 0


def cmd_trace(args) -> int:
    cfg, store, ledger, gate = _open(args, require_store=False)
    events = gate.trace(args.rule_id)
    if not events:
        print(f"no events for {args.rule_id}")
        return 1
    for event in events:
        detail = ""
        proof = event.get("proof") or event.get("baseline") or {}
        if proof:
            detail = f" exit={proof.get('exit_code')} commit={(proof.get('commit') or '')[:12]}"
        if event.get("reason"):
            detail += f" reason={event['reason']}"
        print(f"{event['ts']}  {event['event']:<12} by {event.get('agent') or '-':<18}{detail}")
    return 0


def cmd_run(args) -> int:
    cfg, store, ledger, gate = _open(args)
    repo = str(Path(args.repo or cfg.root).resolve())
    rules = ledger.rules()
    block = render(rules)
    task = Path(args.task_file).read_text() if args.task_file else (args.task or "")
    if not task.strip():
        print("witness: give a task with --task or --task-file")
        return 2
    prompt = f"{task.strip()}\n\n{block}\n"
    if block:
        prompt += ("\nRun the check of any rule you touch. If a rule cannot hold for this change, "
                   "stop and say so rather than working around it.\n")

    agent = get_agent(args.agent, recording=args.recording)
    ok, detail = agent.available()
    if not ok:
        print(f"witness: agent {agent.name} is not usable here: {detail}")
        return 3
    missing = [name for name in getattr(agent, "requires_env", ()) if not os.environ.get(name)]
    if missing:
        print(f"witness: {agent.name} needs {', '.join(missing)} in the environment")
        return 3

    if cfg.store == "meko":
        for command in agent.mcp_setup(cfg.meko_url, cfg.meko_token):
            done = subprocess.run(command, cwd=repo, capture_output=True, text=True)
            status = "ok" if done.returncode == 0 else f"exit {done.returncode}"
            print(f"mcp setup: {' '.join(command[:5])} ... {status}")
            if done.returncode != 0 and done.stderr.strip():
                print(f"  {done.stderr.strip()[:200]}")
        if hasattr(agent, "write_config") and cfg.meko_token:
            print(f"mcp config: {agent.write_config(repo, cfg.meko_url, cfg.meko_token)}")

    run_env = {"MEKO_TOKEN": cfg.meko_token} if cfg.meko_token else {}

    print(f"running {agent.name} with {len([r for r in rules.values() if r.state == SHARED])} shared rule(s)")
    result = agent.run(prompt, repo, cfg, timeout=args.timeout, env=run_env)
    print(f"{agent.name}: exit {result.exit_code} in {result.duration_s}s")
    if result.summary().strip():
        print("--- agent output (tail) ---")
        print(result.summary())

    changed = subprocess.run(["git", "status", "--porcelain"], cwd=repo,
                             capture_output=True, text=True).stdout.strip()
    if changed:
        print("--- changed files ---")
        print(changed)

    revoked = gate.recheck(agent=f"{agent.name}:post-run")
    if revoked:
        print("--- revoked by this run ---")
        for rule in revoked:
            _print_rule(rule)

    runs_dir = Path(cfg.dir) / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "agent": agent.name, "task": task.strip(), "repo": repo,
        "exit_code": result.exit_code, "duration_s": result.duration_s,
        "served_rules": [rule.id for rule in rules.values() if rule.state == SHARED],
        "revoked": [rule.id for rule in revoked],
        "changed_files": [line[3:] for line in changed.splitlines() if line.strip()],
        "prompt_path": result.prompt_path,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (runs_dir / f"{time.strftime('%Y%m%dT%H%M%S')}-{agent.name}.json").write_text(
        json.dumps(record, indent=2) + "\n")
    return 0 if result.exit_code == 0 and not revoked else 1


# -- parser ---------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="witness",
        description="Execution-gated team memory: a rule is shared only after its check runs, "
                    "and it is revoked the moment the check fails.",
    )
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="write .witness/config.json")
    init.add_argument("--store", choices=["local", "meko"], default="local")
    init.add_argument("--meko-url", default=None)
    init.add_argument("--token", default=None)
    init.add_argument("--datapack", default=None)
    init.set_defaults(func=cmd_init)

    doctor = sub.add_parser("doctor", help="check config, Meko and the agent CLIs")
    doctor.set_defaults(func=cmd_doctor)

    propose = sub.add_parser("propose", help="add a rule with its check")
    propose.add_argument("--text", required=True)
    propose.add_argument("--check", required=True, help="shell command that passes when the rule holds")
    propose.add_argument("--scope", default="**")
    propose.add_argument("--agent", default="")
    propose.add_argument("--id", default=None)
    propose.set_defaults(func=cmd_propose)

    prove = sub.add_parser("prove", help="execute a rule's check and record the evidence")
    prove.add_argument("rule_id")
    prove.add_argument("--agent", default="")
    prove.set_defaults(func=cmd_prove)

    share = sub.add_parser("share", help="promote a proven rule into shared memory")
    share.add_argument("rule_id")
    share.add_argument("--agent", default="")
    share.set_defaults(func=cmd_share)

    recheck = sub.add_parser("recheck", help="re-run every shared rule; revoke the failures")
    recheck.add_argument("--agent", default="")
    recheck.set_defaults(func=cmd_recheck)

    revoke = sub.add_parser("revoke", help="revoke a rule now")
    revoke.add_argument("rule_id")
    revoke.add_argument("--reason", required=True)
    revoke.add_argument("--agent", default="")
    revoke.set_defaults(func=cmd_revoke)

    status = sub.add_parser("status", help="show every rule and its state")
    status.set_defaults(func=cmd_status)

    serve = sub.add_parser("serve", help="print the rule block an agent receives")
    serve.add_argument("--agent", default="")
    serve.set_defaults(func=cmd_serve)

    trace = sub.add_parser("trace", help="show one rule's history")
    trace.add_argument("rule_id")
    trace.set_defaults(func=cmd_trace)

    run = sub.add_parser("run", help="run a coding agent with the served rules")
    run.add_argument("--agent", default="claude")
    run.add_argument("--task", default=None)
    run.add_argument("--task-file", default=None)
    run.add_argument("--repo", default=None)
    run.add_argument("--recording", default=None, help="required by the replay agent")
    run.add_argument("--timeout", type=int, default=900)
    run.set_defaults(func=cmd_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except StoreError as exc:
        print(f"witness: {exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())

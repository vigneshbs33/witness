"""Running a rule's check, and recording what happened when it ran.

A rule is only worth sharing if its check has actually been executed against a real
commit. This module produces that evidence: exit code, duration, output digest, commit.
"""

from __future__ import annotations

import hashlib
import os
import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


def git_commit(cwd: str | Path) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(cwd),
            capture_output=True, text=True, timeout=15,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def git_dirty(cwd: str | Path) -> bool:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"], cwd=str(cwd),
            capture_output=True, text=True, timeout=15,
        )
        return bool(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False


#: A check that reports success without running anything is not evidence. Witness treats a
#: passing run whose output shows no tests or assertions as vacuous, and the gate refuses it.
VACUOUS_MARKERS = (
    "ran 0 tests",
    "no tests ran",
    "0 passed",
    "no test",
)


def is_vacuous(output: str) -> bool:
    """True when a passing check evidently executed nothing."""
    lowered = output.lower()
    return any(marker in lowered for marker in VACUOUS_MARKERS)


def run_check(command: str, cwd: str | Path, timeout: int = 300, env: dict | None = None) -> dict:
    """Execute a rule's check in the guarded repository and return its evidence."""
    started = time.monotonic()
    merged_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
    try:
        completed = subprocess.run(
            command, shell=True, cwd=str(cwd), capture_output=True, text=True,
            timeout=timeout, env=merged_env,
        )
        exit_code, output = completed.returncode, (completed.stdout or "") + (completed.stderr or "")
    except subprocess.TimeoutExpired as exc:
        exit_code = 124
        output = f"check timed out after {timeout}s\n{exc.stdout or ''}{exc.stderr or ''}"
    duration = time.monotonic() - started
    tail = output.strip().splitlines()[-12:]
    vacuous = exit_code == 0 and is_vacuous(output)
    return {
        "vacuous": vacuous,
        "command": command,
        "exit_code": exit_code,
        "passed": exit_code == 0,
        "duration_s": round(duration, 2),
        "output_sha256": hashlib.sha256(output.encode("utf-8", "replace")).hexdigest(),
        "output_tail": "\n".join(tail),
        "commit": git_commit(cwd),
        "dirty": git_dirty(cwd),
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def evidence_text(rule, proof: dict) -> str:
    """The artifact Witness stores beside the memory: what was run, where, and what it said."""
    lines = [
        f"rule: {rule.id}",
        f"text: {rule.text}",
        f"check: {proof['command']}",
        f"commit: {proof['commit'] or '(no git)'}",
        f"exit_code: {proof['exit_code']}",
        f"passed: {proof['passed']}",
        f"duration_s: {proof['duration_s']}",
        f"ran_at: {proof['ran_at']}",
        f"output_sha256: {proof['output_sha256']}",
        "",
        "output (tail):",
        proof["output_tail"],
    ]
    return "\n".join(lines) + "\n"

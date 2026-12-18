"""Shared test helpers: a throwaway copy of the fixture repository, under git."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "invoicer"
RECORDINGS = Path(__file__).resolve().parents[1] / "fixtures" / "recordings"

CHECK_MONEY = "python3 -m unittest tests.test_money -q"
CHECK_DOCSTRINGS = "python3 -m unittest tests.test_docstrings -q"
CHECK_TAX = "python3 -m unittest tests.test_tax -q"
CHECK_DISCOUNT = "python3 -m unittest tests.test_discount -q"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout


def make_repo() -> tuple[Path, Path]:
    """Copy the fixture somewhere writable and make it a git repository with one commit."""
    root = Path(tempfile.mkdtemp(prefix="witness-test-"))
    repo = root / "invoicer"
    shutil.copytree(FIXTURE, repo)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Witness Test")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "initial invoicer")
    return root, repo


def apply_recording(repo: Path, name: str) -> None:
    import json

    data = json.loads((RECORDINGS / name).read_text())
    for relative, content in data["files"].items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

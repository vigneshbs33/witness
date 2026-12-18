"""The agent interface, and how a run is recorded."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class RunResult:
    agent: str
    exit_code: int
    duration_s: float
    stdout: str
    stderr: str
    command: list[str]
    prompt_path: str

    def summary(self, limit: int = 1200) -> str:
        out = (self.stdout or "").strip()
        err = (self.stderr or "").strip()
        text = out if out else err
        return text[-limit:]


class Agent:
    name = "base"
    binary = ""
    #: True when this adapter has been exercised end to end in this repository.
    verified = False
    note = ""
    #: Extra environment the CLI needs for a headless run.
    default_env: dict[str, str] = {}
    #: Environment variables the caller must supply (keys, tokens).
    requires_env: tuple[str, ...] = ()

    def available(self) -> tuple[bool, str]:
        if not self.binary:
            return True, "in-process"
        path = shutil.which(self.binary)
        if path:
            return True, path
        return False, f"{self.binary} is not on PATH"

    def mcp_setup(self, url: str, token: str) -> list[list[str]]:
        """Commands that point the agent at Meko. Empty when the adapter writes its own config."""
        return []

    def command(self, prompt: str, repo: str) -> list[str]:
        raise NotImplementedError

    def prepare(self, prompt: str, repo: str, config) -> str:
        """Write the prompt (task + served rules) where the run can be audited."""
        prompts = Path(config.dir) / "prompts"
        prompts.mkdir(parents=True, exist_ok=True)
        path = prompts / f"{time.strftime('%Y%m%dT%H%M%S')}-{self.name}.md"
        path.write_text(prompt)
        return str(path)

    def run(self, prompt: str, repo: str, config, timeout: int = 900, env: dict | None = None) -> RunResult:
        prompt_path = self.prepare(prompt, repo, config)
        command = self.command(prompt, repo)
        started = time.monotonic()
        completed = subprocess.run(
            command, cwd=repo, capture_output=True, text=True, timeout=timeout,
            env={**os.environ, **self.default_env, **(env or {})}, stdin=subprocess.DEVNULL,
        )
        return RunResult(
            agent=self.name,
            exit_code=completed.returncode,
            duration_s=round(time.monotonic() - started, 2),
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            command=command,
            prompt_path=prompt_path,
        )


class ClaudeCode(Agent):
    name = "claude"
    binary = "claude"
    note = ("Claude Code headless. Flags checked against claude 2.1.352: "
            "`claude mcp add --transport http`, `-p/--print`, `--output-format`, "
            "`--permission-mode acceptEdits`, `--mcp-config`, `--strict-mcp-config`.")

    def write_config(self, repo: str, url: str, token: str) -> str:
        """A project-local MCP config, so the run does not edit the user's global config."""
        path = Path(repo) / ".witness" / "mcp.claude.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"mcpServers": {"meko": {
            "type": "http", "url": url,
            "headers": {"Authorization": f"Bearer {token}", "User-Agent": "witness/0.1"},
        }}}, indent=2) + "\n")
        return str(path)

    def command(self, prompt: str, repo: str) -> list[str]:
        config = Path(repo) / ".witness" / "mcp.claude.json"
        command = ["claude", "-p", prompt, "--output-format", "text",
                   "--permission-mode", "acceptEdits"]
        if config.exists():
            command += ["--mcp-config", str(config), "--strict-mcp-config"]
        return command


class GeminiCLI(Agent):
    name = "gemini"
    binary = "gemini"
    verified = True
    default_env = {"GEMINI_CLI_TRUST_WORKSPACE": "true"}
    requires_env = ("GEMINI_API_KEY",)
    note = ("Google Gemini CLI, free tier. Flags checked against gemini 0.74.1: "
            "`gemini mcp add --transport http --header`, `-p/--prompt`, `--approval-mode`, "
            "`--skip-trust`, `-m`.")

    def mcp_setup(self, url: str, token: str) -> list[list[str]]:
        return [[
            "gemini", "mcp", "add", "meko", url, "--transport", "http",
            "--header", f"Authorization: Bearer {token}",
            "--header", "User-Agent: witness/0.1",
            "--scope", "user", "--trust",
        ]]

    def command(self, prompt: str, repo: str) -> list[str]:
        model = os.environ.get("WITNESS_GEMINI_MODEL", self.model)
        return ["gemini", "-m", model, "--skip-trust", "--approval-mode", "yolo", "-p", prompt]

    #: Free-tier models come and go under load; override with WITNESS_GEMINI_MODEL.
    model = "gemini-3.5-flash-lite"


class Codex(Agent):
    name = "codex"
    binary = "codex"
    note = ("OpenAI Codex CLI. Flags checked against codex-cli 0.179.0: "
            "`codex mcp add <name> --url --bearer-token-env-var`, `codex exec`.")

    def mcp_setup(self, url: str, token: str) -> list[list[str]]:
        return [["codex", "mcp", "add", "meko", "--url", url,
                 "--bearer-token-env-var", "MEKO_TOKEN"]]

    def command(self, prompt: str, repo: str) -> list[str]:
        return ["codex", "exec", "--skip-git-repo-check", prompt]


class OpenCode(Agent):
    name = "opencode"
    binary = "opencode"
    note = "OpenCode (`opencode run`). MCP wiring is written into opencode.json."

    def mcp_setup(self, url: str, token: str) -> list[list[str]]:
        return []

    def write_config(self, repo: str, url: str, token: str) -> str:
        path = Path(repo) / "opencode.json"
        data = {}
        if path.exists():
            data = json.loads(path.read_text())
        data.setdefault("mcp", {})["meko"] = {
            "type": "remote", "url": url,
            # OpenCode interpolates {env:...} at load time, so no secret lands in the file.
            "headers": {"Authorization": "Bearer {env:MEKO_TOKEN}", "User-Agent": "witness/0.1"},
            "enabled": True,
        }
        data.setdefault("provider", {}).setdefault("google", {}).setdefault(
            "options", {})["apiKey"] = "{env:GEMINI_API_KEY}"
        path.write_text(json.dumps(data, indent=2) + "\n")
        return str(path)

    def command(self, prompt: str, repo: str) -> list[str]:
        return ["opencode", "run", prompt]


class Replay(Agent):
    """A deterministic agent: it applies a recorded edit instead of asking a model.

    The recording is a JSON file of file writes, so the whole gate can be exercised in CI
    and by a reader with no account, no key and no network.
    """

    name = "replay"
    binary = ""
    verified = True
    note = "Deterministic. Applies a recorded edit (fixtures/recordings/*.json)."

    def __init__(self, recording: str):
        self.recording = recording

    def run(self, prompt: str, repo: str, config, timeout: int = 60, env: dict | None = None) -> RunResult:
        prompt_path = self.prepare(prompt, repo, config)
        started = time.monotonic()
        data = json.loads(Path(self.recording).read_text())
        written = []
        for relative, content in data.get("files", {}).items():
            target = Path(repo) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
            written.append(relative)
        for relative in data.get("delete", []):
            target = Path(repo) / relative
            if target.exists():
                target.unlink()
        elapsed = round(time.monotonic() - started, 2)
        return RunResult(
            agent=self.name, exit_code=0, duration_s=elapsed,
            stdout="applied recording " + str(self.recording) + "\nwrote: " + ", ".join(written),
            stderr="", command=["replay", str(self.recording)], prompt_path=prompt_path,
        )


AGENTS: dict[str, Agent] = {
    "gemini": GeminiCLI(),
    "claude": ClaudeCode(),
    "codex": Codex(),
    "opencode": OpenCode(),
}


def get_agent(name: str, recording: str | None = None) -> Agent:
    if name == "replay":
        if not recording:
            raise ValueError("the replay agent needs --recording")
        return Replay(recording)
    if name not in AGENTS:
        raise ValueError(f"unknown agent {name}; choose from {', '.join(list(AGENTS) + ['replay'])}")
    return AGENTS[name]

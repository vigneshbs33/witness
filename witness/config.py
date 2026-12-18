"""Configuration for a Witness workspace.

Witness keeps its state in ``.witness/`` at the root of the repository it guards:

    .witness/config.json   how to reach Meko (or the local store) and which datapack
    .witness/ledger.jsonl  append-only record of every rule state change (commit me)
    .witness/local_store.json  only when store = "local"
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

CONFIG_DIR = ".witness"


@dataclass
class Config:
    root: Path
    datapack: str = "witness"
    meko_url: str = "http://127.0.0.1:7777/mcp"
    meko_token: str = ""
    store: str = "local"  # "meko" | "local"
    agent_id: str = "witness:cli"

    @property
    def dir(self) -> Path:
        return Path(self.root) / CONFIG_DIR

    @property
    def config_path(self) -> Path:
        return self.dir / "config.json"

    @property
    def ledger_path(self) -> Path:
        return self.dir / "ledger.jsonl"

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        data["root"] = str(self.root)
        self.config_path.write_text(json.dumps(data, indent=2) + "\n")

    @classmethod
    def load(cls, root: str | Path = ".") -> "Config":
        root = Path(root).resolve()
        path = root / CONFIG_DIR / "config.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        data.pop("root", None)
        cfg = cls(root=root, **{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        # Environment wins, so a demo can point at Meko without editing the committed config.
        cfg.meko_url = os.environ.get("WITNESS_MEKO_URL", cfg.meko_url)
        cfg.meko_token = os.environ.get("WITNESS_MEKO_TOKEN", cfg.meko_token)
        cfg.store = os.environ.get("WITNESS_STORE", cfg.store)
        cfg.datapack = os.environ.get("WITNESS_DATAPACK", cfg.datapack)
        cfg.agent_id = os.environ.get("WITNESS_AGENT_ID", cfg.agent_id)
        return cfg

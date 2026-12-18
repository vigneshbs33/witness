"""Where a rule actually lives.

Two backends implement the same four operations:

``MekoStore``   a real Meko datapack. A rule is written as a private memory, promoted into
                the datapack's collective memory only by the gate, and deleted from the
                collective memory on revocation (Meko's REST API; its MCP tools refuse,
                see docs/design.md).
``LocalStore``  a JSON file next to the ledger. Same semantics, no server, used by the
                test suite and by anyone who wants to see the gate run without Meko.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path


class StoreError(RuntimeError):
    pass


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class LocalStore:
    """A datapack in a file. Private memories, promoted memories, artifacts."""

    kind = "local"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text(json.dumps({"memories": [], "promoted": [], "artifacts": {}}))
        self._data = json.loads(self.path.read_text())

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._data, indent=1))

    def remember(self, agent_id: str, text: str, metadata: dict | None = None) -> str:
        memory_id = _new_id("mem")
        self._data["memories"].append({
            "id": memory_id, "agent_id": agent_id, "text": text,
            "metadata": metadata or {}, "state": "private",
        })
        self._save()
        return memory_id

    def promote(self, memory_ids: list[str]) -> list[str]:
        promoted = []
        for memory in self._data["memories"]:
            if memory["id"] in memory_ids and memory["state"] == "private":
                memory["state"] = "promoted"
                promoted.append(memory["id"])
                self._data["promoted"].append({
                    "id": memory["id"], "data": memory["text"],
                    "agent_id": memory["agent_id"], "metadata": memory["metadata"],
                })
        self._save()
        return promoted

    def revoke(self, promoted_id: str) -> bool:
        before = len(self._data["promoted"])
        self._data["promoted"] = [p for p in self._data["promoted"] if p["id"] != promoted_id]
        for memory in self._data["memories"]:
            if memory["id"] == promoted_id:
                memory["state"] = "revoked"
        self._save()
        return len(self._data["promoted"]) != before

    def promoted(self) -> list[dict]:
        return list(self._data["promoted"])

    def search(self, query: str, limit: int = 8) -> list[dict]:
        words = [w.lower() for w in query.split() if len(w) > 2]
        scored = []
        for item in self._data["promoted"]:
            text = item["data"].lower()
            score = sum(text.count(word) for word in words)
            if score:
                scored.append((score, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [dict(item, score=score) for score, item in scored[:limit]]

    def put_artifact(self, filename: str, data: bytes, content_type: str) -> str:
        digest = hashlib.sha256(data).hexdigest()
        self._data["artifacts"][digest] = {
            "filename": filename, "content_type": content_type,
            "data": data.decode("utf-8", "replace"),
        }
        self._save()
        return digest

    def get_artifact(self, content_hash: str) -> dict | None:
        return self._data["artifacts"].get(content_hash)


class MekoStore:
    """A real Meko datapack.

    Every Meko tool needs a ``conversation_id``; Witness opens one conversation per
    agent session and passes it on every call, so Meko's traces show which agent did
    what.
    """

    kind = "meko"

    def __init__(self, url: str, token: str, datapack: str = "witness", agent_id: str = "witness:cli"):
        from .mcp import MCPClient, MCPError

        self.mcp = MCPClient(url, token)
        self.datapack = datapack
        self.agent_id = agent_id
        self._datapack_id: str | None = None
        self._conversation: str | None = None
        try:
            self.mcp.initialize()
        except MCPError as exc:
            raise StoreError(
                f"Meko is not reachable at {url} ({exc}). Run `witness setup` or set "
                "WITNESS_STORE=local to use the file store."
            ) from None

    # -- plumbing ----------------------------------------------------------
    def _conv(self) -> str:
        if not self._conversation:
            created = self.mcp.call("conversation_create", {"title": f"witness/{self.agent_id}"})
            self._conversation = created.get("id") or created.get("conversation_id")
        return self._conversation

    def datapack_id(self) -> str:
        if self._datapack_id:
            return self._datapack_id
        listing = self.mcp.call("datapack_list", {"conversation_id": self._conv()})
        for item in listing if isinstance(listing, list) else listing.get("datapacks", []):
            if item.get("datapack_name") == self.datapack or item.get("name") == self.datapack:
                self._datapack_id = item["datapack_id"]
                return self._datapack_id
        created = self.mcp.call("datapack_create", {"conversation_id": self._conv(), "name": self.datapack})
        self._datapack_id = created["datapack_id"]
        return self._datapack_id

    def _args(self, **extra) -> dict:
        return {"datapack_id": self.datapack_id(), "conversation_id": self._conv(), **extra}

    # -- the four operations ----------------------------------------------
    def remember(self, agent_id: str, text: str, metadata: dict | None = None) -> str:
        reply = self.mcp.call("memory_add", self._args(
            agent_id=agent_id, text=text,
            metadata=json.dumps(metadata or {}),
        ))
        results = reply.get("results") or []
        if not results:
            raise StoreError(f"memory_add returned no memory: {reply}")
        return results[0]["id"]

    def promote(self, memory_ids: list[str]) -> list[str]:
        reply = self.mcp.call("memory_promote", self._args(memory_ids=memory_ids))
        if reply.get("not_found_ids"):
            raise StoreError(f"Meko did not find {reply['not_found_ids']}")
        return reply.get("inserted_ids", []) + reply.get("updated_ids", [])

    def revoke(self, promoted_id: str) -> bool:
        """Delete a memory from the datapack's collective memory.

        Meko's MCP surface refuses this ("promotion can't be undone"), but the local
        REST API behind its own UI deletes one with the datapack id, and the gate holds
        the token that may call it.
        """
        import urllib.error
        import urllib.request

        base = self.mcp.url.rsplit("/mcp", 1)[0]
        url = f"{base}/api/v1/promoted-memories/{promoted_id}?datapack_id={self.datapack_id()}"
        req = urllib.request.Request(url, method="DELETE")
        req.add_header("Authorization", f"Bearer {self.mcp.token}")
        req.add_header("User-Agent", "witness/0.1")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            raise StoreError(f"revoke failed: HTTP {exc.code} {exc.read().decode()[:200]}") from None
        return bool(payload.get("data", {}).get("deleted"))

    def promoted(self) -> list[dict]:
        reply = self.mcp.call("memory_get_all", self._args(promoted=True))
        out = []
        for item in reply.get("promoted_memories", []):
            out.append({
                "id": item["id"],
                "data": item.get("data", ""),
                "agent_id": item.get("agent_id", ""),
                "metadata": item.get("metadata") or {},
            })
        return out

    def search(self, query: str, limit: int = 8) -> list[dict]:
        reply = self.mcp.call("context_search", self._args(query=query, limit=limit))
        hits = []
        results = reply.get("results") or {}
        for bucket in ("knowledge_base", "memory"):
            for item in results.get(bucket) or []:
                text = item.get("chunk_text") or item.get("memory") or item.get("data") or ""
                hits.append({
                    "id": item.get("id", ""),
                    "data": text,
                    "metadata": item.get("metadata_filters") or item.get("metadata") or {},
                    "score": item.get("rerank_score") or item.get("score") or 0,
                })
        hits.sort(key=lambda hit: hit.get("score") or 0, reverse=True)
        return hits[:limit]

    def put_artifact(self, filename: str, data: bytes, content_type: str) -> str:
        import base64

        reply = self.mcp.call("artifact_put", self._args(
            filename=filename,
            content_base64=base64.b64encode(data).decode(),
            content_type=content_type,
        ))
        return reply.get("content_hash") or reply.get("hash") or ""


def open_store(cfg) -> LocalStore | MekoStore:
    if cfg.store == "meko":
        return MekoStore(cfg.meko_url, cfg.meko_token, cfg.datapack, cfg.agent_id)
    return LocalStore(cfg.dir / "local_store.json")

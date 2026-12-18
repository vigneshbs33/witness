"""A small MCP client: JSON-RPC 2.0 over Streamable HTTP, standard library only.

Meko exposes its tools on an MCP endpoint (``http://127.0.0.1:7777/mcp`` for a local
install). Meko requires a ``User-Agent`` header and accepts its token as
``Authorization: Bearer <token>``. Responses are either JSON or a server-sent event
stream; both are handled here.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class MCPError(RuntimeError):
    """Raised when the MCP server returns a protocol or tool error."""


class MCPClient:
    def __init__(self, url: str, token: str = "", timeout: int = 60,
                 user_agent: str = "witness/0.1"):
        self.url = url
        self.token = token
        self.timeout = timeout
        self.user_agent = user_agent
        self._id = 0
        self._session: str | None = None
        self._ready = False

    # -- transport ---------------------------------------------------------
    def _post(self, payload: dict) -> dict:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        req.add_header("User-Agent", self.user_agent)
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        if self._session:
            req.add_header("Mcp-Session-Id", self._session)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                session = resp.headers.get("Mcp-Session-Id")
                if session:
                    self._session = session
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:  # pragma: no cover - network path
            detail = exc.read().decode("utf-8", "replace")[:400]
            raise MCPError(f"HTTP {exc.code} from {self.url}: {detail}") from None
        except urllib.error.URLError as exc:  # pragma: no cover - network path
            raise MCPError(f"cannot reach {self.url}: {exc.reason}") from None
        return self._decode(raw)

    @staticmethod
    def _decode(raw: str) -> dict:
        raw = raw.strip()
        if not raw:
            return {}
        if raw[0] in "{[":
            return json.loads(raw)
        events = [line[5:].strip() for line in raw.splitlines() if line.startswith("data:")]
        return json.loads(events[-1]) if events else {}

    # -- protocol ----------------------------------------------------------
    def initialize(self) -> dict:
        if self._ready:
            return {}
        result = self._post({
            "jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "witness", "version": "0.1"},
            },
        })
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except MCPError:  # some servers answer the notification with an empty 202
            pass
        self._ready = True
        return result

    def call(self, name: str, arguments: dict | None = None) -> dict:
        self.initialize()
        self._id += 1
        reply = self._post({
            "jsonrpc": "2.0", "id": self._id, "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        })
        if "error" in reply:
            raise MCPError(f"{name}: {reply['error'].get('message', reply['error'])}")
        result = reply.get("result", {})
        content = result.get("content") or []
        text = content[0].get("text", "") if content else ""
        try:
            payload = json.loads(text) if text else {}
        except json.JSONDecodeError:
            payload = {"raw": text}
        if result.get("isError"):
            detail = payload.get("detail") or payload.get("error") or payload.get("raw") or payload
            raise MCPError(f"{name}: {detail}")
        return payload

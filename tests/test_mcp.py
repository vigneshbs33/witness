import unittest

from witness.mcp import MCPClient, MCPError


class DecodeTest(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(MCPClient._decode('{"jsonrpc":"2.0","id":1,"result":{}}')["id"], 1)

    def test_server_sent_events(self):
        raw = 'event: message\ndata: {"jsonrpc":"2.0","id":2,"result":{"ok":true}}\n\n'
        self.assertEqual(MCPClient._decode(raw)["result"], {"ok": True})

    def test_empty_body(self):
        self.assertEqual(MCPClient._decode("   "), {})


class ErrorTest(unittest.TestCase):
    def test_tool_error_becomes_exception(self):
        client = MCPClient("http://example.invalid/mcp")

        def fake_post(payload):
            if payload.get("method") == "initialize":
                return {"result": {}}
            return {"result": {"isError": True, "content": [{"type": "text", "text": '{"detail": "nope"}'}]}}

        client._post = fake_post  # type: ignore[assignment]
        with self.assertRaises(MCPError) as caught:
            client.call("memory_add", {})
        self.assertIn("nope", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

"""Exercise the actual HTTP handler, session cookie, UI assets and SQLite file."""
from http.client import HTTPResponse
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app import Desk
import store


class Socket:
    def __init__(self, incoming):
        self.incoming = incoming
        self.outgoing = bytearray()

    def makefile(self, mode, *args):
        return io.BytesIO(self.incoming)

    def sendall(self, data):
        self.outgoing.extend(data)


class DeskTests(unittest.TestCase):
    def setUp(self):
        # A named workspace fixture also works on managed Windows desktops.
        data = Path(__file__).resolve().parents[1]/"data"
        data.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=data, suffix=".db",delete=False) as tmp:
            self.path = Path(tmp.name)
        self.addCleanup(self.path.unlink)
        store.initialize(self.path)
        self.server = SimpleNamespace(database=self.path, key=None, server_port=8765, session_keys={})
        self.cookie = ""

    def send(self, path, payload=None, origin="http://localhost:8765"):
        body = json.dumps(payload).encode() if payload is not None else b""
        method = "POST" if payload is not None else "GET"
        headers = (f"{method} {path} HTTP/1.0\r\nHost: localhost:8765\r\nOrigin: {origin}\r\n"
                   f"Cookie: {self.cookie}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        sock = Socket(headers.encode()+body)
        with patch.object(Desk,"log_message"):
            Desk(sock,("127.0.0.1",5050),self.server)
        response = HTTPResponse(Socket(bytes(sock.outgoing)))
        response.begin()
        if response.getheader("Set-Cookie"):
            self.cookie = response.getheader("Set-Cookie").split(";")[0]
        content = response.read()
        return response.status, json.loads(content) if "json" in response.getheader("Content-Type") else content

    def test_full_journey_and_reload(self):
        for asset in ("/","/app.js","/app.css"):
            status,body = self.send(asset)
            self.assertEqual(status,200)
            self.assertTrue(body)
        self.assertEqual(self.send("/api/state")[1]["mode"],"Offline demo")
        result = self.send("/api/chat",{"question":"I want a refund for NL-1042"})[1]
        self.assertEqual(result["trace"][-1]["result"]["request_status"],"pending")
        self.assertEqual(self.send("/api/approve",{"order_id":"NL-1042"})[1]["status"],"submitted")
        state = self.send("/api/state")[1]
        self.assertEqual(state["turns"][0]["answer"],result["answer"])
        self.assertEqual(state["refunds"][0]["status"],"submitted")
        self.cookie = ""
        self.assertEqual(self.send("/api/state")[1]["turns"],[])

    def test_invalid_requests(self):
        self.assertEqual(self.send("/api/chat",{"question":"hello"})[0],403)
        self.send("/api/state")
        self.assertEqual(self.send("/api/chat",{"question":"hello"},"http://other.test")[0],403)
        self.assertEqual(self.send("/api/chat",{"question":" "})[0],400)
        self.assertEqual(self.send("/api/approve",{"order_id":"NL-1042"})[0],400)
        self.assertEqual(self.send("/data/support.sqlite3")[0],404)

    def test_live_mode_is_session_scoped(self):
        self.send("/api/state")
        original = self.cookie
        self.assertEqual(self.send("/api/mode",{"mode":"live","key":"test-only"})[0],200)
        state = self.send("/api/state")[1]
        self.assertEqual(state["mode"],"OpenAI")
        self.assertNotIn("test-only",str(state))
        self.cookie = ""
        self.assertEqual(self.send("/api/state")[1]["mode"],"Offline demo")
        self.cookie = original
        self.assertEqual(self.send("/api/mode",{"mode":"offline"})[0],200)
        self.assertFalse(self.server.session_keys)

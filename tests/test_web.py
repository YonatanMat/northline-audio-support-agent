"""Exercise the actual HTTP handler, session cookie, UI assets and SQLite file."""
from http.client import HTTPResponse
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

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

    def test_guide_to_case_journey(self):
        self.send("/api/state")
        def chat(question):
            status, result = self.send("/api/chat",{"question":question})
            self.assertEqual(status,200)
            return result
        self.assertIn("Missing delivery",chat("Start guided troubleshooting")["choices"])
        self.assertIn("1 of 2",chat("Missing delivery")["answer"])
        self.assertIn("2 of 2",chat("Still happening")["answer"])
        self.assertEqual(self.send("/api/state")[1]["turns"][-1]["guide"]["index"],1)
        offer = chat("Still happening")
        self.assertEqual(self.send("/api/state")[1]["tickets"],[])
        chat(offer["choices"][0])
        case = self.send("/api/state")[1]["tickets"][0]
        self.assertIn("household",case["summary"])
        for action in ("note","note","resolve","resolve","reopen"):
            status,_ = self.send("/api/ticket",{"ticket_id":case["id"],"action":action,"note":"Checked the side door"})
            self.assertEqual(status,200)
        case = self.send("/api/state")[1]["tickets"][0]
        self.assertEqual([e["kind"] for e in case["events"]],["Note","Resolved","Reopened"])
        self.assertEqual(case["status"],"Open")
        self.assertIn("side door",chat("Show history for " + case["id"])["answer"])
        self.cookie = ""
        self.assertFalse(self.send("/api/state")[1]["tickets"])
        self.assertEqual(self.send("/api/ticket",{"ticket_id":case["id"],"action":"resolve"})[0],400)

    def test_guide_success_and_handbook(self):
        self.send("/api/state")
        articles = self.send("/api/handbook")[1]
        self.assertEqual(len({doc["id"] for doc in articles}),len(articles))
        guide = self.send("/api/chat",{"question":"Walk me through microphone troubleshooting"})[1]
        self.assertIn(guide["source"],[doc["id"] for doc in articles])
        answer = self.send("/api/chat",{"question":"That fixed it"})[1]
        self.assertNotIn("guide",answer)
        self.assertFalse(self.send("/api/state")[1]["tickets"])

    @patch("knowledge.post")
    def test_live_mode_is_session_scoped(self, post):
        post.side_effect = [{"status":"completed"}, {"status":"completed","output":[
            {"type":"message","content":[{"type":"output_text","text":"Hello from live support."}]}]}]
        self.send("/api/state")
        original = self.cookie
        self.assertEqual(self.send("/api/mode",{"mode":"live","key":"test-only"})[0],200)
        state = self.send("/api/state")[1]
        self.assertEqual(state["mode"],"OpenAI")
        self.assertNotIn("test-only",str(state))
        self.assertEqual(self.send("/api/chat",{"question":"Hello"})[1]["answer"],"Hello from live support.")
        self.assertEqual([c.args[0] for c in post.call_args_list],["responses","responses"])
        self.assertEqual(post.call_args.args[2],"test-only")
        self.cookie = ""
        self.assertEqual(self.send("/api/state")[1]["mode"],"Offline demo")
        self.cookie = original
        self.assertEqual(self.send("/api/mode",{"mode":"offline"})[0],200)
        self.assertFalse(self.server.session_keys)

    @patch("knowledge.urlopen")
    def test_failed_connection_reports_cause_before_switching(self, open_url):
        self.send("/api/state")
        for code, message in [(401,"key was rejected"),(429,"insufficient quota")]:
            body = io.BytesIO(b'{"error":{"code":"insufficient_quota","message":"sensitive text"}}')
            open_url.side_effect = HTTPError("https://api.openai.com",code,"error",{},body)
            status,data = self.send("/api/mode",{"mode":"live","key":"test-only"})
            self.assertEqual(status,502)
            self.assertIn(message,data["error"])
            self.assertNotIn("sensitive text",data["error"])
            self.assertFalse(self.server.session_keys)
            self.assertEqual(self.send("/api/state")[1]["mode"],"Offline demo")

    @patch("knowledge.urlopen",side_effect=AssertionError("Unexpected OpenAI request"))
    @patch("claude.urlopen")
    def test_anthropic_connection_handbook_and_order(self, transport, openai):
        def reply(reason, blocks):
            return io.BytesIO(json.dumps({"stop_reason":reason,"content":blocks}).encode())
        transport.side_effect = [
            reply("end_turn",[{"type":"text","text":"OK"}]),
            reply("tool_use",[
                {"type":"tool_use","id":"a","name":"get_order_details","input":{"order_id":"NL-1042"}},
                {"type":"tool_use","id":"b","name":"search_handbook","input":{"query":"limited warranty"}}]),
            reply("end_turn",[{"type":"text","text":"The limited warranty covers defects. [WAR-01]"}])]
        self.send("/api/state")
        key = "sk-ant-test-fixture"
        self.assertEqual(self.send("/api/mode",{"mode":"live","key":key})[0],200)
        self.assertEqual(self.send("/api/state")[1]["mode"],"Anthropic")
        status,result = self.send("/api/chat",{"question":"What warranty applies to NL-1042?"})
        self.assertEqual(status,200)
        self.assertIn("WAR-01",result["answer"])
        self.assertEqual(len(result["trace"]),2)
        for call in transport.call_args_list:
            request = call.args[0]
            self.assertEqual(request.full_url,"https://api.anthropic.com/v1/messages")
            self.assertEqual(request.get_header("X-api-key"),key)
        payload = json.loads(request.data)
        self.assertIn("input_schema",payload["tools"][0])
        blocks = payload["messages"][-1]["content"]
        self.assertEqual([b["tool_use_id"] for b in blocks],["a","b"])
        self.assertEqual(json.loads(blocks[0]["content"])["product"],"Arc One")
        openai.assert_not_called()

    @patch("claude.urlopen")
    def test_anthropic_rejected_key_stays_offline(self, transport):
        self.send("/api/state")
        transport.side_effect = HTTPError("https://api.anthropic.com",401,"Unauthorized",{},None)
        status,result = self.send("/api/mode",{"mode":"live","key":"sk-ant-test-fixture"})
        self.assertEqual(status,502)
        self.assertIn("Anthropic HTTP 401",result["error"])
        self.assertFalse(self.server.session_keys)

    @patch("claude.urlopen")
    def test_model_upgrade_applies_to_probe_and_chat(self,transport):
        def response():
            return io.BytesIO(b'{"content":[{"type":"text","text":"OK"}],"stop_reason":"end_turn"}')
        transport.side_effect = [response(),response(),response()]
        self.send("/api/state")
        self.assertEqual(self.send("/api/mode",{"mode":"live","key":"sk-ant-test-fixture"})[0],200)
        self.assertEqual(self.send("/api/mode",{"mode":"live","claude_tier":"sonnet"})[0],200)
        self.assertEqual(self.send("/api/chat",{"question":"Hello"})[0],200)
        models = [json.loads(call.args[0].data)["model"] for call in transport.call_args_list]
        self.assertEqual(models[-2:],["claude-sonnet-5-5"]*2)

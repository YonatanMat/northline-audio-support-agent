"""Launch the local Northline support desk with python app.py."""
import argparse
from contextlib import closing
from getpass import getpass
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import webbrowser
from urllib.request import ProxyHandler, build_opener

import agent
import claude
import knowledge
import store

ROOT = Path(__file__).resolve().parent
STATIC = {"/":("index.html","text/html"), "/app.css":("app.css","text/css"),
          "/app.js":("app.js","text/javascript")}


class Desk(BaseHTTPRequestHandler):
    def live_credentials(self, sid):
        return getattr(self.server, "session_keys", {}).get(sid, (self.server.key,None))

    def respond(self, code, body, content_type="application/json", cookie=None):
        if content_type == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if cookie:
            self.send_header("Set-Cookie",f"northline={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def session(self, db):
        cookies = SimpleCookie()
        cookies.load(self.headers.get("Cookie",""))
        sid = cookies["northline"].value if "northline" in cookies else ""
        return sid if db.execute("SELECT 1 FROM sessions WHERE id=?",(sid,)).fetchone() else None

    def do_GET(self):
        if not self.local():
            return self.respond(403,{"error":"Local access required."})
        if self.path in STATIC:
            file, mime = STATIC[self.path]
            return self.respond(200,(ROOT/"web"/file).read_bytes(),mime)
        if self.path == "/api/handbook":
            return self.respond(200,knowledge.chunks())
        if self.path != "/api/state":
            return self.respond(404,{"error":"Not found."})
        with closing(store.connect(self.server.database)) as db, db:
            sid = self.session(db)
            if not sid:
                sid = secrets.token_urlsafe(32)
                db.execute("INSERT INTO sessions VALUES (?,1)",(sid,))
            refunds = [dict(r) for r in db.execute("SELECT order_id,status FROM refunds WHERE session=?",(sid,))]
            orders = [dict(r) for r in db.execute("""SELECT o.id,o.product FROM orders o
                JOIN sessions s ON s.customer=o.customer WHERE s.id=? ORDER BY o.id""",(sid,))]
            key, model = self.live_credentials(sid)
            state = {"mode":"Anthropic" if claude.is_claude(key) else "OpenAI" if key else "Offline demo",
                     "active_model":model,
                     "live_providers":["Anthropic","OpenAI"], "server_live":bool(self.server.key), "turns":store.history(db,sid),
                     "refunds":refunds, "orders":orders, "tickets":store.tickets(db,sid)}
        self.respond(200,state,cookie=sid)

    def do_POST(self):
        if not self.local() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.respond(403,{"error":"Open the desk in its local browser tab."})
        if self.path not in ("/api/chat","/api/approve","/api/mode","/api/ticket"):
            return self.respond(404,{"error":"Not found."})
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 16000 or self.headers.get_content_type() != "application/json":
                raise ValueError("Expected a small JSON message.")
            data = json.loads(self.rfile.read(length))
            field = {"/api/chat":"question", "/api/approve":"order_id", "/api/mode":"mode",
                     "/api/ticket":"ticket_id"}[self.path]
            value = data.get(field) if isinstance(data,dict) else None
            if not isinstance(value,str) or not 0 < len(value.strip()) <= 1600:
                raise ValueError("Enter up to 1600 characters.")
            with closing(store.connect(self.server.database)) as db, db:
                sid = self.session(db)
                if not sid:
                    return self.respond(403,{"error":"Reload the page to start a session."})
                if self.path == "/api/mode":
                    if self.server.key:
                        raise ValueError("This server was started in live mode.")
                    if value == "offline":
                        self.server.session_keys.pop(sid,None)
                    elif value == "live":
                        key = data.get("key") or self.live_credentials(sid)[0] or os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY")
                        if not isinstance(key,str) or not key.strip():
                            raise ValueError("Enter an Anthropic or OpenAI API key.")
                        key = key.strip()
                        if not key.isascii() or not key.isprintable() or " " in key or "\\" in key or key.count("sk-") > 1:
                            raise ValueError("Paste one API key, without spaces, newlines or backslashes.")
                        if claude.is_claude(key):
                            model = claude.SONNET if data.get("claude_tier") == "sonnet" else claude.model()
                            claude.message(key,[{"role":"user","content":"Reply with OK."}],"",[],64,model_id=model)
                        else:
                            model = os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"
                            probe = knowledge.post("responses", {
                                "model":model, "input":"Reply with OK.", "store":False,
                                "tools":agent.SCHEMAS, "parallel_tool_calls":False,
                                "tool_choice":"none", "max_output_tokens":64,
                            }, key)
                            if probe.get("status") != "completed":
                                raise RuntimeError("The chat model did not complete the connection check. Try again.")
                        self.server.session_keys[sid] = (key,model)
                        return self.respond(200,{"ok":True,"verified_model":model})
                    else:
                        raise ValueError("Unknown chat mode.")
                    return self.respond(200,{"ok":True})
                db.execute("BEGIN IMMEDIATE")
                if self.path == "/api/chat":
                    result = agent.run_turn(db,sid,value.strip(),*self.live_credentials(sid))
                elif self.path == "/api/ticket":
                    store.update_ticket(db,sid,value,data.get("action"),data.get("note"))
                    result = {"ok":True}
                else:
                    result = store.approve(db,sid,value.strip())
            self.respond(200,result)
        except (ValueError, UnicodeError) as exc:
            self.respond(400,{"error":str(exc)})
        except RuntimeError as exc:
            self.respond(502,{"error":str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            self.respond(500,{"error":"The support desk could not finish this request."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Use Anthropic or OpenAI for live chat")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--open-browser", action="store_true", help="Open the desk in your default browser")
    parser.add_argument("--database",default=str(ROOT/"data"/"support.sqlite3"))
    args = parser.parse_args()
    key = None
    if args.live:
        key = (os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY") or getpass("Anthropic or OpenAI API key (hidden): ")).strip()
        if not key:
            parser.error("Live mode requires an API key.")
    store.initialize(args.database)
    url = f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1",args.port),Desk)
    except OSError:
        if not args.open_browser:
            raise
        try:
            with build_opener(ProxyHandler({})).open(url, timeout=2) as response:
                if b"Northline Audio" not in response.read(4096):
                    raise ValueError("Different service")
        except (OSError, ValueError):
            from ctypes import windll
            windll.user32.MessageBoxW(0, f"Another app is using port {args.port}. Close it and try again.",
                                      "Northline Support Desk", 16)
            return
        webbrowser.open(url)
        return
    with server:
        server.key, server.database = key, args.database
        server.session_keys = {}
        if args.open_browser:
            webbrowser.open(f"http://127.0.0.1:{server.server_port}")
        print(f"Northline support desk at http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

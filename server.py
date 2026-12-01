#!/usr/bin/env python3
"""Shadow Mode server. Standard library only.  Usage: python3 server.py [--port 8765] [--db path]"""
import argparse
import json
import mimetypes
import os
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from shadow.engine import Engine, EngineError

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


class NotFound(Exception):
    pass


def api(e, method, path, qs, body):
    m = None
    if method == "GET":
        if path == "/state":
            return e.state()
        if path == "/items":
            return e.list_items(qs.get("status", ["pending"])[0])
        if (m := re.fullmatch(r"/items/(\d+)", path)):
            return e.item_detail(int(m[1]))
        if (m := re.fullmatch(r"/items/(\d+)/template", path)):
            return {"reply": e.template(int(m[1]), qs.get("label", [""])[0])}
        if path == "/report":
            return e.report()
        if path == "/model":
            return e.model_rules()
        if path == "/events":
            return e.events(int(qs.get("limit", ["60"])[0]))
    else:
        if (m := re.fullmatch(r"/items/(\d+)/resolve", path)):
            return e.resolve(int(m[1]), body.get("label"), body.get("reply"))
        if (m := re.fullmatch(r"/items/(\d+)/follow-up", path)):
            return e.set_follow_up(int(m[1]), body.get("follow_up"))
        if (m := re.fullmatch(r"/items/(\d+)/note", path)):
            return e.set_internal_note(int(m[1]), body.get("note"))
        if (m := re.fullmatch(r"/actions/(\d+)/undo", path)):
            return e.undo(int(m[1]))
        if path == "/ingest":
            if body.get("items"):
                ids = [e.ingest(i.get("sender", "unknown@example.com"), i.get("name", "Customer"),
                                i.get("subject", ""), i.get("body", "")) for i in body["items"]]
            else:
                ids = e.ingest_demo(max(1, min(int(body.get("count", 5)), 50)))
            return {"ids": ids}
        if path == "/promote":
            e.promote()
            return e.state()
        if path == "/level":
            e.drop_to(int(body.get("level", 0)))
            return e.state()
        if path == "/demo/human":
            return e.demo_human(int(body.get("count", 5)))
        if path == "/demo/skip-hold":
            e.release_held_now()
            return {"ok": True}
        if path == "/reset":
            e.reset()
            e.seed_demo(25)
            return e.state()
    raise NotFound(path)


def make_handler(engine):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, payload=None, raw=None, ctype="application/json"):
            data = raw if raw is not None else json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _go(self, method):
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}") if (method == "POST" and n) else {}
                    with engine.lock:
                        engine.tick()
                        out = api(engine, method, u.path[4:], parse_qs(u.query), body)
                    self._send(200, out)
                except EngineError as ex:
                    self._send(400, {"error": str(ex)})
                except NotFound:
                    self._send(404, {"error": "not found"})
                except Exception as ex:  # keep the server alive, tell the client
                    traceback.print_exc()
                    self._send(500, {"error": f"server error: {ex}"})
                return
            rel = u.path.lstrip("/") or "index.html"
            full = os.path.normpath(os.path.join(WEB, rel))
            if not full.startswith(WEB) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            with open(full, "rb") as f:
                self._send(200, raw=f.read(), ctype=mimetypes.guess_type(full)[0] or "application/octet-stream")

        def do_GET(self):
            self._go("GET")

        def do_POST(self):
            self._go("POST")

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default=None)
    ap.add_argument("--empty", action="store_true", help="do not seed demo emails on first run")
    args = ap.parse_args()
    engine = Engine(args.db)
    if not args.empty and engine.q1("SELECT COUNT(*) c FROM items")["c"] == 0:
        engine.seed_demo(25)

    def ticker():
        while True:
            time.sleep(2)
            with engine.lock:
                engine.tick()

    threading.Thread(target=ticker, daemon=True).start()
    srv = ThreadingHTTPServer((args.host, args.port), make_handler(engine))
    print(f"Shadow Mode running at http://{args.host}:{args.port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()

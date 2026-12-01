import json
import os
from urllib.parse import parse_qs

from server import api
from shadow.engine import Engine, EngineError


DB_PATH = os.environ.get("SHADOW_DB", "/tmp/shadow.db")
engine = Engine(DB_PATH)
if engine.q1("SELECT COUNT(*) c FROM items")["c"] == 0:
    engine.seed_demo(25)


def app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "")
    query = parse_qs(environ.get("QUERY_STRING", ""))

    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
        body = json.loads(environ["wsgi.input"].read(length) or b"{}") if length else {}
        if not path.startswith("/api/"):
            payload = {"error": "not found"}
            status = "404 Not Found"
        else:
            with engine.lock:
                engine.tick()
                payload = api(engine, method, path[4:], query, body)
            status = "200 OK"
    except EngineError as exc:
        payload = {"error": str(exc)}
        status = "400 Bad Request"
    except Exception as exc:
        payload = {"error": f"server error: {exc}"}
        status = "500 Internal Server Error"

    raw = json.dumps(payload).encode("utf-8")
    start_response(status, [
        ("Content-Type", "application/json"),
        ("Content-Length", str(len(raw))),
        ("Cache-Control", "no-store"),
    ])
    return [raw]

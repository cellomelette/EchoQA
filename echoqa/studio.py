"""Loopback-only test console. No remote scripts, credentials or model calls."""
from __future__ import annotations

import argparse
import json
import sqlite3
import webbrowser
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .cases import ACTIONS, SPEC
from .lab import MUTANTS, benchmark, investigate


class History:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY, time TEXT, fault TEXT, passed INTEGER,
                plan TEXT, result TEXT)""")

    def record(self, fault, plan, result):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO runs(time,fault,passed,plan,result) VALUES(?,?,?,?,?)",
                       (now, fault, result["passed"], json.dumps(plan),
                        json.dumps(result, ensure_ascii=False)))
            db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 200)")

    def recent(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT id,time,fault,passed,plan FROM runs ORDER BY id DESC LIMIT 30")
            return [dict(id=i, time=t, fault=f, passed=bool(p), plan=json.loads(seq))
                    for i, t, f, p, seq in rows]


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, status=200):
        is_html = isinstance(body, bytes)
        payload = body if is_html else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if is_html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self.allowed():
            return self.reply({"error": "只允许本机访问"}, 403)
        if self.path == "/":
            return self.reply(self.server.page)
        if self.path == "/api/meta":
            return self.reply(dict(actions=[dict(key=k, text=a.text, network=a.network, rule=a.rule)
                                            for k, a in ACTIONS.items()],
                                   faults=MUTANTS, spec=SPEC, history=self.server.history.recent(),
                                   benchmark=self.server.matrix))
        self.reply({"error": "路径不存在"}, 404)

    def do_POST(self):
        if not self.allowed():
            return self.reply({"error": "来源不匹配"}, 403)
        if self.path != "/api/run":
            return self.reply({"error": "路径不存在"}, 404)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError("仅接受 4 KiB 以内的 JSON")
            data = json.loads(self.rfile.read(size))
            if (not isinstance(data, dict) or set(data) != {"plan", "fault"}
                    or not isinstance(data["fault"], str)):
                raise ValueError("需要 plan 和 fault")
            result = investigate(data["plan"], data["fault"])
        except (ValueError, RecursionError) as exc:
            return self.reply({"error": str(exc)}, 400)
        try:
            self.server.history.record(data["fault"], data["plan"], result)
        except sqlite3.Error:
            return self.reply({"error": "无法写入本地执行记录"}, 503)
        self.reply(result)


def create_server(port=0, path=Path("artifacts/history.sqlite3")):
    history = History(path)
    matrix = benchmark()
    page = Path(__file__).with_name("studio.html").read_bytes()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.page, server.matrix, server.history = page, matrix, history
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with create_server(args.port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, "  Ctrl+C to exit", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

"""Локальный веб-сервер (только 127.0.0.1, только стандартная библиотека)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import actions, service

INDEX = Path(__file__).parent / "static" / "index.html"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, payload, ctype="application/json; charset=utf-8"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            raise ValueError("слишком большой запрос")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/":
                return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/fleet":
                return self._send(200, service.fleet_overview())
            if u.path == "/api/archived":
                return self._send(200, {"items": service.archived_list()})
            if u.path == "/api/log":
                return self._send(200, {"rows": actions.read_log(int(q.get("limit", ["60"])[0]))})
            self._send(404, {"error": "не найдено"})
        except Exception as e:
            self._send(400, {"error": str(e)})

    def do_POST(self):
        try:
            b = self._body()
            p = urlparse(self.path).path
            if p == "/api/scan":
                return self._send(200, service.scan_pc(b["pc"], bool(b.get("use_ai", True))))
            if p == "/api/apply":
                return self._send(200, service.apply_decisions(b["pc"], b.get("approved", []), bool(b.get("partial", False))))
            if p == "/api/restore":
                return self._send(200, service.restore_item(b["pc"], b["stub"]))
            if p == "/api/reset":
                service.reset_demo()
                return self._send(200, {"ok": True})
            self._send(404, {"error": "не найдено"})
        except Exception as e:
            self._send(400, {"error": str(e)})


def make_server(port=8765):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

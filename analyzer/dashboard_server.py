"""Small stdlib dashboard server for real analyzer output."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .engine import Analyzer
from .repository_loader import RepositoryLoader, user_payload

DASHBOARD_ROOT = Path(__file__).resolve().parent.parent / "dashboard"


def create_server(repository_path: str, host: str = "127.0.0.1", port: int = 8765, no_git: bool = False) -> ThreadingHTTPServer:
    source = RepositoryLoader().load(repository_path)
    try:
        source.__enter__()
        result = Analyzer(with_history=not no_git, with_intelligence=True).analyze_repository(str(source.path))
        payload = user_payload(result, source.source_info)
    except Exception:
        source.close()
        raise

    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            request_path = urlparse(self.path).path
            if request_path == "/api/analysis":
                self._send_json(payload)
                return
            if request_path == "/api/health":
                self._send_json({"status": "ok", "repository": payload["repository"]})
                return
            relative = "index.html" if request_path == "/" else request_path.lstrip("/")
            self._send_static(relative)

        def _send_json(self, value: object) -> None:
            body = json.dumps(value, sort_keys=True).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, relative: str) -> None:
            candidate = (DASHBOARD_ROOT / relative).resolve()
            if DASHBOARD_ROOT not in candidate.parents and candidate != DASHBOARD_ROOT:
                self.send_error(404)
                return
            if not candidate.exists() or not candidate.is_file():
                self.send_error(404)
                return
            content_type = {".html": "text/html", ".css": "text/css", ".js": "application/javascript"}.get(candidate.suffix, "application/octet-stream")
            body = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), DashboardHandler)
    original_server_close = server.server_close

    def close_server() -> None:
        try:
            original_server_close()
        finally:
            source.close()

    server.server_close = close_server  # type: ignore[method-assign]
    return server


def serve_dashboard(repository_path: str, host: str = "127.0.0.1", port: int = 8765, no_git: bool = False) -> None:
    server = create_server(repository_path, host=host, port=port, no_git=no_git)
    print(f"Dashboard: http://{host}:{port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()

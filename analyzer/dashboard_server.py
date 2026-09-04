"""Small stdlib dashboard server for real analyzer output."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .engine import Analyzer
from .repository_loader import RepositoryLoader, user_payload
from .comparison import compare_files, compare_snapshots, create_snapshot
from .investigation import investigate_file

DASHBOARD_ROOT = Path(__file__).resolve().parent.parent / "dashboard"


def create_server(repository_path: str, host: str = "127.0.0.1", port: int = 8765, no_git: bool = False) -> ThreadingHTTPServer:
    source = RepositoryLoader().load(repository_path)
    source.__enter__()
    try:
        source_payload = source.source_info.to_dict()
        result = Analyzer(with_history=not no_git, with_intelligence=True).analyze_repository(
            str(source.path),
            source_type=source.source_info.type,
            source_name=source.source_info.name,
            default_branch=source.source_info.default_branch,
            source=source_payload,
        )
        payload = user_payload(result, source.source_info)
    except Exception:
        source.close()
        raise

    state = {"source": source, "source_payload": source_payload, "result": result, "payload": payload}
    state_lock = threading.RLock()

    class DashboardHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/api/analyze":
                self.send_error(404)
                return
            new_source = None
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 16_384:
                    raise ValueError("Request is too large.")
                raw = self.rfile.read(length)
                body = json.loads(raw.decode("utf-8")) if raw else {}
                repository = str(body.get("repository", "")).strip()
                if not repository:
                    raise ValueError("Enter a local repository path or an HTTPS GitHub repository URL.")
                new_source = RepositoryLoader().load(repository)
                new_source.__enter__()
                source_payload = new_source.source_info.to_dict()
                new_result = Analyzer(with_history=not no_git, with_intelligence=True).analyze_repository(
                    str(new_source.path),
                    source_type=new_source.source_info.type,
                    source_name=new_source.source_info.name,
                    default_branch=new_source.source_info.default_branch,
                    source=source_payload,
                )
                new_payload = user_payload(new_result, new_source.source_info)
                with state_lock:
                    old_source = state["source"]
                    state.update(source=new_source, source_payload=source_payload, result=new_result, payload=new_payload)
                old_source.close()
                self._send_json({"ok": True, "repository_source": source_payload, "repository": new_payload.get("repository")})
            except Exception as exc:
                try:
                    new_source.close()  # type: ignore[has-type]
                except Exception:
                    pass
                self._send_json({"ok": False, "error": str(exc)}, status=400)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            request_path = parsed.path
            query = parse_qs(parsed.query)
            if request_path == "/api/analysis":
                with state_lock:
                    payload = state["payload"]
                self._send_json(payload)
                return
            if request_path == "/api/health":
                with state_lock:
                    payload = state["payload"]
                self._send_json({"status": "ok", "repository": payload["repository"]})
                return
            if request_path == "/api/overview":
                with state_lock:
                    value = state["payload"].get("overview")
                self._send_json(value)
                return
            if request_path == "/api/health-report":
                with state_lock:
                    value = state["payload"].get("health")
                self._send_json(value)
                return
            if request_path == "/api/quality":
                with state_lock:
                    value = state["payload"].get("quality")
                self._send_json(value)
                return
            if request_path == "/api/snapshot":
                with state_lock:
                    value = create_snapshot(state["result"], state["source_payload"]).to_dict()
                self._send_json(value)
                return
            if request_path == "/api/investigate":
                target = _first_query_value(query, "file")
                if not target:
                    self._send_json({"error": "Missing required query parameter: file"}, status=400)
                    return
                with state_lock:
                    investigation = investigate_file(state["result"], target)
                status = 404 if investigation.warnings and "was not found" in investigation.warnings[0] else 200
                self._send_json(investigation.to_dict(), status=status)
                return
            if request_path == "/api/impact":
                target = _first_query_value(query, "file")
                if not target:
                    self._send_json({"error": "Missing required query parameter: file"}, status=400)
                    return
                from .intelligence import impact_analysis
                with state_lock:
                    value = impact_analysis(state["result"], target).to_dict()
                self._send_json(value)
                return
            if request_path == "/api/compare-files":
                file_a = _first_query_value(query, "a")
                file_b = _first_query_value(query, "b")
                if not file_a or not file_b:
                    self._send_json({"error": "Missing required query parameters: a and b"}, status=400)
                    return
                with state_lock:
                    comparison = compare_files(state["result"], file_a, file_b)
                self._send_json(comparison.to_dict(), status=200)
                return
            if request_path == "/api/compare":
                snapshot_path = _first_query_value(query, "snapshot")
                if not snapshot_path:
                    self._send_json({"error": "Missing required query parameter: snapshot"}, status=400)
                    return
                try:
                    with state_lock:
                        repository_root = state["source"].path
                        current_result = state["result"]
                        current_source_payload = state["source_payload"]
                    safe_snapshot = _safe_snapshot_path(snapshot_path, repository_root)
                    previous = json.loads(safe_snapshot.read_text(encoding="utf-8"))
                    if previous.get("schema_version") != "0.8":
                        raise ValueError("Unsupported snapshot schema; expected 0.8.")
                    current = create_snapshot(current_result, current_source_payload).to_dict()
                    self._send_json(compare_snapshots(previous, current).to_dict())
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                except (OSError, json.JSONDecodeError) as exc:
                    self._send_json({"error": f"Could not compare snapshot: {exc}"}, status=400)
                return
            relative = "index.html" if request_path == "/" else request_path.lstrip("/")
            self._send_static(relative)

        def _send_json(self, value: object, status: int = 200) -> None:
            body = json.dumps(value, sort_keys=True).encode("utf-8")
            self.send_response(status)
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
            with state_lock:
                active_source = state["source"]
            active_source.close()

    server.server_close = close_server  # type: ignore[method-assign]
    return server


def serve_dashboard(repository_path: str, host: str = "127.0.0.1", port: int = 8765, no_git: bool = False) -> None:
    server = create_server(repository_path, host=host, port=port, no_git=no_git)
    print(f"Dashboard: http://{host}:{port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()


def _first_query_value(query: dict[str, list[str]], name: str) -> str | None:
    values = query.get(name)
    if not values:
        return None
    return values[0]


def _safe_snapshot_path(value: str, repository_root: Path) -> Path:
    """Resolve a snapshot path without allowing arbitrary filesystem reads."""
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = repository_root / candidate
    resolved = candidate.resolve()
    root = repository_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("Snapshot must be located inside the analyzed repository.")
    if resolved.suffix.lower() != ".json":
        raise ValueError("Snapshot must be a .json file.")
    return resolved

import json
from urllib.request import Request, urlopen

from analyzer.dashboard_server import create_server
from analyzer.repository_loader import RepositoryCloneError, RepositoryLoader


def test_dashboard_serves_real_analysis_json_and_assets(tmp_path):
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    server = create_server(str(tmp_path), port=0, no_git=True)
    server_thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(f"{base}/api/analysis") as response:
            payload = json.loads(response.read())
        with urlopen(f"{base}/") as response:
            html = response.read().decode("utf-8")

        assert payload["repository"] == str(tmp_path.resolve())
        assert payload["repository_source"]["type"] == "local"
        assert payload["intelligence"]["schema_version"] == "0.6"
        assert payload["risk"]["schema_version"] == "0.4"
        assert "AI REPOSITORY INSIGHTS" in html
        assert "app.js" in html
    finally:
        server.shutdown()
        server.server_close()


def test_dashboard_can_switch_repository_from_ui_endpoint(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "app.py").write_text("def first():\n    return 1\n", encoding="utf-8")
    (second / "main.py").write_text("def second():\n    return 2\n", encoding="utf-8")

    server = create_server(str(first), port=0, no_git=True)
    server_thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        request = Request(
            base + "/api/analyze",
            data=json.dumps({"repository": str(second)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            result = json.loads(response.read())
        assert result["ok"] is True
        with urlopen(base + "/api/analysis") as response:
            payload = json.loads(response.read())
        assert payload["repository_source"]["type"] == "local"
        assert payload["repository_source"]["name"] == "second"
        assert any(item["relative_path"] == "main.py" for item in payload["files"])
    finally:
        server.shutdown()
        server.server_close()


def test_dashboard_rejects_invalid_repository_without_replacing_current_state(tmp_path):
    (tmp_path / "app.py").write_text("value = 1\n", encoding="utf-8")
    server = create_server(str(tmp_path), port=0, no_git=True)
    server_thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        request = Request(
            base + "/api/analyze",
            data=json.dumps({"repository": "https://gitlab.com/owner/repository"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(request)
            raise AssertionError("invalid URL should fail")
        except Exception as exc:
            assert "400" in str(exc)
        with urlopen(base + "/api/analysis") as response:
            payload = json.loads(response.read())
        assert payload["repository_source"]["type"] == "local"
    finally:
        server.shutdown()
        server.server_close()


def test_dashboard_reports_github_analysis_failure_without_stale_success(tmp_path, monkeypatch):
    (tmp_path / "app.py").write_text("value = 1\n", encoding="utf-8")
    original_load = RepositoryLoader.load

    def fail_github(self, value):
        if str(value).startswith("https://github.com/"):
            raise RepositoryCloneError("Could not clone GitHub repository: network unavailable")
        return original_load(self, value)

    monkeypatch.setattr(RepositoryLoader, "load", fail_github)
    server = create_server(str(tmp_path), port=0, no_git=True)
    server_thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/analyze",
            data=json.dumps({"repository": "https://github.com/psf/requests"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(request)
            raise AssertionError("GitHub failure should fail")
        except Exception as exc:
            assert "400" in str(exc)
        with urlopen(f"http://127.0.0.1:{server.server_port}/api/analysis") as response:
            payload = json.loads(response.read())
        assert payload["repository_source"]["type"] == "local"
    finally:
        server.shutdown()
        server.server_close()

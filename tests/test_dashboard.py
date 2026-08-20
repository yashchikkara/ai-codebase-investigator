import json
from urllib.request import urlopen

from analyzer.dashboard_server import create_server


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
        assert "Codebase Intelligence" in html
        assert "app.js" in html
    finally:
        server.shutdown()
        server.server_close()

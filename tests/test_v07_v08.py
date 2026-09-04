import json
from urllib.parse import quote
from urllib.request import urlopen

from analyzer.cli import main
from analyzer.comparison import compare_files, compare_snapshots, create_snapshot
from analyzer.engine import Analyzer
from analyzer.investigation import investigate_file


def _repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pkg").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "core.py").write_text(
        "class Core:\n"
        "    def run(self, value):\n"
        "        if value:\n"
        "            return value\n"
        "        return 'x'\n",
        encoding="utf-8",
    )
    (repo / "pkg" / "service.py").write_text(
        "from pkg.core import Core\n\n"
        "def run(value):\n"
        "    return Core().run(value)\n",
        encoding="utf-8",
    )
    (repo / "app.py").write_text(
        "from pkg.service import run\n\n"
        "def main():\n"
        "    return run('ok')\n",
        encoding="utf-8",
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_core.py").write_text("from pkg.core import Core\n", encoding="utf-8")
    return repo


def test_overview_health_quality_and_investigation_are_serializable(tmp_path):
    result = Analyzer(with_history=False, with_intelligence=True).analyze_repository(str(_repo(tmp_path)))

    assert result.overview.schema_version == "0.7"
    assert result.overview.risk_distribution
    assert result.overview.source_files >= 3
    assert result.health.schema_version == "0.7"
    assert result.health.dimensions
    assert result.health.recommendations
    assert result.quality.schema_version == "0.7"
    assert result.quality.recommendations

    investigation = investigate_file(result, "pkg/core.py")
    assert investigation.schema_version == "0.8"
    assert investigation.steps
    assert investigation.recommended_actions
    json.dumps(result.to_dict())
    json.dumps(investigation.to_dict())


def test_compare_files_and_snapshots_detect_regressions(tmp_path):
    result = Analyzer(with_history=False, with_intelligence=True).analyze_repository(str(_repo(tmp_path)))

    file_comparison = compare_files(result, "pkg/core.py", "app.py")
    assert file_comparison.metrics
    json.dumps(file_comparison.to_dict())

    previous = create_snapshot(result, {"type": "local"}).to_dict()
    current = json.loads(json.dumps(previous))
    current["health"]["score"] = max(0, previous["health"]["score"] - 10)
    current["risk"]["repository_risk_score"] = previous["risk"]["repository_risk_score"] + 10
    for file_row in current["files"]:
        if file_row["path"] == "pkg/core.py":
            file_row["complexity"] = file_row["complexity"] + 5
            file_row["risk_score"] = (file_row["risk_score"] or 0) + 20

    current["files"].append({
        "path": "new_module.py",
        "language": "Python",
        "lines_of_code": 2,
        "complexity": 1,
        "dependent_count": 0,
        "dependency_count": 0,
        "git_churn": None,
        "git_recent_churn": None,
        "risk_score": 1,
        "risk_level": "LOW",
        "hotspot_score": 0,
        "hotspot_category": "stable",
    })
    comparison = compare_snapshots(previous, current)
    assert comparison.schema_version == "0.8"
    assert comparison.summary["getting_worse"] is True
    assert comparison.regression_signals
    assert comparison.added_files == ["new_module.py"]
    assert comparison.removed_files == []
    json.dumps(comparison.to_dict())


def test_dashboard_v07_v08_api_endpoints(tmp_path):
    from analyzer.dashboard_server import create_server

    repo = _repo(tmp_path)
    server = create_server(str(repo), port=0, no_git=True)
    thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        for endpoint in ["/api/overview", "/api/health-report", "/api/quality", "/api/snapshot"]:
            with urlopen(base + endpoint) as response:
                payload = json.loads(response.read())
            assert payload

        with urlopen(f"{base}/api/investigate?file={quote('pkg/core.py')}") as response:
            investigation = json.loads(response.read())
        assert investigation["schema_version"] == "0.8"

        with urlopen(f"{base}/api/impact?file={quote('pkg/core.py')}") as response:
            impact = json.loads(response.read())
        assert "pkg/service.py" in impact["direct_dependents"]

        with urlopen(f"{base}/api/compare-files?a={quote('pkg/core.py')}&b={quote('app.py')}") as response:
            comparison = json.loads(response.read())
        assert comparison["metrics"]

        try:
            urlopen(base + "/api/investigate")
            raise AssertionError("missing file parameter should fail")
        except Exception as exc:
            assert "400" in str(exc)

        try:
            urlopen(base + "/api/impact")
            raise AssertionError("missing file parameter should fail")
        except Exception as exc:
            assert "400" in str(exc)
    finally:
        server.shutdown()
        server.server_close()


def test_cli_snapshot_and_v07_views(tmp_path, capsys):
    repo = _repo(tmp_path)
    snapshot_path = tmp_path / "snapshot.json"

    assert main([str(repo), "--no-git", "--snapshot-output", str(snapshot_path), "--overview"]) == 0
    overview = json.loads(capsys.readouterr().out)
    assert overview["schema_version"] == "0.7"
    assert snapshot_path.exists()

    assert main([str(repo), "--no-git", "--compare-snapshot", str(snapshot_path)]) == 0
    comparison = json.loads(capsys.readouterr().out)
    assert comparison["schema_version"] == "0.8"

    assert main([str(repo), "--no-git", "--investigate", "pkg/core.py"]) == 0
    investigation = json.loads(capsys.readouterr().out)
    assert investigation["schema_version"] == "0.8"


def test_github_snapshot_does_not_expose_clone_path(tmp_path):
    result = Analyzer(with_history=False, with_intelligence=True).analyze_repository(str(_repo(tmp_path)))
    snapshot = create_snapshot(
        result,
        {
            "type": "github",
            "owner": "example",
            "name": "sample",
            "url": "https://github.com/example/sample",
            "default_branch": "main",
        },
    ).to_dict()
    assert snapshot["repository"] == "sample"
    assert str(tmp_path) not in json.dumps(snapshot)

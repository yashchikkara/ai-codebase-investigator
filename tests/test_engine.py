from analyzer.engine import Analyzer


def test_cli_aware_engine_and_metrics(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "mod.py").write_text(
        "import os\n\n\ndef hello(name):\n    if name:\n        return name\n    return 'x'\n\n\nclass Worker:\n    def run(self):\n        return hello('ok')\n",
        encoding="utf-8",
    )

    result = Analyzer().analyze_repository(str(repo_dir))

    assert result.total_functions == 2
    assert result.total_classes == 1
    assert result.total_imports >= 1
    assert result.files[0].language == "Python"
    assert result.metrics

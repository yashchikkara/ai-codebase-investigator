import json

from analyzer.repository import Repository
from analyzer.engine import Analyzer


def test_repository_metadata_detects_repo(tmp_path):
    repo_dir = tmp_path / "sample_repo"
    repo_dir.mkdir()
    (repo_dir / ".git").mkdir()
    (repo_dir / "src").mkdir()
    (repo_dir / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")

    repository = Repository(str(repo_dir))
    metadata = repository.metadata()

    assert metadata.path == str(repo_dir.resolve())
    assert metadata.is_git_repo is True
    assert metadata.git_root == str(repo_dir.resolve())
    assert metadata.name == "sample_repo"


def test_engine_end_to_end(tmp_path):
    repo_dir = tmp_path / "demo_repo"
    repo_dir.mkdir()
    (repo_dir / ".git").mkdir()
    (repo_dir / "pkg").mkdir()
    (repo_dir / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "pkg" / "core.py").write_text(
        "import os\n\nclass Core:\n    def run(self):\n        return 1\n",
        encoding="utf-8",
    )
    (repo_dir / "pkg" / "main.py").write_text(
        "from pkg.core import Core\n\n\ndef main():\n    return Core().run()\n",
        encoding="utf-8",
    )

    result = Analyzer().analyze_repository(str(repo_dir))

    assert result.metadata.is_git_repo is True
    assert result.file_count >= 2
    assert result.total_symbols >= 3
    assert result.total_functions >= 2
    assert result.total_classes >= 1
    assert result.graph.node_count >= 2
    assert result.graph.edge_count >= 1


def test_analysis_result_json_serializable(tmp_path):
    repo_dir = tmp_path / "json_repo"
    repo_dir.mkdir()
    (repo_dir / "module.py").write_text("def greet(name):\n    return name\n", encoding="utf-8")

    result = Analyzer().analyze_repository(str(repo_dir))
    payload = result.to_dict()
    json.dumps(payload)

    assert isinstance(payload["files"], list)

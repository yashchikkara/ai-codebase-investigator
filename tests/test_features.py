import json

from analyzer.engine import Analyzer
from analyzer.features import extract_features


def test_analyzer_extracts_repository_file_and_symbol_features(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "pkg").mkdir()
    (repo_dir / "tests").mkdir()
    (repo_dir / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "pkg" / "core.py").write_text(
        "import os\n\n"
        "class Core:\n"
        "    def run(self, value):\n"
        "        if value:\n"
        "            return value\n"
        "        return 'x'\n",
        encoding="utf-8",
    )
    (repo_dir / "pkg" / "main.py").write_text(
        "from pkg.core import Core\n"
        "import requests\n\n"
        "def main():\n"
        "    return Core().run('ok')\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_core.py").write_text(
        "from pkg.core import Core\n\n"
        "def test_run():\n"
        "    assert Core().run('ok') == 'ok'\n",
        encoding="utf-8",
    )
    (repo_dir / "pyproject.toml").write_text("[tool.demo]\n", encoding="utf-8")

    result = Analyzer().analyze_repository(str(repo_dir))
    features = result.features

    assert features is not None
    assert features.schema_version == "0.3"
    assert features.repository.total_files == result.file_count
    assert features.repository.total_source_files == result.metadata.source_files_count
    assert features.repository.total_lines_of_code > 0
    assert features.repository.total_functions == result.total_functions
    assert features.repository.internal_dependency_count >= 2
    assert features.repository.external_dependency_count >= 2
    assert features.repository.language_distribution["Python"] >= 4
    assert features.repository.git_history_available is False
    assert features.repository.git_commit_count is None

    core = next(item for item in features.files if item.relative_path == "pkg/core.py")
    main = next(item for item in features.files if item.relative_path == "pkg/main.py")
    test_file = next(item for item in features.files if item.relative_path == "tests/test_core.py")
    config_file = next(item for item in features.files if item.relative_path == "pyproject.toml")

    assert core.lines_of_code > 0
    assert core.function_count == 1
    assert core.class_count == 1
    assert core.max_nesting_depth >= 1
    assert core.dependent_count >= 2
    assert core.graph_in_degree >= 2
    assert core.symbol_density > 0
    assert core.complexity_per_function > 0

    assert main.dependency_count >= 2
    assert main.graph_out_degree >= 1
    assert main.is_entry_point is True
    assert main.git_change_count is None

    assert test_file.is_test_file is True
    assert config_file.is_configuration_file is True
    assert config_file.file_type == "configuration"

    run_symbol = next(item for item in features.symbols if item.name == "run")
    assert run_symbol.kind == "method"
    assert run_symbol.source_file == "pkg/core.py"
    assert run_symbol.lines_of_code is not None
    assert run_symbol.cyclomatic_complexity >= 2
    assert run_symbol.nesting_depth >= 1
    assert run_symbol.caller_count is None

    json.dumps(result.to_dict())


def test_extract_features_can_run_on_existing_analysis_result(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    result = Analyzer().analyze_repository(str(repo_dir))
    features = extract_features(result)

    assert features.repository.total_files == 1
    assert len(features.files) == 1
    assert features.files[0].relative_path == "app.py"
    assert features.files[0].is_entry_point is True

from analyzer.dependency import extract_dependencies
from analyzer.parser import parse_file


def test_dependency_extraction_resolves_internal_imports(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "pkg").mkdir()
    (repo_dir / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "pkg" / "core.py").write_text("class Core:\n    pass\n", encoding="utf-8")
    (repo_dir / "pkg" / "main.py").write_text("from pkg.core import Core\nimport requests\n", encoding="utf-8")

    parse_result = parse_file(str(repo_dir / "pkg" / "main.py"))
    dependencies = extract_dependencies(str(repo_dir / "pkg" / "main.py"), parse_result, repo_dir)

    internal = [dep for dep in dependencies if dep.is_internal]
    external = [dep for dep in dependencies if dep.is_external]

    assert any(dep.target.endswith("pkg/core.py") for dep in internal)
    assert any(dep.name == "requests" for dep in external)

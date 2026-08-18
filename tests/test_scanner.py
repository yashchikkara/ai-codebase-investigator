from analyzer.file_scanner import FileScanner


def test_scanner_ignores_generated_directories_and_detects_binary(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "src").mkdir()
    (repo_dir / ".venv").mkdir()
    (repo_dir / "node_modules").mkdir()
    (repo_dir / "dist").mkdir()
    (repo_dir / "src" / "alpha.py").write_text("print('alpha')\n", encoding="utf-8")
    (repo_dir / "src" / "notes.txt").write_text("plain text\n", encoding="utf-8")
    (repo_dir / "src" / "data.bin").write_bytes(b"\x00\x01\x02\x03\x04")
    (repo_dir / ".venv" / "ignored.py").write_text("x=1\n", encoding="utf-8")

    files = FileScanner().scan_repository(str(repo_dir))
    paths = {item.relative_path for item in files}

    assert "src/alpha.py" in paths
    assert "src/notes.txt" in paths
    assert "src/data.bin" not in paths
    assert ".venv/ignored.py" not in paths
    assert "node_modules" not in "".join(paths)

    alpha = next(item for item in files if item.relative_path == "src/alpha.py")
    assert alpha.language == "Python"
    assert alpha.is_binary is False

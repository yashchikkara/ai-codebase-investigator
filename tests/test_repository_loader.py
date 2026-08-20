from pathlib import Path

import pytest
from git import GitCommandError, Repo

from analyzer.repository_loader import (
    GitHubRepositorySource,
    InvalidRepositoryUrlError,
    LocalRepositorySource,
    RepositoryCloneError,
    RepositoryLoader,
    is_github_url,
    validate_github_url,
)
from analyzer.engine import Analyzer
from analyzer.repository_loader import user_payload
from analyzer.cli import main


def test_local_path_detection(tmp_path):
    source = RepositoryLoader().load(str(tmp_path))

    assert isinstance(source, LocalRepositorySource)
    assert source.path == tmp_path.resolve()
    assert source.source_info.to_dict()["type"] == "local"


def test_github_url_validation_and_normalization():
    normalized, owner, name = validate_github_url("https://github.com/owner/repository.git/")

    assert normalized == "https://github.com/owner/repository.git"
    assert owner == "owner"
    assert name == "repository"
    assert is_github_url("https://github.com/owner/repository") is True


def test_invalid_and_non_github_urls_are_rejected():
    for value in [
        "http://github.com/owner/repository",
        "https://gitlab.com/owner/repository",
        "https://github.com/owner",
        "https://github.com/owner/repository/issues",
        "https://user:token@github.com/owner/repository",
        "https://github.com/owner/repository?token=secret",
    ]:
        with pytest.raises(InvalidRepositoryUrlError):
            validate_github_url(value)

    with pytest.raises(InvalidRepositoryUrlError):
        RepositoryLoader().load("https://gitlab.com/owner/repository")


def test_github_source_clones_to_temporary_directory_and_cleans_up(tmp_path, monkeypatch):
    clone_root = tmp_path / "clone-source"
    clone_root.mkdir()
    (clone_root / "app.py").write_text("value = 1\n", encoding="utf-8")
    source_repo = Repo.init(clone_root)
    source_repo.index.add(["app.py"])
    source_repo.index.commit("initial")
    captured = {}
    original_clone = Repo.clone_from

    def clone_from(url, to_path, *args, **kwargs):
        captured["url"] = url
        captured["path"] = Path(to_path)
        return original_clone(str(clone_root), to_path, *args, **kwargs)

    monkeypatch.setattr(Repo, "clone_from", clone_from)
    source = GitHubRepositorySource("https://github.com/owner/repository/")
    with source as opened:
        temporary_path = opened.path
        assert temporary_path.exists()
        assert (temporary_path / "app.py").exists()
        assert opened.source_info.type == "github"
        assert opened.source_info.url == "https://github.com/owner/repository.git"
        assert "path" not in opened.source_info.to_dict()
    assert not temporary_path.exists()
    assert captured["url"] == "https://github.com/owner/repository.git"


def test_clone_failure_is_human_readable(monkeypatch):
    def fail(*args, **kwargs):
        raise GitCommandError("clone", 128, stderr="repository not found")

    monkeypatch.setattr(Repo, "clone_from", fail)
    with pytest.raises(RepositoryCloneError, match="Could not clone GitHub repository"):
        with GitHubRepositorySource("https://github.com/owner/missing"):
            pass


def test_github_user_payload_hides_temporary_clone_path(tmp_path, monkeypatch):
    clone_root = tmp_path / "source"
    clone_root.mkdir()
    (clone_root / "app.py").write_text("value = 1\n", encoding="utf-8")
    repo = Repo.init(clone_root)
    repo.index.add(["app.py"])
    repo.index.commit("initial")
    original_clone = Repo.clone_from

    def clone_from(url, to_path, *args, **kwargs):
        return original_clone(str(clone_root), to_path, *args, **kwargs)

    monkeypatch.setattr(Repo, "clone_from", clone_from)
    with GitHubRepositorySource("https://github.com/owner/repository") as source:
        result = Analyzer(with_history=False).analyze_repository(str(source.path))
        payload = user_payload(result, source.source_info)

        assert payload["repository"] == "https://github.com/owner/repository.git"
        assert payload["repository_source"]["type"] == "github"
        assert "path" not in payload["repository_source"]
        assert all(str(source.path) not in str(value) for value in payload.values())


def test_local_cli_analysis_remains_compatible(tmp_path, capsys):
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    exit_code = main([str(tmp_path), "--no-git"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Repository:" in output
    assert "Files: 1" in output

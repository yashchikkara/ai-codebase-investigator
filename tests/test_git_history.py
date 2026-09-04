import json
from pathlib import Path

from git import Actor, Repo

from analyzer.engine import Analyzer
from analyzer.git_history import GitHistoryAnalyzer


def _commit(repo: Repo, path: str, content: str, name: str, email: str) -> None:
    file_path = Path(repo.working_tree_dir) / path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    repo.index.add([path])
    actor = Actor(name, email)
    repo.index.commit(f"Update {path}", author=actor, committer=actor)


def test_git_detection_and_non_git_handling(tmp_path):
    plain_repo = tmp_path / "plain"
    plain_repo.mkdir()
    (plain_repo / "app.py").write_text("value = 1\n", encoding="utf-8")

    result = GitHistoryAnalyzer().analyze(str(plain_repo), ["app.py"])

    assert result.available is False
    assert result.files == {}


def test_empty_git_repository_is_available_without_file_history(tmp_path):
    repo_dir = tmp_path / "empty"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text("value = 1\n", encoding="utf-8")
    Repo.init(repo_dir)

    result = GitHistoryAnalyzer().analyze(str(repo_dir), ["app.py"])

    assert result.available is True
    assert result.files["app.py"].commit_count == 0
    assert result.contributor_count == 0


def test_git_history_collects_commits_authors_churn_and_dates(tmp_path):
    repo_dir = tmp_path / "history"
    repo_dir.mkdir()
    repo = Repo.init(repo_dir)

    _commit(repo, "app.py", "one\ntwo\n", "Alice", "alice@example.com")
    _commit(repo, "app.py", "one\nthree\nfour\n", "Bob", "bob@example.com")

    result = GitHistoryAnalyzer().analyze(str(repo_dir), ["app.py"], recent_days=90)
    history = result.files["app.py"]

    assert result.available is True
    assert history.commit_count == 2
    assert history.recent_commit_count == 2
    assert history.author_count == 2
    assert history.lines_added >= 3
    assert history.lines_deleted >= 1
    assert history.churn == history.lines_added + history.lines_deleted
    assert history.recent_churn == history.churn
    assert history.last_modified is not None
    assert history.first_commit is not None
    assert history.file_age_days is not None
    assert history.days_since_last_change is not None
    assert result.contributor_count == 2


def test_git_history_integrates_into_features_and_json(tmp_path):
    repo_dir = tmp_path / "integrated"
    repo_dir.mkdir()
    repo = Repo.init(repo_dir)
    _commit(repo, "src/app.py", "def main():\n    return 1\n", "Alice", "alice@example.com")

    result = Analyzer().analyze_repository(str(repo_dir))
    feature = next(item for item in result.features.files if item.relative_path == "src/app.py")

    assert result.git_history is not None
    assert result.git_history.available is True
    assert feature.git_history_available is True
    assert feature.git_commit_count == 1
    assert feature.git_lines_added >= 2
    assert feature.git_churn >= 2
    assert feature.git_last_modified is not None
    assert result.features.repository.git_history_available is True
    assert result.features.repository.git_commit_count == 1
    json.dumps(result.to_dict())


def test_no_git_keeps_history_features_unavailable(tmp_path):
    repo_dir = tmp_path / "no_git"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text("value = 1\n", encoding="utf-8")

    result = Analyzer(with_history=False).analyze_repository(str(repo_dir))
    feature = result.features.files[0]

    assert result.git_history is None
    assert feature.git_history_available is False
    assert feature.git_commit_count is None
    assert result.features.repository.git_history_available is False
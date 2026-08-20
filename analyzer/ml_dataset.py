"""Leakage-aware dataset construction for the V0.5 ML baseline."""

from __future__ import annotations

import ast
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from git import GitError, Repo

from .models import FileFeatureVector, FeatureSet, MLDataset, MLDatasetRow

DATASET_SCHEMA_VERSION = "0.5"
LABEL_DEFINITION = "1 when the file is touched by a later commit within the label window; otherwise 0"
FEATURE_NAMES = [
    "lines_of_code",
    "blank_lines",
    "comment_lines",
    "function_count",
    "class_count",
    "import_count",
    "cyclomatic_complexity",
    "max_nesting_depth",
    "dependency_count",
    "dependent_count",
    "degree_centrality",
    "betweenness_centrality",
    "git_commit_count",
    "git_recent_commit_count",
    "git_author_count",
    "git_lines_added",
    "git_lines_deleted",
    "git_churn",
    "git_recent_churn",
    "git_file_age_days",
    "git_days_since_last_change",
    "git_change_frequency",
]


def dataset_from_features(
    features: FeatureSet,
    observation_timestamp: Optional[str] = None,
) -> MLDataset:
    """Convert the current feature vectors into deterministic unlabeled rows.

    These rows are suitable for prediction, but are deliberately not treated
    as supervised training data because they have no future label window.
    """
    timestamp = observation_timestamp or datetime.now(timezone.utc).isoformat()
    rows = [
        MLDatasetRow(
            repository=features.repository.repository,
            relative_path=file_feature.relative_path,
            observation_timestamp=timestamp,
            features=file_feature_to_dict(file_feature),
            label=None,
            label_definition="unlabeled current observation",
        )
        for file_feature in sorted(features.files, key=lambda item: item.relative_path)
    ]
    return MLDataset(
        schema_version=DATASET_SCHEMA_VERSION,
        feature_names=list(FEATURE_NAMES),
        rows=rows,
        available=bool(rows),
        message=None if rows else "No files are available for prediction.",
    )


def build_historical_dataset(
    repository_path: str,
    observation_window_days: int = 90,
    label_window_days: int = 90,
    minimum_rows: int = 4,
) -> MLDataset:
    """Build temporal snapshots from Git without executing repository code.

    Each row observes the parent snapshot immediately before a commit. Static
    features come from that parent blob, historical features count only commits
    at or before the observation timestamp, and the label looks strictly ahead
    from that timestamp for ``label_window_days``. No future commit contributes
    to the row's features.
    """
    if observation_window_days < 0 or label_window_days <= 0:
        raise ValueError("observation_window_days must be non-negative and label_window_days must be positive")

    try:
        repo = Repo(repository_path, search_parent_directories=False)
    except (GitError, OSError, ValueError) as exc:
        return _unavailable_dataset(f"Git history is unavailable: {exc}", observation_window_days, label_window_days)

    try:
        if not repo.head.is_valid():
            return _unavailable_dataset(
                "At least two commits are required to create a future-observation label window.",
                observation_window_days,
                label_window_days,
            )
        commits = sorted(repo.iter_commits(), key=lambda commit: commit.committed_datetime)
    except (GitError, OSError, ValueError) as exc:
        return _unavailable_dataset(
            f"Git history could not be enumerated: {exc}",
            observation_window_days,
            label_window_days,
        )
    if len(commits) < 2:
        return _unavailable_dataset(
            "At least two commits are required to create a future-observation label window.",
            observation_window_days,
            label_window_days,
        )

    rows: List[MLDatasetRow] = []
    for commit in commits:
        if not commit.parents:
            continue
        observation_time = _as_utc(commit.committed_datetime)
        label_cutoff = observation_time + timedelta(days=label_window_days)
        parent = commit.parents[0]
        changed_paths = sorted(commit.stats.files)
        for relative_path in changed_paths:
            content = _read_blob(parent, relative_path)
            if content is None:
                continue
            features = _snapshot_features(repo, relative_path, content, observation_time, commit.hexsha)
            future_touched = any(
                future_date > observation_time
                and future_date <= label_cutoff
                and relative_path in future_commit.stats.files
                for future_commit, future_date in ((item, _as_utc(item.committed_datetime)) for item in commits)
            )
            rows.append(
                MLDatasetRow(
                    repository=str(repo.working_tree_dir or repository_path),
                    relative_path=relative_path.replace("\\", "/"),
                    observation_timestamp=observation_time.isoformat(),
                    features=features,
                    label=int(future_touched),
                    label_definition=LABEL_DEFINITION,
                )
            )

    rows.sort(key=lambda row: (row.observation_timestamp, row.relative_path))
    labels = {row.label for row in rows}
    if len(rows) < minimum_rows:
        return _unavailable_dataset(
            f"Only {len(rows)} labeled snapshots were found; at least {minimum_rows} are required.",
            observation_window_days,
            label_window_days,
            rows,
        )
    if labels != {0, 1}:
        return _unavailable_dataset(
            "Historical snapshots do not contain both future-change classes; more varied history is required.",
            observation_window_days,
            label_window_days,
            rows,
        )

    return MLDataset(
        schema_version=DATASET_SCHEMA_VERSION,
        feature_names=list(FEATURE_NAMES),
        rows=rows,
        available=True,
        observation_window_days=observation_window_days,
        label_window_days=label_window_days,
    )


def file_feature_to_dict(file_feature: FileFeatureVector) -> Dict[str, float]:
    """Select only stable numeric fields that exist in FileFeatureVector."""
    return {
        name: float(getattr(file_feature, name))
        for name in FEATURE_NAMES
        if _numeric_value(getattr(file_feature, name, None)) is not None
    }


def split_dataset(
    dataset: MLDataset,
    test_fraction: float = 0.25,
) -> Tuple[List[MLDatasetRow], List[MLDatasetRow], Optional[str]]:
    """Split by file groups, keeping a file out of either side of the split.

    Groups are assigned deterministically by sorted path. This is conservative:
    with fewer than two file groups, the split is unavailable instead of
    mixing historical rows from the same file across train and test.
    """
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1")
    rows = [row for row in dataset.rows if row.label is not None]
    groups = sorted({row.relative_path for row in rows})
    if len(groups) < 2:
        return [], [], "At least two distinct files are required for a leakage-safe split."

    test_count = max(1, int(round(len(groups) * test_fraction)))
    test_paths = set(groups[-test_count:])
    train = [row for row in rows if row.relative_path not in test_paths]
    test = [row for row in rows if row.relative_path in test_paths]
    if not train or not test:
        return [], [], "The requested split does not leave both train and test rows."
    return train, test, None


def _snapshot_features(
    repo: Repo,
    relative_path: str,
    content: str,
    observation: datetime,
    excluded_commit: str,
) -> Dict[str, float]:
    lines = content.splitlines()
    blank_lines = sum(not line.strip() for line in lines)
    comment_lines = sum(line.strip().startswith("#") for line in lines)
    loc = sum(bool(line.strip()) and not line.strip().startswith("#") for line in lines)
    function_count = 0
    class_count = 0
    import_count = 0
    complexity = 1
    nesting = 0
    if Path(relative_path).suffix.lower() == ".py":
        try:
            tree = ast.parse(content, filename=relative_path)
            function_nodes = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
            class_count = sum(isinstance(node, ast.ClassDef) for node in ast.walk(tree))
            function_count = len(function_nodes)
            import_count = sum(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree))
            complexity = max((_function_complexity(node) for node in function_nodes), default=1)
            nesting = max((_nesting_depth(node) for node in function_nodes), default=0)
        except SyntaxError:
            pass
    elif Path(relative_path).suffix.lower() in {".js", ".ts", ".java", ".go", ".rs", ".c", ".cpp", ".cs"}:
        function_count = len(re.findall(r"\b(?:function|def|fn)\s+[A-Za-z_]\w*\s*\(", content))
        class_count = len(re.findall(r"\b(?:class|struct)\s+[A-Za-z_]\w*", content))
        import_count = len(re.findall(r"^\s*(?:import|include)\b", content, flags=re.MULTILINE))

    history = _history_before(repo, relative_path, observation, excluded_commit)
    return {
        "lines_of_code": float(loc),
        "blank_lines": float(blank_lines),
        "comment_lines": float(comment_lines),
        "function_count": float(function_count),
        "class_count": float(class_count),
        "import_count": float(import_count),
        "cyclomatic_complexity": float(complexity),
        "max_nesting_depth": float(nesting),
        "dependency_count": 0.0,
        "dependent_count": 0.0,
        "degree_centrality": 0.0,
        "betweenness_centrality": 0.0,
        **history,
    }


def _history_before(repo: Repo, relative_path: str, observation: datetime, excluded_commit: str) -> Dict[str, float]:
    commits = [
        commit
        for commit in repo.iter_commits(paths=relative_path)
        if commit.hexsha != excluded_commit and _as_utc(commit.committed_datetime) < observation
    ]
    authors = {commit.author.email or commit.author.name for commit in commits}
    lines_added = 0
    lines_deleted = 0
    for commit in commits:
        stats = commit.stats.files.get(relative_path, {})
        lines_added += int(stats.get("insertions", 0))
        lines_deleted += int(stats.get("deletions", 0))
    commit_dates = [_as_utc(commit.committed_datetime) for commit in commits]
    first = min(commit_dates) if commit_dates else None
    last = max(commit_dates) if commit_dates else None
    age_days = max(0, (observation - first).days) if first else 0
    return {
        "git_commit_count": float(len(commits)),
        "git_recent_commit_count": float(sum(date >= observation - timedelta(days=90) for date in commit_dates)),
        "git_author_count": float(len(authors)),
        "git_lines_added": float(lines_added),
        "git_lines_deleted": float(lines_deleted),
        "git_churn": float(lines_added + lines_deleted),
        "git_recent_churn": 0.0,
        "git_file_age_days": float(age_days),
        "git_days_since_last_change": float(max(0, (observation - last).days)) if last else 0.0,
        "git_change_frequency": float(len(commits) / max(age_days / 365.0, 1.0)),
    }


def _read_blob(commit, relative_path: str) -> Optional[str]:
    try:
        return _blob_text(commit.tree / relative_path)
    except (KeyError, TypeError, ValueError):
        return None


def _blob_text(blob) -> Optional[str]:
    try:
        return blob.data_stream.read().decode("utf-8", errors="replace")
    except (OSError, AttributeError, ValueError):
        return None


def _as_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _function_complexity(node: ast.AST) -> int:
    return 1 + sum(isinstance(child, (ast.If, ast.For, ast.While, ast.Try, ast.BoolOp, ast.comprehension)) for child in ast.walk(node))


def _nesting_depth(node: ast.AST) -> int:
    nested = (ast.If, ast.For, ast.While, ast.Try, ast.With)
    def visit(child: ast.AST, depth: int) -> int:
        next_depth = depth + int(isinstance(child, nested))
        return max([next_depth] + [visit(item, next_depth) for item in ast.iter_child_nodes(child)])
    return max([visit(child, 0) for child in ast.iter_child_nodes(node)] or [0])


def _numeric_value(value: object) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _unavailable_dataset(message: str, observation_days: int, label_days: int, rows: Optional[List[MLDatasetRow]] = None) -> MLDataset:
    return MLDataset(
        schema_version=DATASET_SCHEMA_VERSION,
        feature_names=list(FEATURE_NAMES),
        rows=rows or [],
        available=False,
        message=message,
        observation_window_days=observation_days,
        label_window_days=label_days,
    )

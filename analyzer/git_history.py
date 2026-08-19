from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Set

from git import GitError, InvalidGitRepositoryError, NoSuchPathError, Repo

from .models import GitFileHistory, GitHistoryResult


DEFAULT_RECENT_DAYS = 90
MAX_SCORE = 100.0


class GitHistoryAnalyzer:
    """Inspect Git metadata without importing or executing repository code."""

    def analyze(self, repository_path: str, relative_paths: List[str], recent_days: int = DEFAULT_RECENT_DAYS) -> GitHistoryResult:
        if recent_days < 0:
            raise ValueError("recent_days must be non-negative")

        try:
            repo = Repo(repository_path, search_parent_directories=True)
        except (GitError, InvalidGitRepositoryError, NoSuchPathError, OSError, ValueError) as exc:
            return GitHistoryResult(False, recent_days, warnings=[f"Git history unavailable: {exc}"])

        cutoff = datetime.now(timezone.utc) - timedelta(days=recent_days)
        histories: Dict[str, GitFileHistory] = {}
        warnings: List[str] = []
        authors: Set[str] = set()
        for relative_path in sorted(relative_paths):
            try:
                history = self._file_history(repo, relative_path, cutoff)
                histories[relative_path] = history
                authors.update(history.authors)
            except Exception as exc:  # Git metadata may be incomplete or malformed.
                warnings.append(f"Git history unavailable for {relative_path}: {exc}")

        for history in histories.values():
            history.authors = []
        return GitHistoryResult(True, recent_days, histories, warnings, len(authors))

    def _file_history(self, repo: Repo, relative_path: str, cutoff: datetime) -> GitFileHistory:
        if not repo.head.is_valid():
            return GitFileHistory()

        output = repo.git.log(
            "--follow",
            "-M",
            "--numstat",
            "--format=COMMIT%x09%H%x09%aI%x09%aE",
            "--",
            relative_path.replace("\\", "/"),
        )
        commits: List[tuple[datetime, str]] = []
        lines_added = 0
        lines_deleted = 0
        recent_churn = 0
        rename_history = False
        current_date: Optional[datetime] = None

        for line in output.splitlines():
            if line.startswith("COMMIT\t"):
                _, _, date_text, author = line.split("\t", 3)
                current_date = _parse_date(date_text)
                commits.append((current_date, author))
                continue
            if current_date is None:
                continue
            fields = line.split("\t")
            if len(fields) >= 3 and fields[0].isdigit() and fields[1].isdigit():
                added, deleted = int(fields[0]), int(fields[1])
                lines_added += added
                lines_deleted += deleted
                if current_date >= cutoff:
                    recent_churn += added + deleted

        if not commits:
            return GitFileHistory()

        dates = [date for date, _ in commits]
        latest = max(dates)
        first = min(dates)
        now = datetime.now(timezone.utc)
        age_days = max(0, (now - first).days)
        since_change = max(0, (now - latest).days)
        recent_count = sum(date >= cutoff for date in dates)
        history = GitFileHistory(
            commit_count=len(commits),
            recent_commit_count=recent_count,
            lines_added=lines_added,
            lines_deleted=lines_deleted,
            churn=lines_added + lines_deleted,
            author_count=len({author for _, author in commits}),
            last_modified=latest.isoformat(),
            first_commit=first.isoformat(),
            file_age_days=age_days,
            days_since_last_change=since_change,
            change_frequency=round(len(commits) / max(age_days / 365.0, 1.0), 6),
            recent_churn=recent_churn,
            rename_history=rename_history,
            authors=sorted({author for _, author in commits}),
        )
        history.historical_hotspot_score = _hotspot_score(history)
        return history


def _parse_date(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def _hotspot_score(history: GitFileHistory) -> float:
    """Score 0-100: frequency 15%, churn 20%, recent churn 25%, authors 15%, recency 15%, age 10%."""
    frequency = min(history.change_frequency / 12.0, 1.0)
    churn = min(history.churn / 500.0, 1.0)
    recent = min(history.recent_churn / 250.0, 1.0)
    authors = min(history.author_count / 5.0, 1.0)
    recency = 1.0 / (1.0 + (history.days_since_last_change or 0) / 90.0)
    age = min((history.file_age_days or 0) / 365.0, 1.0)
    score = 100.0 * (0.15 * frequency + 0.20 * churn + 0.25 * recent + 0.15 * authors + 0.15 * recency + 0.10 * age)
    return round(min(MAX_SCORE, max(0.0, score)), 4)
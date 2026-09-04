"""Repository input sources for local paths and validated GitHub URLs."""

from __future__ import annotations

import re
import shutil
import tempfile
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from git import GitCommandError, InvalidGitRepositoryError, Repo


class RepositorySourceError(Exception):
    """Base error for repository source loading failures."""


class InvalidRepositoryUrlError(RepositorySourceError):
    """Raised when a repository URL is not an allowed GitHub HTTPS URL."""


class RepositoryCloneError(RepositorySourceError):
    """Raised when a GitHub repository cannot be cloned."""


@dataclass(frozen=True)
class RepositorySourceInfo:
    type: str
    path: Optional[str] = None
    url: Optional[str] = None
    owner: Optional[str] = None
    name: Optional[str] = None
    default_branch: Optional[str] = None

    def to_dict(self) -> dict[str, Optional[str]]:
        values = {
            key: value
            for key, value in {
                "type": self.type,
                "path": self.path,
                "url": self.url,
                "owner": self.owner,
                "name": self.name,
                "default_branch": self.default_branch,
            }.items()
            if value is not None
        }
        if self.type == "github":
            values.pop("path", None)
        return values


class RepositorySource(AbstractContextManager["RepositorySource"]):
    """Context-managed source that resolves to a local analysis directory."""

    source_info: RepositorySourceInfo
    path: Path

    def __enter__(self) -> "RepositorySource":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def close(self) -> None:
        return None


class LocalRepositorySource(RepositorySource):
    def __init__(self, path: str) -> None:
        resolved = Path(path).expanduser().resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Repository path does not exist: {path}")
        if not resolved.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {path}")
        self.path = resolved
        self.source_info = RepositorySourceInfo(type="local", path=str(resolved), name=resolved.name)


class GitHubRepositorySource(RepositorySource):
    def __init__(self, url: str) -> None:
        self.url, self.owner, self.name = validate_github_url(url)
        self.path = Path()
        self._temporary_directory: Optional[tempfile.TemporaryDirectory[str]] = None
        self.source_info = RepositorySourceInfo(type="github", url=self.url, owner=self.owner, name=self.name)

    def __enter__(self) -> "GitHubRepositorySource":
        self._temporary_directory = tempfile.TemporaryDirectory(prefix="aci-github-")
        clone_path = Path(self._temporary_directory.name) / self.name
        try:
            repo = Repo.clone_from(self.url, clone_path)
        except (GitCommandError, OSError, ValueError) as exc:
            self.close()
            raise RepositoryCloneError(
                f"Could not clone GitHub repository. Repository: {self.url}. Reason: repository not found or access denied. Details: {exc}"
            ) from exc
        self.path = clone_path.resolve()
        default_branch = _default_branch(repo)
        self.source_info = RepositorySourceInfo(
            type="github",
            path=str(self.path),
            url=self.url,
            owner=self.owner,
            name=self.name,
            default_branch=default_branch,
        )
        return self

    def close(self) -> None:
        if self._temporary_directory is not None:
            self._temporary_directory.cleanup()
            self._temporary_directory = None
        self.path = Path()


class RepositoryLoader:
    """Select and open a local or GitHub repository source."""

    def load(self, source: str) -> RepositorySource:
        if is_github_url(source):
            return GitHubRepositorySource(source)
        if _looks_like_url(source):
            raise InvalidRepositoryUrlError(
                "Invalid repository URL. Only HTTPS GitHub URLs like https://github.com/OWNER/REPOSITORY are supported."
            )
        return LocalRepositorySource(source)


def user_payload(result: Any, source_info: RepositorySourceInfo) -> dict[str, Any]:
    """Serialize analysis while hiding temporary clone filesystem paths."""
    payload = result.to_dict()
    if source_info.type != "github" or not source_info.path:
        payload["repository_source"] = source_info.to_dict()
        return payload

    clone_root = str(Path(source_info.path).resolve())

    def scrub(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: scrub(item) for key, item in value.items()}
        if isinstance(value, list):
            return [scrub(item) for item in value]
        if isinstance(value, str):
            try:
                relative = Path(value).resolve().relative_to(clone_root).as_posix()
                return relative
            except (OSError, ValueError):
                return value
        return value

    payload = scrub(payload)
    payload["repository"] = source_info.url or source_info.name or "GitHub repository"
    payload["repository_source"] = source_info.to_dict()
    return payload


def is_github_url(value: str) -> bool:
    try:
        validate_github_url(value)
    except InvalidRepositoryUrlError:
        return False
    return True


def validate_github_url(value: str) -> tuple[str, str, str]:
    if not isinstance(value, str) or not value.strip():
        raise InvalidRepositoryUrlError("Repository URL must be a non-empty HTTPS GitHub URL.")
    normalized = value.strip().rstrip("/")
    parsed = urlparse(normalized)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise InvalidRepositoryUrlError(
            "Invalid repository URL. Only HTTPS GitHub URLs like https://github.com/OWNER/REPOSITORY are supported."
        )
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise InvalidRepositoryUrlError("GitHub URLs must not contain credentials, query parameters, or fragments.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        raise InvalidRepositoryUrlError("GitHub URL must contain exactly OWNER/REPOSITORY.")
    owner, repository = parts
    if not _valid_segment(owner) or not _valid_segment(repository):
        raise InvalidRepositoryUrlError("GitHub owner and repository names contain invalid characters.")
    name = repository[:-4] if repository.endswith(".git") else repository
    if not name:
        raise InvalidRepositoryUrlError("GitHub repository name cannot be empty.")
    return f"https://github.com/{owner}/{name}.git", owner, name


def _valid_segment(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+", value)) and value not in {".", ".."}


def _looks_like_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme.lower() in {"http", "https", "ssh", "git"} or bool(parsed.netloc)


def _default_branch(repo: Repo) -> Optional[str]:
    try:
        return repo.active_branch.name
    except (TypeError, AttributeError, InvalidGitRepositoryError, ValueError):
        return None

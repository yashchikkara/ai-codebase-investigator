from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .models import RepositoryMetadata


@dataclass
class Repository:
    path: str

    def __post_init__(self) -> None:
        self._resolved_path = Path(self.path).expanduser().resolve()

    @property
    def resolved_path(self) -> Path:
        return self._resolved_path

    def metadata(self) -> RepositoryMetadata:
        if not self.exists:
            raise FileNotFoundError(f"Repository path does not exist: {self.path}")
        if not self.is_directory:
            raise NotADirectoryError(f"Repository path is not a directory: {self.path}")

        git_root = None
        is_git_repo = (self.resolved_path / ".git").exists()
        if is_git_repo:
            git_root = str(self.resolved_path)

        return RepositoryMetadata(
            path=str(self.resolved_path),
            name=self.resolved_path.name,
            is_git_repo=is_git_repo,
            git_root=git_root,
            files_count=0,
            source_files_count=0,
        )

    @property
    def exists(self) -> bool:
        return self.resolved_path.exists()

    @property
    def is_directory(self) -> bool:
        return self.resolved_path.is_dir()

    def git_root_for(self) -> Optional[str]:
        if (self.resolved_path / ".git").exists():
            return str(self.resolved_path)
        for parent in self.resolved_path.parents:
            if (parent / ".git").exists():
                return str(parent)
        return None

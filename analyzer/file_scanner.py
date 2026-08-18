from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Sequence

from .models import FileInfo

DEFAULT_IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".idea",
    ".vscode",
}

LANGUAGE_BY_EXTENSION = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".go": "Go",
    ".rs": "Rust",
    ".cs": "C#",
    ".php": "PHP",
    ".rb": "Ruby",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "Shell",
}


class FileScanner:
    def __init__(self, ignored_directories: Sequence[str] | None = None) -> None:
        self.ignored_directories = set(DEFAULT_IGNORED_DIRECTORIES)
        if ignored_directories:
            self.ignored_directories.update(ignored_directories)

    def scan_repository(self, repository_path: str) -> List[FileInfo]:
        root = Path(repository_path).expanduser().resolve()
        files: List[FileInfo] = []

        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"Repository path does not exist or is not a directory: {repository_path}")

        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative_path = path.relative_to(root).as_posix()
            if self._is_ignored(relative_path):
                continue
            if self._is_binary_file(path):
                continue

            extension = path.suffix.lower()
            language = LANGUAGE_BY_EXTENSION.get(extension, "Unknown")
            files.append(
                FileInfo(
                    path=str(path),
                    relative_path=relative_path,
                    extension=extension,
                    language=language,
                    size_bytes=path.stat().st_size,
                    is_binary=False,
                    is_ignored=False,
                )
            )

        return files

    def _is_ignored(self, relative_path: str) -> bool:
        parts = relative_path.split("/")
        return any(part in self.ignored_directories for part in parts)

    def _is_binary_file(self, path: Path) -> bool:
        try:
            with path.open("rb") as handle:
                chunk = handle.read(8192)
        except OSError:
            return True

        if not chunk:
            return False
        if b"\x00" in chunk:
            return True
        text_chars = bytearray({7, 8, 9, 10, 12, 13, 27} | set(range(0x20, 0x7F)) | set(range(0x80, 0x100)))
        return bool(chunk.translate(None, text_chars))

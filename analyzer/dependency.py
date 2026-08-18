from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Set

from .models import Dependency, ParseResult


def extract_dependencies(file_path: str, parse_result: ParseResult, repository_root: str | Path) -> List[Dependency]:
    root = Path(repository_root).resolve()
    source = Path(file_path).resolve()
    dependencies: List[Dependency] = []

    for entry in parse_result.imports:
        module_name = entry.module or entry.imported_name or ""
        dependency_name = module_name
        if entry.imported_name and not entry.module:
            dependency_name = entry.imported_name

        if not module_name:
            continue

        target = resolve_internal_import(module_name, source, root)
        if target is not None:
            target_path = Path(target).resolve()
            relative_target = target_path.relative_to(root).as_posix()
            relative_source = source.relative_to(root).as_posix()
            dependencies.append(
                Dependency(
                    source=relative_source,
                    target=relative_target,
                    name=dependency_name,
                    kind=entry.kind,
                    is_internal=True,
                    is_external=False,
                    resolved=True,
                )
            )
        else:
            dependencies.append(
                Dependency(
                    source=str(source),
                    target=module_name,
                    name=dependency_name,
                    kind=entry.kind,
                    is_internal=False,
                    is_external=True,
                    resolved=False,
                )
            )

    return dependencies


def resolve_internal_import(module_name: str, source_file: Path, repository_root: Path) -> str | None:
    if not module_name:
        return None

    if module_name.startswith("."):
        return None

    parts = module_name.split(".")
    candidates: List[Path] = []

    module_path = repository_root.joinpath(*parts)
    candidates.append(module_path.with_suffix(".py"))
    candidates.append(module_path / "__init__.py")

    if len(parts) > 1:
        parent_module = repository_root.joinpath(*parts[:-1])
        candidates.append(parent_module / f"{parts[-1]}.py")
        candidates.append(parent_module / parts[-1] / "__init__.py")

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return str(candidate)

    return None

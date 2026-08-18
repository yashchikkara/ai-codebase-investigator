from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RepositoryMetadata:
    path: str
    name: str
    is_git_repo: bool
    git_root: Optional[str] = None
    files_count: int = 0
    source_files_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "is_git_repo": self.is_git_repo,
            "git_root": self.git_root,
            "files_count": self.files_count,
            "source_files_count": self.source_files_count,
        }


@dataclass
class FileInfo:
    path: str
    relative_path: str
    extension: str
    language: str
    size_bytes: int
    is_binary: bool
    is_ignored: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "relative_path": self.relative_path,
            "extension": self.extension,
            "language": self.language,
            "size_bytes": self.size_bytes,
            "is_binary": self.is_binary,
            "is_ignored": self.is_ignored,
        }


@dataclass
class ImportInfo:
    module: str
    imported_name: Optional[str] = None
    alias: Optional[str] = None
    line: Optional[int] = None
    source: Optional[str] = None
    kind: str = "import"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module": self.module,
            "imported_name": self.imported_name,
            "alias": self.alias,
            "line": self.line,
            "source": self.source,
            "kind": self.kind,
        }


@dataclass
class FunctionInfo:
    name: str
    lineno: int
    end_lineno: Optional[int] = None
    args: List[str] = field(default_factory=list)
    decorators: List[str] = field(default_factory=list)
    return_annotation: Optional[str] = None
    docstring: Optional[str] = None
    is_method: bool = False
    parent_class: Optional[str] = None
    nesting_level: int = 0
    complexity: int = 1
    source_file: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "lineno": self.lineno,
            "end_lineno": self.end_lineno,
            "args": self.args,
            "decorators": self.decorators,
            "return_annotation": self.return_annotation,
            "docstring": self.docstring,
            "is_method": self.is_method,
            "parent_class": self.parent_class,
            "nesting_level": self.nesting_level,
            "complexity": self.complexity,
            "source_file": self.source_file,
        }


@dataclass
class ClassInfo:
    name: str
    lineno: int
    end_lineno: Optional[int] = None
    bases: List[str] = field(default_factory=list)
    decorators: List[str] = field(default_factory=list)
    docstring: Optional[str] = None
    methods: List[str] = field(default_factory=list)
    source_file: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "lineno": self.lineno,
            "end_lineno": self.end_lineno,
            "bases": self.bases,
            "decorators": self.decorators,
            "docstring": self.docstring,
            "methods": self.methods,
            "source_file": self.source_file,
        }


@dataclass
class SymbolInfo:
    name: str
    kind: str
    lineno: int
    source_file: Optional[str] = None
    parent: Optional[str] = None
    detail: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "lineno": self.lineno,
            "source_file": self.source_file,
            "parent": self.parent,
            "detail": self.detail,
        }


@dataclass
class ParseError:
    message: str
    line: Optional[int] = None
    source_file: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "line": self.line,
            "source_file": self.source_file,
        }


@dataclass
class ParseResult:
    path: str
    language: str
    parsed: bool
    partial: bool
    imports: List[ImportInfo] = field(default_factory=list)
    classes: List[ClassInfo] = field(default_factory=list)
    functions: List[FunctionInfo] = field(default_factory=list)
    symbols: List[SymbolInfo] = field(default_factory=list)
    errors: List[ParseError] = field(default_factory=list)
    unsupported_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "language": self.language,
            "parsed": self.parsed,
            "partial": self.partial,
            "imports": [item.to_dict() for item in self.imports],
            "classes": [item.to_dict() for item in self.classes],
            "functions": [item.to_dict() for item in self.functions],
            "symbols": [item.to_dict() for item in self.symbols],
            "errors": [item.to_dict() for item in self.errors],
            "unsupported_reason": self.unsupported_reason,
        }


@dataclass
class Dependency:
    source: str
    target: str
    name: str
    kind: str = "import"
    is_internal: bool = False
    is_external: bool = False
    resolved: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "name": self.name,
            "kind": self.kind,
            "is_internal": self.is_internal,
            "is_external": self.is_external,
            "resolved": self.resolved,
        }


@dataclass
class DependencyGraph:
    nodes: List[str] = field(default_factory=list)
    edges: List[Dependency] = field(default_factory=list)

    @property
    def node_count(self) -> int:
        return len(set(self.nodes))

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": [edge.to_dict() for edge in self.edges],
            "node_count": self.node_count,
            "edge_count": self.edge_count,
        }


@dataclass
class FileMetrics:
    path: str
    lines_of_code: int = 0
    blank_lines: int = 0
    comment_lines: int = 0
    function_count: int = 0
    class_count: int = 0
    import_count: int = 0
    cyclomatic_complexity: int = 1
    max_nesting_depth: int = 0
    language: str = "Unknown"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "lines_of_code": self.lines_of_code,
            "blank_lines": self.blank_lines,
            "comment_lines": self.comment_lines,
            "function_count": self.function_count,
            "class_count": self.class_count,
            "import_count": self.import_count,
            "cyclomatic_complexity": self.cyclomatic_complexity,
            "max_nesting_depth": self.max_nesting_depth,
            "language": self.language,
        }


@dataclass
class AnalysisResult:
    repository: str
    metadata: RepositoryMetadata
    files: List[FileInfo]
    parse_results: List[ParseResult]
    graph: DependencyGraph
    metrics: List[FileMetrics]
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    parsing_errors: List[ParseError] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_symbols(self) -> int:
        total = 0
        for result in self.parse_results:
            total += len(result.symbols)
        return total

    @property
    def total_functions(self) -> int:
        total = 0
        for result in self.parse_results:
            total += len(result.functions)
        return total

    @property
    def total_classes(self) -> int:
        total = 0
        for result in self.parse_results:
            total += len(result.classes)
        return total

    @property
    def total_imports(self) -> int:
        total = 0
        for result in self.parse_results:
            total += len(result.imports)
        return total

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repository": self.repository,
            "metadata": self.metadata.to_dict(),
            "files": [item.to_dict() for item in self.files],
            "parse_results": [item.to_dict() for item in self.parse_results],
            "graph": self.graph.to_dict(),
            "metrics": [item.to_dict() for item in self.metrics],
            "warnings": self.warnings,
            "errors": self.errors,
            "parsing_errors": [item.to_dict() for item in self.parsing_errors],
            "file_count": self.file_count,
            "total_symbols": self.total_symbols,
            "total_functions": self.total_functions,
            "total_classes": self.total_classes,
            "total_imports": self.total_imports,
        }

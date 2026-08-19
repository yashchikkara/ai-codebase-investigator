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
class GitFileHistory:
    """Read-only, per-file facts derived from Git commit history."""

    commit_count: int = 0
    recent_commit_count: int = 0
    lines_added: int = 0
    lines_deleted: int = 0
    churn: int = 0
    author_count: int = 0
    last_modified: Optional[str] = None
    first_commit: Optional[str] = None
    file_age_days: Optional[int] = None
    days_since_last_change: Optional[int] = None
    change_frequency: float = 0.0
    recent_churn: int = 0
    rename_history: bool = False
    historical_hotspot_score: float = 0.0
    authors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "commit_count": self.commit_count,
            "recent_commit_count": self.recent_commit_count,
            "lines_added": self.lines_added,
            "lines_deleted": self.lines_deleted,
            "churn": self.churn,
            "author_count": self.author_count,
            "last_modified": self.last_modified,
            "first_commit": self.first_commit,
            "file_age_days": self.file_age_days,
            "days_since_last_change": self.days_since_last_change,
            "change_frequency": self.change_frequency,
            "recent_churn": self.recent_churn,
            "rename_history": self.rename_history,
            "historical_hotspot_score": self.historical_hotspot_score,
            "authors": self.authors,
        }


@dataclass
class GitHistoryResult:
    """Repository-level result for one read-only Git history scan."""

    available: bool
    recent_days: int
    files: Dict[str, GitFileHistory] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    contributor_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "recent_days": self.recent_days,
            "files": {path: history.to_dict() for path, history in sorted(self.files.items())},
            "warnings": self.warnings,
            "contributor_count": self.contributor_count,
        }


@dataclass
class RepositoryFeatureVector:
    repository: str
    total_files: int = 0
    total_source_files: int = 0
    language_distribution: Dict[str, int] = field(default_factory=dict)
    total_lines_of_code: int = 0
    total_blank_lines: int = 0
    total_comment_lines: int = 0
    total_functions: int = 0
    total_classes: int = 0
    total_imports: int = 0
    internal_dependency_count: int = 0
    external_dependency_count: int = 0
    graph_node_count: int = 0
    graph_edge_count: int = 0
    average_file_complexity: float = 0.0
    max_file_complexity: int = 0
    git_history_available: bool = False
    git_commit_count: Optional[int] = None
    git_recent_commit_count: Optional[int] = None
    git_contributor_count: Optional[int] = None
    git_lines_added: Optional[int] = None
    git_lines_deleted: Optional[int] = None
    git_churn: Optional[int] = None
    git_recent_churn: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repository": self.repository,
            "total_files": self.total_files,
            "total_source_files": self.total_source_files,
            "language_distribution": self.language_distribution,
            "total_lines_of_code": self.total_lines_of_code,
            "total_blank_lines": self.total_blank_lines,
            "total_comment_lines": self.total_comment_lines,
            "total_functions": self.total_functions,
            "total_classes": self.total_classes,
            "total_imports": self.total_imports,
            "internal_dependency_count": self.internal_dependency_count,
            "external_dependency_count": self.external_dependency_count,
            "graph_node_count": self.graph_node_count,
            "graph_edge_count": self.graph_edge_count,
            "average_file_complexity": self.average_file_complexity,
            "max_file_complexity": self.max_file_complexity,
            "git_history_available": self.git_history_available,
            "git_commit_count": self.git_commit_count,
            "git_recent_commit_count": self.git_recent_commit_count,
            "git_contributor_count": self.git_contributor_count,
            "git_lines_added": self.git_lines_added,
            "git_lines_deleted": self.git_lines_deleted,
            "git_churn": self.git_churn,
            "git_recent_churn": self.git_recent_churn,
        }


@dataclass
class FileFeatureVector:
    path: str
    relative_path: str
    language: str
    extension: str
    file_type: str
    is_test_file: bool = False
    is_generated_file: bool = False
    is_configuration_file: bool = False
    is_entry_point: bool = False
    lines_of_code: int = 0
    blank_lines: int = 0
    comment_lines: int = 0
    function_count: int = 0
    class_count: int = 0
    import_count: int = 0
    cyclomatic_complexity: int = 1
    max_nesting_depth: int = 0
    dependency_count: int = 0
    dependent_count: int = 0
    graph_degree: int = 0
    graph_in_degree: int = 0
    graph_out_degree: int = 0
    degree_centrality: float = 0.0
    betweenness_centrality: float = 0.0
    symbol_count: int = 0
    symbol_density: float = 0.0
    complexity_per_function: float = 0.0
    dependency_density: float = 0.0
    git_history_available: bool = False
    git_commit_count: Optional[int] = None
    git_recent_commit_count: Optional[int] = None
    git_change_count: Optional[int] = None
    git_recent_change_count: Optional[int] = None
    git_author_count: Optional[int] = None
    git_lines_added: Optional[int] = None
    git_lines_deleted: Optional[int] = None
    git_churn: Optional[int] = None
    git_recent_churn: Optional[int] = None
    git_last_modified: Optional[str] = None
    git_file_age_days: Optional[int] = None
    git_days_since_last_change: Optional[int] = None
    git_change_frequency: Optional[float] = None
    git_rename_history: Optional[bool] = None
    git_historical_hotspot_score: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "relative_path": self.relative_path,
            "language": self.language,
            "extension": self.extension,
            "file_type": self.file_type,
            "is_test_file": self.is_test_file,
            "is_generated_file": self.is_generated_file,
            "is_configuration_file": self.is_configuration_file,
            "is_entry_point": self.is_entry_point,
            "lines_of_code": self.lines_of_code,
            "blank_lines": self.blank_lines,
            "comment_lines": self.comment_lines,
            "function_count": self.function_count,
            "class_count": self.class_count,
            "import_count": self.import_count,
            "cyclomatic_complexity": self.cyclomatic_complexity,
            "max_nesting_depth": self.max_nesting_depth,
            "dependency_count": self.dependency_count,
            "dependent_count": self.dependent_count,
            "graph_degree": self.graph_degree,
            "graph_in_degree": self.graph_in_degree,
            "graph_out_degree": self.graph_out_degree,
            "degree_centrality": self.degree_centrality,
            "betweenness_centrality": self.betweenness_centrality,
            "symbol_count": self.symbol_count,
            "symbol_density": self.symbol_density,
            "complexity_per_function": self.complexity_per_function,
            "dependency_density": self.dependency_density,
            "git_history_available": self.git_history_available,
            "git_commit_count": self.git_commit_count,
            "git_recent_commit_count": self.git_recent_commit_count,
            "git_change_count": self.git_change_count,
            "git_recent_change_count": self.git_recent_change_count,
            "git_author_count": self.git_author_count,
            "git_lines_added": self.git_lines_added,
            "git_lines_deleted": self.git_lines_deleted,
            "git_churn": self.git_churn,
            "git_recent_churn": self.git_recent_churn,
            "git_last_modified": self.git_last_modified,
            "git_file_age_days": self.git_file_age_days,
            "git_days_since_last_change": self.git_days_since_last_change,
            "git_change_frequency": self.git_change_frequency,
            "git_rename_history": self.git_rename_history,
            "git_historical_hotspot_score": self.git_historical_hotspot_score,
        }


@dataclass
class SymbolFeatureVector:
    name: str
    kind: str
    source_file: str
    parent: Optional[str] = None
    line: int = 0
    lines_of_code: Optional[int] = None
    cyclomatic_complexity: Optional[int] = None
    nesting_depth: Optional[int] = None
    argument_count: Optional[int] = None
    caller_count: Optional[int] = None
    reference_count: Optional[int] = None
    detection: str = "static"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "source_file": self.source_file,
            "parent": self.parent,
            "line": self.line,
            "lines_of_code": self.lines_of_code,
            "cyclomatic_complexity": self.cyclomatic_complexity,
            "nesting_depth": self.nesting_depth,
            "argument_count": self.argument_count,
            "caller_count": self.caller_count,
            "reference_count": self.reference_count,
            "detection": self.detection,
        }


@dataclass
class FeatureSet:
    schema_version: str
    repository: RepositoryFeatureVector
    files: List[FileFeatureVector] = field(default_factory=list)
    symbols: List[SymbolFeatureVector] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "repository": self.repository.to_dict(),
            "files": [item.to_dict() for item in self.files],
            "symbols": [item.to_dict() for item in self.symbols],
        }


@dataclass
class RiskFactor:
    name: str
    value: float
    contribution: float
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "contribution": self.contribution,
            "explanation": self.explanation,
        }


@dataclass
class FileRisk:
    path: str
    risk_score: float
    risk_level: str
    hotspot_score: float
    hotspot_category: str
    factors: List[RiskFactor] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "risk_score": self.risk_score,
            "risk_level": self.risk_level,
            "hotspot_score": self.hotspot_score,
            "hotspot_category": self.hotspot_category,
            "factors": [factor.to_dict() for factor in self.factors],
            "reasons": self.reasons,
        }


@dataclass
class RiskAnalysis:
    schema_version: str
    files: List[FileRisk] = field(default_factory=list)
    repository_risk_score: float = 0.0
    repository_risk_level: str = "LOW"
    analyzed_file_count: int = 0
    high_risk_file_count: int = 0
    critical_file_count: int = 0
    hotspot_count: int = 0
    top_risk_files: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "files": [file_risk.to_dict() for file_risk in self.files],
            "repository_risk_score": self.repository_risk_score,
            "repository_risk_level": self.repository_risk_level,
            "analyzed_file_count": self.analyzed_file_count,
            "high_risk_file_count": self.high_risk_file_count,
            "critical_file_count": self.critical_file_count,
            "hotspot_count": self.hotspot_count,
            "top_risk_files": self.top_risk_files,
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
    features: Optional[FeatureSet] = None
    git_history: Optional[GitHistoryResult] = None
    risk: Optional[RiskAnalysis] = None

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
            "features": self.features.to_dict() if self.features is not None else None,
            "git_history": self.git_history.to_dict() if self.git_history is not None else None,
            "risk": self.risk.to_dict() if self.risk is not None else None,
            "warnings": self.warnings,
            "errors": self.errors,
            "parsing_errors": [item.to_dict() for item in self.parsing_errors],
            "file_count": self.file_count,
            "total_symbols": self.total_symbols,
            "total_functions": self.total_functions,
            "total_classes": self.total_classes,
            "total_imports": self.total_imports,
        }

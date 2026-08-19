from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

import networkx as nx

from .models import (
    AnalysisResult,
    ClassInfo,
    Dependency,
    FeatureSet,
    FileFeatureVector,
    FileInfo,
    FileMetrics,
    FunctionInfo,
    ParseResult,
    RepositoryFeatureVector,
    SymbolFeatureVector,
)
from .git_history import GitFileHistory

FEATURE_SCHEMA_VERSION = "0.3"

CONFIG_FILE_NAMES = {
    ".env",
    ".env.example",
    ".flake8",
    ".gitignore",
    "dockerfile",
    "makefile",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "setup.cfg",
    "setup.py",
    "tox.ini",
    "tsconfig.json",
}

CONFIG_EXTENSIONS = {
    ".cfg",
    ".conf",
    ".ini",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
}

GENERATED_MARKERS = {
    ".generated.",
    "_generated.",
    "-generated.",
    ".min.",
    "generated/",
}

ENTRY_POINT_NAMES = {
    "__main__.py",
    "main.py",
    "app.py",
    "cli.py",
    "server.py",
    "manage.py",
}


def extract_features(result: AnalysisResult) -> FeatureSet:
    relative_by_absolute = {item.path: item.relative_path for item in result.files}
    absolute_by_relative = {item.relative_path: item.path for item in result.files}
    relative_paths = set(absolute_by_relative)
    metrics_by_path = {item.path: item for item in result.metrics}
    parse_by_path = {item.path: item for item in result.parse_results}
    repository_root = Path(result.repository)

    internal_edges = [edge for edge in result.graph.edges if _is_internal_edge(edge, relative_paths)]
    graph = _build_internal_graph(internal_edges, relative_paths)
    degree_centrality, betweenness_centrality = _centrality(graph)

    file_features = [
        _build_file_features(
            file_info=file_info,
            metrics=metrics_by_path.get(file_info.path),
            parse_result=parse_by_path.get(file_info.path),
            graph=graph,
            degree_centrality=degree_centrality,
            betweenness_centrality=betweenness_centrality,
            all_edges=result.graph.edges,
            repository_root=repository_root,
            git_history=(result.git_history.files.get(file_info.relative_path) if result.git_history else None),
        )
        for file_info in result.files
    ]

    symbol_features = []
    for parse_result in result.parse_results:
        source_file = relative_by_absolute.get(parse_result.path, _safe_relative(parse_result.path, repository_root))
        symbol_features.extend(_build_symbol_features(parse_result, source_file))

    repository_features = _build_repository_features(result, file_features)

    return FeatureSet(
        schema_version=FEATURE_SCHEMA_VERSION,
        repository=repository_features,
        files=file_features,
        symbols=symbol_features,
    )


def _build_repository_features(result: AnalysisResult, file_features: List[FileFeatureVector]) -> RepositoryFeatureVector:
    language_distribution = Counter(file_feature.language for file_feature in file_features)
    complexities = [file_feature.cyclomatic_complexity for file_feature in file_features]
    average_complexity = round(sum(complexities) / len(complexities), 4) if complexities else 0.0

    return RepositoryFeatureVector(
        repository=result.repository,
        total_files=result.file_count,
        total_source_files=result.metadata.source_files_count,
        language_distribution=dict(sorted(language_distribution.items())),
        total_lines_of_code=sum(item.lines_of_code for item in file_features),
        total_blank_lines=sum(item.blank_lines for item in file_features),
        total_comment_lines=sum(item.comment_lines for item in file_features),
        total_functions=result.total_functions,
        total_classes=result.total_classes,
        total_imports=result.total_imports,
        internal_dependency_count=sum(1 for edge in result.graph.edges if edge.is_internal),
        external_dependency_count=sum(1 for edge in result.graph.edges if edge.is_external),
        graph_node_count=result.graph.node_count,
        graph_edge_count=result.graph.edge_count,
        average_file_complexity=average_complexity,
        max_file_complexity=max(complexities, default=0),
        git_history_available=result.git_history is not None and result.git_history.available,
        git_commit_count=sum(item.commit_count for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
        git_recent_commit_count=sum(item.recent_commit_count for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
        git_contributor_count=result.git_history.contributor_count if result.git_history and result.git_history.available else None,
        git_lines_added=sum(item.lines_added for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
        git_lines_deleted=sum(item.lines_deleted for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
        git_churn=sum(item.churn for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
        git_recent_churn=sum(item.recent_churn for item in (result.git_history.files.values() if result.git_history else [])) if result.git_history and result.git_history.available else None,
    )


def _build_file_features(
    file_info: FileInfo,
    metrics: Optional[FileMetrics],
    parse_result: Optional[ParseResult],
    graph: nx.DiGraph,
    degree_centrality: Dict[str, float],
    betweenness_centrality: Dict[str, float],
    all_edges: Iterable[Dependency],
    repository_root: Path,
    git_history: Optional[GitFileHistory] = None,
) -> FileFeatureVector:
    relative_path = file_info.relative_path
    outgoing_edges = [_edge for _edge in all_edges if _edge_source_matches(_edge, file_info, repository_root)]
    incoming_edges = [_edge for _edge in all_edges if _edge.target == relative_path]

    lines_of_code = metrics.lines_of_code if metrics else 0
    function_count = metrics.function_count if metrics else 0
    symbol_count = len(parse_result.symbols) if parse_result else 0
    dependency_count = len(outgoing_edges)

    return FileFeatureVector(
        path=file_info.path,
        relative_path=relative_path,
        language=file_info.language,
        extension=file_info.extension,
        file_type=_file_type(file_info),
        is_test_file=_is_test_file(relative_path),
        is_generated_file=_is_generated_file(relative_path),
        is_configuration_file=_is_configuration_file(relative_path, file_info.extension),
        is_entry_point=_is_entry_point(relative_path),
        lines_of_code=lines_of_code,
        blank_lines=metrics.blank_lines if metrics else 0,
        comment_lines=metrics.comment_lines if metrics else 0,
        function_count=function_count,
        class_count=metrics.class_count if metrics else 0,
        import_count=metrics.import_count if metrics else 0,
        cyclomatic_complexity=metrics.cyclomatic_complexity if metrics else 1,
        max_nesting_depth=metrics.max_nesting_depth if metrics else 0,
        dependency_count=dependency_count,
        dependent_count=len(incoming_edges),
        graph_degree=graph.degree(relative_path) if graph.has_node(relative_path) else 0,
        graph_in_degree=graph.in_degree(relative_path) if graph.has_node(relative_path) else 0,
        graph_out_degree=graph.out_degree(relative_path) if graph.has_node(relative_path) else 0,
        degree_centrality=round(degree_centrality.get(relative_path, 0.0), 6),
        betweenness_centrality=round(betweenness_centrality.get(relative_path, 0.0), 6),
        symbol_count=symbol_count,
        symbol_density=round(symbol_count / lines_of_code, 6) if lines_of_code else 0.0,
        complexity_per_function=round((metrics.cyclomatic_complexity if metrics else 1) / function_count, 6)
        if function_count
        else 0.0,
        dependency_density=round(dependency_count / lines_of_code, 6) if lines_of_code else 0.0,
        git_history_available=git_history is not None,
        git_commit_count=git_history.commit_count if git_history else None,
        git_recent_commit_count=git_history.recent_commit_count if git_history else None,
        git_change_count=git_history.churn if git_history else None,
        git_recent_change_count=git_history.recent_commit_count if git_history else None,
        git_author_count=git_history.author_count if git_history else None,
        git_lines_added=git_history.lines_added if git_history else None,
        git_lines_deleted=git_history.lines_deleted if git_history else None,
        git_churn=git_history.churn if git_history else None,
        git_recent_churn=git_history.recent_churn if git_history else None,
        git_last_modified=git_history.last_modified if git_history else None,
        git_file_age_days=git_history.file_age_days if git_history else None,
        git_days_since_last_change=git_history.days_since_last_change if git_history else None,
        git_change_frequency=git_history.change_frequency if git_history else None,
        git_rename_history=git_history.rename_history if git_history else None,
        git_historical_hotspot_score=git_history.historical_hotspot_score if git_history else None,
    )


def _build_symbol_features(parse_result: ParseResult, source_file: str) -> List[SymbolFeatureVector]:
    features: List[SymbolFeatureVector] = []
    for function in parse_result.functions:
        features.append(_function_feature(function, source_file))
    for class_info in parse_result.classes:
        features.append(_class_feature(class_info, source_file))
    return features


def _function_feature(function: FunctionInfo, source_file: str) -> SymbolFeatureVector:
    return SymbolFeatureVector(
        name=function.name,
        kind="method" if function.is_method else "function",
        source_file=source_file,
        parent=function.parent_class,
        line=function.lineno,
        lines_of_code=_line_span(function.lineno, function.end_lineno),
        cyclomatic_complexity=function.complexity,
        nesting_depth=function.nesting_level,
        argument_count=len(function.args),
        caller_count=None,
        reference_count=None,
        detection="static",
    )


def _class_feature(class_info: ClassInfo, source_file: str) -> SymbolFeatureVector:
    return SymbolFeatureVector(
        name=class_info.name,
        kind="class",
        source_file=source_file,
        parent=None,
        line=class_info.lineno,
        lines_of_code=_line_span(class_info.lineno, class_info.end_lineno),
        cyclomatic_complexity=None,
        nesting_depth=None,
        argument_count=None,
        caller_count=None,
        reference_count=None,
        detection="static",
    )


def _build_internal_graph(edges: Iterable[Dependency], file_nodes: Iterable[str]) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(file_nodes)
    for edge in edges:
        graph.add_edge(edge.source, edge.target)
    return graph


def _centrality(graph: nx.DiGraph) -> tuple[Dict[str, float], Dict[str, float]]:
    if graph.number_of_nodes() == 0:
        return {}, {}
    return nx.degree_centrality(graph), nx.betweenness_centrality(graph, weight=None)


def _is_internal_edge(edge: Dependency, relative_paths: Set[str]) -> bool:
    return edge.is_internal or edge.target in relative_paths


def _edge_source_matches(edge: Dependency, file_info: FileInfo, repository_root: Path) -> bool:
    if edge.source == file_info.relative_path or edge.source == file_info.path:
        return True
    return _safe_relative(edge.source, repository_root) == file_info.relative_path


def _safe_relative(path: str, repository_root: Path) -> str:
    try:
        return Path(path).resolve().relative_to(repository_root).as_posix()
    except (OSError, ValueError):
        return path.replace("\\", "/")


def _line_span(start: int, end: Optional[int]) -> Optional[int]:
    if end is None:
        return None
    return max(0, end - start + 1)


def _file_type(file_info: FileInfo) -> str:
    if file_info.language != "Unknown":
        return "source"
    if _is_configuration_file(file_info.relative_path, file_info.extension):
        return "configuration"
    return "unknown"


def _is_test_file(relative_path: str) -> bool:
    lower_path = relative_path.lower()
    name = Path(lower_path).name
    parts = set(lower_path.split("/"))
    return "tests" in parts or "test" in parts or name.startswith("test_") or name.endswith("_test.py")


def _is_generated_file(relative_path: str) -> bool:
    lower_path = relative_path.lower()
    return any(marker in lower_path for marker in GENERATED_MARKERS)


def _is_configuration_file(relative_path: str, extension: str) -> bool:
    lower_name = Path(relative_path).name.lower()
    return lower_name in CONFIG_FILE_NAMES or extension.lower() in CONFIG_EXTENSIONS


def _is_entry_point(relative_path: str) -> bool:
    return Path(relative_path).name.lower() in ENTRY_POINT_NAMES

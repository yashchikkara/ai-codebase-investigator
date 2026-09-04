from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence

from .dependency import extract_dependencies
from .features import extract_features
from .git_history import DEFAULT_RECENT_DAYS, GitHistoryAnalyzer
from .file_scanner import FileScanner
from .graph import RepositoryGraph
from .metrics import compute_metrics_for_file
from .models import AnalysisResult, ParseError, RepositoryMetadata
from .parser import parse_file
from .repository import Repository
from .risk import analyze_risk
from .intelligence import analyze_intelligence
from .overview import build_overview
from .health import build_health, build_tech_debt
from .quality import build_quality_intelligence


class Analyzer:
    def __init__(self, ignored_directories: Sequence[str] | None = None, with_history: bool = True, recent_days: int = DEFAULT_RECENT_DAYS, with_intelligence: bool = False) -> None:
        self.scanner = FileScanner(ignored_directories=ignored_directories)
        self.with_history = with_history
        self.recent_days = recent_days
        self.with_intelligence = with_intelligence

    def analyze_repository(
        self,
        repository_path: str,
        source_type: str = "local",
        source_name: Optional[str] = None,
        default_branch: Optional[str] = None,
        source: Optional[dict] = None,
    ) -> AnalysisResult:
        repo = Repository(repository_path)
        if not repo.exists:
            raise FileNotFoundError(f"Repository path does not exist: {repository_path}")
        if not repo.is_directory:
            raise NotADirectoryError(f"Repository path is not a directory: {repository_path}")

        metadata = repo.metadata()
        files = self.scanner.scan_repository(str(repo.resolved_path))
        metadata.files_count = len(files)
        metadata.source_files_count = len(files)

        parse_results = []
        warnings: List[str] = []
        parsing_errors: List[ParseError] = []
        dependency_list = []
        metrics = []

        for file_info in files:
            try:
                parse_result = parse_file(file_info.path)
            except Exception as exc:  # pragma: no cover - safety net
                parse_result = None
                parsing_errors.append(ParseError(message=str(exc), source_file=file_info.path))
                warnings.append(f"Failed to parse {file_info.relative_path}: {exc}")

            if parse_result is None:
                continue

            parse_results.append(parse_result)
            if parse_result.errors:
                parsing_errors.extend(parse_result.errors)
                for error in parse_result.errors:
                    warnings.append(f"{error.source_file or file_info.path}: {error.message}")

            dependencies = extract_dependencies(file_info.path, parse_result, repo.resolved_path)
            dependency_list.extend(dependencies)
            metrics.append(compute_metrics_for_file(file_info.path, parse_result))

        graph = RepositoryGraph().build(dependency_list)

        result = AnalysisResult(
            repository=str(repo.resolved_path),
            metadata=metadata,
            files=files,
            parse_results=parse_results,
            graph=graph,
            metrics=metrics,
            warnings=warnings,
            errors=[],
            parsing_errors=parsing_errors,
        )
        if self.with_history:
            history = GitHistoryAnalyzer().analyze(
                str(repo.resolved_path),
                [file_info.relative_path for file_info in files],
                recent_days=self.recent_days,
            )
            result.git_history = history
            result.warnings.extend(history.warnings)
        result.features = extract_features(result)
        result.risk = analyze_risk(result.features)
        if self.with_intelligence:
            result.intelligence = analyze_intelligence(result)

        # V0.7/V0.8 enrichment (always run after risk is available)
        result.quality = build_quality_intelligence(result)
        result.overview = build_overview(
            result,
            source_type=source_type,
            default_branch=default_branch,
            name=source_name,
            source=source,
        )
        result.health = build_health(result)
        result.tech_debt = build_tech_debt(result)

        return result

    def analyze(self, repository_path: str) -> AnalysisResult:
        return self.analyze_repository(repository_path)


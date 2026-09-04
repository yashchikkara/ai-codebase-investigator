"""Repository overview calculation for V0.7."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, Optional

from .models import AnalysisResult, RepositoryOverview

OVERVIEW_SCHEMA_VERSION = "0.7"


def build_overview(
    result: AnalysisResult,
    source_type: str = "local",
    default_branch: Optional[str] = None,
    name: Optional[str] = None,
    source: Optional[Dict[str, Any]] = None,
) -> RepositoryOverview:
    """Build a real-data repository overview from a completed analysis."""

    feature_files = result.features.files if result.features else []
    risk_files = result.risk.files if result.risk else []
    repo_features = result.features.repository if result.features else None
    repo_name = name or (source or {}).get("name") or _repo_name(result.repository)

    risk_distribution = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for file_risk in risk_files:
        risk_distribution[file_risk.risk_level] = risk_distribution.get(file_risk.risk_level, 0) + 1

    file_types = Counter(file_feature.file_type for file_feature in feature_files)
    complexities = [item.cyclomatic_complexity for item in result.metrics]
    git_activity = _git_activity(result)
    priority_files = [
        item.path for item in (result.intelligence.priorities if result.intelligence else [])
    ][:10]
    if not priority_files:
        priority_files = [
            item.relative_path
            for item in sorted(feature_files, key=lambda f: (-f.dependent_count, -f.cyclomatic_complexity, f.relative_path))[:10]
        ]

    return RepositoryOverview(
        schema_version=OVERVIEW_SCHEMA_VERSION,
        name=repo_name,
        source_type=source_type,
        source=source or {"type": source_type},
        default_branch=default_branch,
        total_files=len(result.files),
        source_files=sum(
            1
            for f in feature_files
            if not f.is_test_file and not f.is_generated_file and not f.is_configuration_file and f.language != "Unknown"
        ),
        test_files=sum(1 for f in feature_files if f.is_test_file),
        total_lines=sum(item.lines_of_code for item in result.metrics),
        languages=dict(repo_features.language_distribution) if repo_features else _language_distribution(result),
        file_types=dict(sorted(file_types.items())),
        dependency_count=sum(1 for edge in result.graph.edges if edge.is_internal),
        external_dependency_count=sum(1 for edge in result.graph.edges if edge.is_external),
        average_complexity=round(sum(complexities) / len(complexities), 2) if complexities else 0.0,
        max_complexity=max(complexities, default=0),
        complexity_summary={
            "average": round(sum(complexities) / len(complexities), 2) if complexities else 0.0,
            "max": max(complexities, default=0),
            "files_at_or_above_10": sum(1 for value in complexities if value >= 10),
            "files_at_or_above_20": sum(1 for value in complexities if value >= 20),
        },
        risk_score=round(result.risk.repository_risk_score, 2) if result.risk else 0.0,
        risk_level=result.risk.repository_risk_level if result.risk else "LOW",
        high_risk_files=result.risk.high_risk_file_count if result.risk else 0,
        risk_distribution=risk_distribution,
        hotspot_count=result.risk.hotspot_count if result.risk else 0,
        recently_changed_count=git_activity["recently_changed_files"],
        git_activity=git_activity,
        most_important_files=priority_files,
        highest_risk_areas=[item.path for item in risk_files[:10]],
        recommendations=_overview_recommendations(result, risk_distribution),
    )


def _language_distribution(result: AnalysisResult) -> Dict[str, int]:
    counts = Counter(file_info.language or "Unknown" for file_info in result.files)
    return dict(sorted(counts.items()))


def _git_activity(result: AnalysisResult) -> Dict[str, Any]:
    if not result.git_history or not result.git_history.available:
        return {
            "available": False,
            "recent_days": result.git_history.recent_days if result.git_history else None,
            "commit_count": None,
            "recent_commit_count": None,
            "contributors": None,
            "churn": None,
            "recent_churn": None,
            "recently_changed_files": 0,
        }
    histories = list(result.git_history.files.values())
    return {
        "available": True,
        "recent_days": result.git_history.recent_days,
        "commit_count": sum(item.commit_count for item in histories),
        "recent_commit_count": sum(item.recent_commit_count for item in histories),
        "contributors": result.git_history.contributor_count,
        "churn": sum(item.churn for item in histories),
        "recent_churn": sum(item.recent_churn for item in histories),
        "recently_changed_files": sum(
            item.days_since_last_change is not None and item.days_since_last_change <= result.git_history.recent_days
            for item in histories
        ),
    }


def _overview_recommendations(result: AnalysisResult, risk_distribution: Dict[str, int]) -> list[str]:
    recommendations: list[str] = []
    if result.risk and result.risk.hotspot_count:
        recommendations.append("Review maintenance hotspots before broad refactoring or release work.")
    if risk_distribution.get("HIGH", 0) or risk_distribution.get("CRITICAL", 0):
        recommendations.append("Start with high and critical risk files; their factor explanations show the concrete drivers.")
    if result.intelligence and result.intelligence.structural_historical_conflicts:
        recommendations.append("Inspect structurally risky files with low historical activity before they become change bottlenecks.")
    if result.quality and result.quality.likely_untested:
        recommendations.append("Add tests around complex source files that do not have an obvious matching test file.")
    if not recommendations:
        recommendations.append("No urgent repository-wide action was detected from current static signals.")
    return recommendations


def _repo_name(repository_path: str) -> str:
    try:
        return Path(repository_path).name or repository_path
    except Exception:
        return repository_path

"""Repository and file comparison utilities for V0.8."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .models import (
    AnalysisResult,
    FileComparison,
    FileComparisonMetric,
    RegressionSignal,
    RepositoryComparison,
    RepositoryComparisonMetric,
    RepositorySnapshot,
)

COMPARISON_SCHEMA_VERSION = "0.8"
SNAPSHOT_SCHEMA_VERSION = "0.8"


def create_snapshot(result: AnalysisResult, repository_source: Optional[Dict[str, Any]] = None) -> RepositorySnapshot:
    """Create a compact JSON-serializable snapshot for future comparison."""

    files = []
    feature_by_path = {f.relative_path: f for f in (result.features.files if result.features else [])}
    risk_by_path = {f.path: f for f in (result.risk.files if result.risk else [])}
    for path in sorted(feature_by_path):
        feature = feature_by_path[path]
        risk = risk_by_path.get(path)
        files.append({
            "path": path,
            "language": feature.language,
            "lines_of_code": feature.lines_of_code,
            "complexity": feature.cyclomatic_complexity,
            "dependent_count": feature.dependent_count,
            "dependency_count": feature.dependency_count,
            "git_churn": feature.git_churn,
            "git_recent_churn": feature.git_recent_churn,
            "risk_score": risk.risk_score if risk else None,
            "risk_level": risk.risk_level if risk else None,
            "hotspot_score": risk.hotspot_score if risk else None,
            "hotspot_category": risk.hotspot_category if risk else None,
        })

    source_info = repository_source or {"type": "local"}
    source_type = str(source_info.get("type", "local"))
    snapshot_repository = (
        str(source_info.get("name") or result.repository)
        if source_type == "github"
        else result.repository
    )

    return RepositorySnapshot(
        schema_version=SNAPSHOT_SCHEMA_VERSION,
        created_at=datetime.now(timezone.utc).isoformat(),
        repository=snapshot_repository,
        repository_source=repository_source or {"type": "local"},
        overview=result.overview.to_dict() if result.overview else {},
        health=result.health.to_dict() if result.health else {},
        risk=result.risk.to_dict() if result.risk else {},
        quality=result.quality.to_dict() if result.quality else {},
        files=files,
    )


def compare_analysis_results(
    result_a: AnalysisResult,
    result_b: AnalysisResult,
    name_a: str = "Repository A",
    name_b: str = "Repository B",
) -> RepositoryComparison:
    return compare_snapshots(
        create_snapshot(result_a, {"type": "analysis", "name": name_a}).to_dict(),
        create_snapshot(result_b, {"type": "analysis", "name": name_b}).to_dict(),
    )


def compare_snapshots(snapshot_a: Dict[str, Any], snapshot_b: Dict[str, Any]) -> RepositoryComparison:
    """Compare two persisted snapshots without requiring matching file sets."""

    repo_a = _repo_name(snapshot_a, "Repository A")
    repo_b = _repo_name(snapshot_b, "Repository B")
    metrics = [
        _metric("health_score", _get(snapshot_a, "health", "score"), _get(snapshot_b, "health", "score"), higher_is_better=True),
        _metric("risk_score", _get(snapshot_a, "risk", "repository_risk_score"), _get(snapshot_b, "risk", "repository_risk_score")),
        _metric("file_count", _get(snapshot_a, "overview", "total_files"), _get(snapshot_b, "overview", "total_files"), neutral=True),
        _metric("source_files", _get(snapshot_a, "overview", "source_files"), _get(snapshot_b, "overview", "source_files"), neutral=True),
        _metric("dependency_count", _get(snapshot_a, "overview", "dependency_count"), _get(snapshot_b, "overview", "dependency_count")),
        _metric("average_complexity", _get(snapshot_a, "overview", "average_complexity"), _get(snapshot_b, "overview", "average_complexity")),
        _metric("max_complexity", _get(snapshot_a, "overview", "max_complexity"), _get(snapshot_b, "overview", "max_complexity")),
        _metric("hotspot_count", _get(snapshot_a, "overview", "hotspot_count"), _get(snapshot_b, "overview", "hotspot_count")),
        _metric("recent_churn", _get(snapshot_a, "overview", "git_activity", "recent_churn"), _get(snapshot_b, "overview", "git_activity", "recent_churn")),
    ]
    regression_signals = regression_signals_from_snapshots(snapshot_a, snapshot_b)
    previous_paths = {item.get("path") for item in snapshot_a.get("files", []) if item.get("path")}
    current_paths = {item.get("path") for item in snapshot_b.get("files", []) if item.get("path")}
    added_files = sorted(current_paths - previous_paths)
    removed_files = sorted(previous_paths - current_paths)
    health_delta = _delta(_get(snapshot_a, "health", "score"), _get(snapshot_b, "health", "score"))
    risk_delta = _delta(_get(snapshot_a, "risk", "repository_risk_score"), _get(snapshot_b, "risk", "repository_risk_score"))
    summary = {
        "health_delta": health_delta,
        "risk_delta": risk_delta,
        "regression_count": len(regression_signals),
        "getting_healthier": health_delta is not None and health_delta > 0 and (risk_delta is None or risk_delta <= 0),
        "getting_worse": bool(regression_signals) or (risk_delta is not None and risk_delta > 0),
    }
    return RepositoryComparison(
        schema_version=COMPARISON_SCHEMA_VERSION,
        repository_a=repo_a,
        repository_b=repo_b,
        metrics=metrics,
        risk_distribution_a=_get(snapshot_a, "overview", "risk_distribution") or {},
        risk_distribution_b=_get(snapshot_b, "overview", "risk_distribution") or {},
        quality_issues_a=_get(snapshot_a, "quality", "issues") or [],
        quality_issues_b=_get(snapshot_b, "quality", "issues") or [],
        regression_signals=regression_signals,
        added_files=added_files,
        removed_files=removed_files,
        summary=summary,
        warnings=_warnings(snapshot_a, snapshot_b),
    )


def regression_signals_from_snapshots(previous: Dict[str, Any], current: Dict[str, Any]) -> List[RegressionSignal]:
    """Highlight files whose measurable signals got worse."""

    previous_files = {item.get("path"): item for item in previous.get("files", []) if item.get("path")}
    current_files = {item.get("path"): item for item in current.get("files", []) if item.get("path")}
    signals: List[RegressionSignal] = []
    checks = [
        ("risk_score", "risk", 10.0),
        ("complexity", "complexity", 3.0),
        ("git_recent_churn", "recent churn", 100.0),
        ("dependent_count", "dependency reach", 3.0),
        ("hotspot_score", "hotspot score", 10.0),
    ]
    for path in sorted(set(previous_files) & set(current_files)):
        old = previous_files[path]
        new = current_files[path]
        for key, label, threshold in checks:
            old_value = _number(old.get(key))
            new_value = _number(new.get(key))
            if old_value is None or new_value is None:
                continue
            delta = new_value - old_value
            if delta >= threshold:
                signals.append(RegressionSignal(
                    path=path,
                    signal=label,
                    previous_value=old_value,
                    current_value=new_value,
                    delta=round(delta, 4),
                    severity="CRITICAL" if delta >= threshold * 2 else "HIGH",
                    evidence=f"{label} increased from {old_value:g} to {new_value:g}.",
                ))
        if old.get("hotspot_category") != "maintenance-hotspot" and new.get("hotspot_category") == "maintenance-hotspot":
            signals.append(RegressionSignal(
                path=path,
                signal="hotspot category",
                previous_value=None,
                current_value=None,
                delta=None,
                severity="HIGH",
                evidence="File became a maintenance hotspot.",
            ))
    signals.sort(key=lambda item: (item.severity != "CRITICAL", item.path, item.signal))
    return signals


def compare_files(result: AnalysisResult, path_a: str, path_b: str) -> FileComparison:
    """Compare two files across measurable current-analysis dimensions."""

    path_a = path_a.replace("\\", "/")
    path_b = path_b.replace("\\", "/")
    feature_by_path = {f.relative_path: f for f in (result.features.files if result.features else [])}
    risk_by_path = {f.path: f for f in (result.risk.files if result.risk else [])}
    priority_by_path = {p.path: p for p in (result.intelligence.priorities if result.intelligence else [])}
    fa, fb = feature_by_path.get(path_a), feature_by_path.get(path_b)
    ra, rb = risk_by_path.get(path_a), risk_by_path.get(path_b)
    pa, pb = priority_by_path.get(path_a), priority_by_path.get(path_b)

    metrics: List[FileComparisonMetric] = []
    for metric, value_a, value_b, unit, higher_wins in [
        ("complexity", _g(fa, "cyclomatic_complexity"), _g(fb, "cyclomatic_complexity"), "", False),
        ("lines_of_code", _g(fa, "lines_of_code"), _g(fb, "lines_of_code"), "lines", False),
        ("function_count", _g(fa, "function_count"), _g(fb, "function_count"), "", False),
        ("dependency_count", _g(fa, "dependency_count"), _g(fb, "dependency_count"), "", False),
        ("dependent_count", _g(fa, "dependent_count"), _g(fb, "dependent_count"), "", False),
        ("risk_score", _g(ra, "risk_score"), _g(rb, "risk_score"), "", False),
        ("hotspot_score", _g(ra, "hotspot_score"), _g(rb, "hotspot_score"), "", False),
        ("priority_score", _g(pa, "priority_score"), _g(pb, "priority_score"), "", False),
        ("git_recent_churn", _g(fa, "git_recent_churn"), _g(fb, "git_recent_churn"), "lines", False),
        ("git_change_frequency", _g(fa, "git_change_frequency"), _g(fb, "git_change_frequency"), "/year", False),
    ]:
        metrics.append(_file_metric(metric, value_a, value_b, unit, higher_wins))

    return FileComparison(
        file_a=path_a,
        file_b=path_b,
        metrics=metrics,
        summary={
            "riskier": _summary_winner(path_a, path_b, metrics, "risk_score"),
            "more_complex": _summary_winner(path_a, path_b, metrics, "complexity"),
            "more_impactful": _summary_winner(path_a, path_b, metrics, "dependent_count"),
            "higher_priority": _summary_winner(path_a, path_b, metrics, "priority_score"),
        },
    )


def _metric(name: str, value_a: Any, value_b: Any, higher_is_better: bool = False, neutral: bool = False) -> RepositoryComparisonMetric:
    a_num, b_num = _number(value_a), _number(value_b)
    delta = None if a_num is None or b_num is None else round(b_num - a_num, 4)
    if neutral or a_num == b_num:
        better = "tie"
    elif a_num is None:
        better = "b"
    elif b_num is None:
        better = "a"
    elif higher_is_better:
        better = "a" if a_num > b_num else "b"
    else:
        better = "a" if a_num < b_num else "b"
    return RepositoryComparisonMetric(name, value_a, value_b, delta, better)


def _file_metric(name: str, value_a: Any, value_b: Any, unit: str, higher_wins: bool) -> FileComparisonMetric:
    metric = _metric(name, value_a, value_b, higher_is_better=higher_wins)
    return FileComparisonMetric(name, value_a, value_b, metric.better, unit)


def _summary_winner(path_a: str, path_b: str, metrics: List[FileComparisonMetric], metric_name: str) -> str:
    winner = next((m.winner for m in metrics if m.metric == metric_name), "tie")
    return path_a if winner == "b" else path_b if winner == "a" else "tie"


def _repo_name(snapshot: Dict[str, Any], fallback: str) -> str:
    return str(snapshot.get("repository") or _get(snapshot, "repository_source", "name") or fallback)


def _warnings(snapshot_a: Dict[str, Any], snapshot_b: Dict[str, Any]) -> List[str]:
    warnings = []
    if not _get(snapshot_a, "overview", "git_activity", "available"):
        warnings.append("Repository A has no Git activity summary; churn comparison may be incomplete.")
    if not _get(snapshot_b, "overview", "git_activity", "available"):
        warnings.append("Repository B has no Git activity summary; churn comparison may be incomplete.")
    return warnings


def _get(value: Dict[str, Any], *keys: str) -> Any:
    current: Any = value
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _g(obj: Any, attr: str) -> Any:
    return getattr(obj, attr, None) if obj is not None else None


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _delta(value_a: Any, value_b: Any) -> Optional[float]:
    a_num, b_num = _number(value_a), _number(value_b)
    return None if a_num is None or b_num is None else round(b_num - a_num, 4)

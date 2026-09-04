"""Deterministic developer intelligence built from existing analyzer outputs."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .models import (
    AnalysisResult,
    CodebaseIntelligence,
    FilePriority,
    FileRisk,
    HotspotTrend,
    ImpactAnalysis,
    IntelligenceReason,
    MLPrediction,
)

INTELLIGENCE_SCHEMA_VERSION = "0.6"


def analyze_intelligence(result: AnalysisResult, impact_paths: Optional[Iterable[str]] = None) -> CodebaseIntelligence:
    """Build a stable intelligence summary without executing repository code."""
    risk_by_path = {item.path: item for item in (result.risk.files if result.risk else [])}
    feature_by_path = {item.relative_path: item for item in (result.features.files if result.features else [])}
    ml_by_path = {item.relative_path: item for item in result.ml_predictions if item.available}
    priorities = _priorities(result, risk_by_path, feature_by_path, ml_by_path)
    trends = _trends(result, risk_by_path, feature_by_path)
    recent = _recent_files(feature_by_path)
    conflicts = _conflicts(risk_by_path, feature_by_path)
    selected_impact_paths = sorted(set(impact_paths or [item.path for item in priorities[:8]]))
    impacts = [impact_analysis(result, path) for path in selected_impact_paths]
    warnings: List[str] = []
    if result.features is None:
        warnings.append("Feature extraction is unavailable; intelligence is incomplete.")
    if result.git_history is None or not result.git_history.available:
        warnings.append("Git history is unavailable; activity and historical signals are omitted.")

    summary = {
        "analyzed_file_count": len(feature_by_path),
        "priority_count": len(priorities),
        "recent_change_count": len(recent),
        "hotspot_count": sum(item.trend in {"emerging", "persistent"} for item in trends),
        "conflict_count": len(conflicts),
        "repository_risk_score": result.risk.repository_risk_score if result.risk else None,
        "repository_risk_level": result.risk.repository_risk_level if result.risk else None,
    }
    return CodebaseIntelligence(
        schema_version=INTELLIGENCE_SCHEMA_VERSION,
        priorities=priorities,
        impacts=impacts,
        hotspot_trends=trends,
        recently_changed_files=recent,
        structural_historical_conflicts=conflicts,
        repository_summary=summary,
        warnings=warnings,
    )


def impact_analysis(result: AnalysisResult, target_path: str, max_depth: Optional[int] = None) -> ImpactAnalysis:
    """Return direct and transitive impact using only internal graph edges."""
    target = _normalize_path(target_path)
    internal_edges = [edge for edge in result.graph.edges if edge.is_internal]
    nodes = {node for edge in internal_edges for node in (edge.source, edge.target)}
    nodes.update(item.relative_path for item in result.files)
    warnings: List[str] = []
    if target not in nodes:
        warnings.append(f"Path is not present in the analyzed repository: {target}")
        return ImpactAnalysis(target_path=target, warnings=warnings)

    adjacency: Dict[str, Set[str]] = {node: set() for node in nodes}
    reverse: Dict[str, Set[str]] = {node: set() for node in nodes}
    for edge in internal_edges:
        source = _normalize_path(edge.source)
        destination = _normalize_path(edge.target)
        adjacency.setdefault(source, set()).add(destination)
        reverse.setdefault(destination, set()).add(source)

    direct_dependencies = sorted(adjacency.get(target, set()))
    direct_dependents = sorted(reverse.get(target, set()))
    dependencies = _walk(adjacency, target, max_depth)
    dependents = _walk(reverse, target, max_depth)
    affected = sorted(dependents | {target})
    impact_score = round(min(100.0, 100.0 * (0.6 * _cap_ratio(len(dependents), 10) + 0.4 * _cap_ratio(len(direct_dependents), 5))), 4)
    return ImpactAnalysis(
        target_path=target,
        direct_dependencies=direct_dependencies,
        direct_dependents=direct_dependents,
        transitive_dependencies=sorted(dependencies),
        transitive_dependents=sorted(dependents),
        affected_files=affected,
        impact_score=impact_score,
        warnings=warnings,
    )


def _priorities(result: AnalysisResult, risks: Dict[str, FileRisk], features: Dict[str, object], ml: Dict[str, MLPrediction]) -> List[FilePriority]:
    priorities: List[FilePriority] = []
    for path, file_feature in features.items():
        file_risk = risks.get(path)
        risk_score = file_risk.risk_score if file_risk else 0.0
        recent_activity = _recent_activity(file_feature)
        dependency_impact = _cap_ratio(getattr(file_feature, "dependent_count", 0), 10)
        hotspot = file_risk.hotspot_score if file_risk else 0.0
        ml_prediction = ml.get(path)
        ml_probability = ml_prediction.probability if ml_prediction else None
        weights = [("risk", 0.55, risk_score / 100.0), ("impact", 0.2, dependency_impact), ("activity", 0.15, recent_activity), ("hotspot", 0.1, hotspot / 100.0)]
        if ml_probability is not None:
            weights.append(("ml", 0.1, max(0.0, min(1.0, ml_probability))))
        total_weight = sum(weight for _, weight, _ in weights)
        score = round(100.0 * sum(weight * value for _, weight, value in weights) / total_weight, 4)
        reasons = _reasons(file_feature, file_risk, ml_prediction)
        action = _action(file_risk, file_feature, recent_activity)
        priorities.append(FilePriority(path, score, _priority_level(score), action, reasons, risk_score if file_risk else None, ml_probability))
    return sorted(priorities, key=lambda item: (-item.priority_score, item.path))


def _trends(result: AnalysisResult, risks: Dict[str, FileRisk], features: Dict[str, object]) -> List[HotspotTrend]:
    trends: List[HotspotTrend] = []
    for path, feature in features.items():
        risk = risks.get(path)
        current = risk.hotspot_score if risk else 0.0
        historical = getattr(feature, "git_historical_hotspot_score", None)
        recent = _recent_activity(feature) * 100.0
        if historical is None:
            trend_name = "insufficient_history"
        elif current >= 55 and recent >= 50:
            trend_name = "emerging" if historical < 55 else "persistent"
        elif historical >= 55 and current < historical * 0.75:
            trend_name = "declining"
        else:
            trend_name = "stable"
        reasons = []
        if recent >= 50:
            reasons.append(_reason("recent_activity", "Recent activity", f"Recent change activity is elevated ({recent:.1f}/100).", "warning", {"score": round(recent, 4)}))
        if risk and risk.risk_score >= 50:
            reasons.append(_reason("structural_risk", "Structural risk", f"Deterministic risk is {risk.risk_score:.1f}/100.", "warning", {"score": risk.risk_score}))
        trends.append(HotspotTrend(path, current, historical, risk.risk_score if risk else None, recent, trend_name, reasons))
    return sorted(trends, key=lambda item: (-item.current_hotspot_score, item.path))


def _recent_files(features: Dict[str, object]) -> List[str]:
    candidates = [(getattr(item, "git_days_since_last_change", None), path) for path, item in features.items()]
    return [path for days, path in sorted(candidates, key=lambda item: (item[0] is None, item[0] or 0, item[1])) if days is not None]


def _conflicts(risks: Dict[str, FileRisk], features: Dict[str, object]) -> List[str]:
    return sorted(path for path, risk in risks.items() if risk.risk_score >= 50 and (getattr(features.get(path), "git_historical_hotspot_score", None) or 0) < 40)


def _reasons(feature: object, risk: Optional[FileRisk], prediction: Optional[MLPrediction]) -> List[IntelligenceReason]:
    reasons = []
    if risk:
        for item in risk.factors[:4]:
            if item.contribution >= 5:
                reasons.append(_reason(f"risk_{item.name}", "Deterministic risk factor", item.explanation, "warning", {"contribution": item.contribution, "value": item.value}))
    if getattr(feature, "dependent_count", 0) >= 5:
        reasons.append(_reason("many_dependents", "Dependency reach", f"{feature.dependent_count} files depend on this file.", "warning", {"dependent_count": feature.dependent_count}))
    if prediction and prediction.probability is not None and prediction.probability >= 0.7:
        reasons.append(_reason("ml_future_change", "ML change likelihood", f"The optional model estimates {prediction.probability:.2f} probability of a future change.", "info", {"probability": prediction.probability}))
    return reasons


def _action(risk: Optional[FileRisk], feature: object, recent_activity: float) -> str:
    if getattr(feature, "dependent_count", 0) >= 5:
        return "review_dependencies"
    if recent_activity >= 0.5:
        return "inspect_recent_changes"
    if risk and risk.risk_score >= 50:
        return "refactor_complexity"
    if risk and risk.risk_score >= 25:
        return "monitor"
    return "no_immediate_action"


def _recent_activity(feature: object) -> float:
    recent = getattr(feature, "git_recent_churn", None)
    frequency = getattr(feature, "git_change_frequency", None)
    if recent is None and frequency is None:
        return 0.0
    return min(1.0, 0.7 * _cap_ratio(recent or 0, 500) + 0.3 * _cap_ratio(frequency or 0, 12))


def _walk(adjacency: Dict[str, Set[str]], start: str, max_depth: Optional[int]) -> Set[str]:
    found: Set[str] = set()
    queue = deque([(start, 0)])
    while queue:
        node, depth = queue.popleft()
        if max_depth is not None and depth >= max_depth:
            continue
        for neighbor in sorted(adjacency.get(node, set())):
            if neighbor not in found:
                found.add(neighbor)
                queue.append((neighbor, depth + 1))
    return found


def _reason(code: str, title: str, detail: str, severity: str, evidence: Dict[str, object]) -> IntelligenceReason:
    return IntelligenceReason(code, title, detail, severity, evidence)


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/")


def _cap_ratio(value: object, cap: float) -> float:
    try:
        return min(1.0, max(0.0, float(value) / cap))
    except (TypeError, ValueError):
        return 0.0


def _priority_level(score: float) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"

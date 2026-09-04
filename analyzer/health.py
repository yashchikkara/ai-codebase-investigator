"""Repository health score and technical debt indicators for V0.7."""

from __future__ import annotations

from typing import List, Tuple

from .models import AnalysisResult, HealthDimension, RepositoryHealth, TechnicalDebtIndicator

HEALTH_SCHEMA_VERSION = "0.7"
COMPLEXITY_THRESHOLD_HIGH = 15.0
COMPLEXITY_THRESHOLD_CRITICAL = 25.0
CHURN_THRESHOLD_HIGH = 200
LOC_LARGE_FILE = 500
LOC_HUGE_FILE = 1000


def build_health(result: AnalysisResult) -> RepositoryHealth:
    """Compute an explainable repository health score from existing signals."""

    dimensions: List[HealthDimension] = []
    risk_score = result.risk.repository_risk_score if result.risk else 50.0
    dimensions.append(_dimension(
        "structural_risk",
        100.0 - risk_score,
        f"Repository structural risk is {risk_score:.1f}/100; lower risk improves health.",
    ))

    complexities = [m.cyclomatic_complexity for m in result.metrics]
    avg_complexity = sum(complexities) / len(complexities) if complexities else 1.0
    complexity_health = 100.0 - min(100.0, (avg_complexity / COMPLEXITY_THRESHOLD_CRITICAL) * 100.0)
    dimensions.append(_dimension(
        "complexity",
        complexity_health,
        f"Average cyclomatic complexity is {avg_complexity:.1f}; files above {COMPLEXITY_THRESHOLD_HIGH:.0f} are concerning.",
    ))

    feature_files = result.features.files if result.features else []
    dependent_counts = [f.dependent_count for f in feature_files]
    max_dependents = max(dependent_counts, default=0)
    dependency_health = 100.0 * (1.0 - min(1.0, max_dependents / max(1, len(feature_files))))
    dimensions.append(_dimension(
        "dependency_concentration",
        dependency_health,
        f"The most depended-on file has {max_dependents} dependents across {len(feature_files)} analyzed files.",
    ))

    if result.git_history and result.git_history.available:
        recent_churn_values = [h.recent_churn for h in result.git_history.files.values()]
        avg_recent_churn = sum(recent_churn_values) / len(recent_churn_values) if recent_churn_values else 0.0
        churn_health = 100.0 - min(100.0, (avg_recent_churn / CHURN_THRESHOLD_HIGH) * 100.0)
        churn_note = f"Average recent churn is {avg_recent_churn:.0f} lines per tracked file."
    else:
        churn_health = 50.0
        churn_note = "Git history is unavailable; change stability is represented as neutral."
    dimensions.append(_dimension("change_stability", churn_health, churn_note))

    hotspot_count = result.risk.hotspot_count if result.risk else 0
    analyzed_count = result.risk.analyzed_file_count if result.risk else max(1, len(feature_files))
    hotspot_health = 100.0 * (1.0 - min(1.0, (hotspot_count / max(1, analyzed_count)) * 3.0))
    dimensions.append(_dimension(
        "hotspot_concentration",
        hotspot_health,
        f"{hotspot_count} maintenance hotspots were found out of {analyzed_count} risk-scored files.",
    ))

    source_files = [
        f for f in feature_files
        if not f.is_test_file and not f.is_generated_file and not f.is_configuration_file and f.language != "Unknown"
    ]
    large_files = [f for f in source_files if f.lines_of_code >= LOC_LARGE_FILE]
    size_health = 100.0 * (1.0 - min(1.0, len(large_files) / max(1, len(source_files))))
    dimensions.append(_dimension(
        "file_size",
        size_health,
        f"{len(large_files)} source files exceed {LOC_LARGE_FILE} lines.",
    ))

    weights = {
        "structural_risk": 0.25,
        "complexity": 0.20,
        "dependency_concentration": 0.15,
        "change_stability": 0.15,
        "hotspot_concentration": 0.15,
        "file_size": 0.10,
    }
    score = round(sum(weights[d.name] * d.score for d in dimensions), 2)
    positives, negatives = _narratives(dimensions, result)
    recommendations = _health_recommendations(dimensions, result)

    return RepositoryHealth(
        schema_version=HEALTH_SCHEMA_VERSION,
        score=score,
        label=_health_label(score),
        dimensions=dimensions,
        positives=positives,
        negatives=negatives,
        recommendations=recommendations,
    )


def build_tech_debt(result: AnalysisResult) -> List[TechnicalDebtIndicator]:
    """Produce deterministic technical debt indicators from analysis signals."""

    indicators: List[TechnicalDebtIndicator] = []
    feature_files = result.features.files if result.features else []

    complex_files = [f for f in feature_files if f.cyclomatic_complexity >= COMPLEXITY_THRESHOLD_HIGH]
    if complex_files:
        avg_complexity = sum(f.cyclomatic_complexity for f in complex_files) / len(complex_files)
        indicators.append(TechnicalDebtIndicator(
            name="high_complexity",
            level="CRITICAL" if avg_complexity >= COMPLEXITY_THRESHOLD_CRITICAL else "HIGH",
            evidence=[
                f"{len(complex_files)} files exceed complexity threshold {COMPLEXITY_THRESHOLD_HIGH:.0f}",
                f"Average complexity in flagged files: {avg_complexity:.1f}",
            ],
            files=[f.relative_path for f in sorted(complex_files, key=lambda item: (-item.cyclomatic_complexity, item.relative_path))[:10]],
        ))

    large_files = [f for f in feature_files if f.lines_of_code >= LOC_LARGE_FILE]
    if large_files:
        huge_count = sum(f.lines_of_code >= LOC_HUGE_FILE for f in large_files)
        indicators.append(TechnicalDebtIndicator(
            name="large_files",
            level="CRITICAL" if huge_count else "HIGH" if len(large_files) > 5 else "MODERATE",
            evidence=[
                f"{len(large_files)} files exceed {LOC_LARGE_FILE} lines",
                f"{huge_count} files exceed {LOC_HUGE_FILE} lines",
            ],
            files=[f.relative_path for f in sorted(large_files, key=lambda item: (-item.lines_of_code, item.relative_path))[:10]],
        ))

    central_files = [f for f in feature_files if f.dependent_count >= 8]
    if central_files:
        indicators.append(TechnicalDebtIndicator(
            name="dependency_concentration",
            level="HIGH" if len(central_files) > 3 else "MODERATE",
            evidence=[f"{len(central_files)} files have 8 or more dependents", "Changes here can propagate broadly."],
            files=[f.relative_path for f in sorted(central_files, key=lambda item: (-item.dependent_count, item.relative_path))[:10]],
        ))

    if result.git_history and result.git_history.available:
        high_churn = [
            path for path, history in result.git_history.files.items()
            if history.recent_churn >= CHURN_THRESHOLD_HIGH
        ]
        if high_churn:
            indicators.append(TechnicalDebtIndicator(
                name="high_churn",
                level="HIGH" if len(high_churn) > 3 else "MODERATE",
                evidence=[f"{len(high_churn)} files have recent churn of at least {CHURN_THRESHOLD_HIGH} lines"],
                files=sorted(high_churn[:10]),
            ))

    if result.risk and result.risk.hotspot_count:
        hotspots = [item.path for item in result.risk.files if item.hotspot_category == "maintenance-hotspot"]
        indicators.append(TechnicalDebtIndicator(
            name="maintenance_hotspots",
            level="CRITICAL" if len(hotspots) > 5 else "HIGH",
            evidence=[f"{len(hotspots)} files combine structural and activity/dependency risk signals"],
            files=hotspots[:10],
        ))

    if not indicators:
        indicators.append(TechnicalDebtIndicator(
            name="low_debt",
            level="LOW",
            evidence=["No significant technical debt indicators detected from current measurable signals."],
            files=[],
        ))
    return indicators


def _dimension(name: str, score: float, note: str) -> HealthDimension:
    bounded = round(max(0.0, min(100.0, score)), 2)
    return HealthDimension(name=name, score=bounded, label=_dimension_label(bounded), note=note)


def _dimension_label(score: float) -> str:
    if score >= 75:
        return "GOOD"
    if score >= 50:
        return "FAIR"
    if score >= 25:
        return "POOR"
    return "CRITICAL"


def _health_label(score: float) -> str:
    if score >= 80:
        return "Healthy"
    if score >= 60:
        return "Fair"
    if score >= 40:
        return "Needs Attention"
    return "At Risk"


def _narratives(dimensions: List[HealthDimension], result: AnalysisResult) -> Tuple[List[str], List[str]]:
    positives = [f"Strong {d.name.replace('_', ' ')} ({d.score:.0f}/100)" for d in dimensions if d.score >= 75]
    negatives = [f"Weak {d.name.replace('_', ' ')} ({d.score:.0f}/100): {d.note}" for d in dimensions if d.score < 40]
    if result.risk and result.risk.high_risk_file_count:
        negatives.append(f"{result.risk.high_risk_file_count} files are high or critical risk.")
    if result.risk and result.risk.hotspot_count == 0:
        positives.append("No maintenance hotspots detected.")
    return positives, negatives


def _health_recommendations(dimensions: List[HealthDimension], result: AnalysisResult) -> List[str]:
    recommendations: List[str] = []
    weak = sorted(dimensions, key=lambda d: d.score)
    for dimension in weak[:3]:
        if dimension.score >= 60:
            continue
        if dimension.name == "structural_risk":
            recommendations.append("Start with the top risk files and address their highest-contributing risk factors.")
        elif dimension.name == "complexity":
            recommendations.append("Refactor the most complex files by extracting smaller functions and reducing nesting.")
        elif dimension.name == "dependency_concentration":
            recommendations.append("Review highly connected modules before modifying their public interfaces.")
        elif dimension.name == "change_stability":
            recommendations.append("Inspect frequently changed files with high churn for regression-prone behavior.")
        elif dimension.name == "hotspot_concentration":
            recommendations.append("Prioritize maintenance hotspots because multiple independent signals overlap there.")
        elif dimension.name == "file_size":
            recommendations.append("Split large source files around cohesive responsibilities.")
    if result.quality and result.quality.likely_untested:
        recommendations.append("Add tests around complex source files with no obvious matching test file.")
    if not recommendations:
        recommendations.append("No urgent health action was detected; continue monitoring complexity, churn, and dependency reach.")
    return recommendations

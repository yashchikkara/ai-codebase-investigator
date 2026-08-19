"""Deterministic and explainable code-risk analysis for V0.4.

The scorer uses capped domain normalization instead of comparing a file only
with its neighbors. This keeps a lone complex file risky, while preventing raw
LOC or churn values from overwhelming the other signals. Git factors are
renormalized out when history is unavailable rather than being invented.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .models import FileFeatureVector, FileRisk, FeatureSet, RiskAnalysis, RiskFactor

RISK_SCHEMA_VERSION = "0.4"

# These caps are intentionally interpretable maintenance thresholds, not
# repository-specific statistics. Values above a cap are still significant,
# but receive no unlimited score advantage.
CAPS = {
    "lines_of_code": 1000.0,
    "complexity": 20.0,
    "nesting": 10.0,
    "dependencies": 10.0,
    "dependents": 10.0,
    "centrality": 1.0,
    "churn": 1000.0,
    "recent_churn": 500.0,
    "change_frequency": 12.0,
}

# Static structure is weighted with evolution and dependency importance. The
# weights sum to 1.0, and unavailable Git factors are removed and rebalanced.
WEIGHTS = {
    "complexity": 0.18,
    "nesting": 0.12,
    "lines_of_code": 0.08,
    "dependencies": 0.10,
    "dependents": 0.12,
    "centrality": 0.10,
    "churn": 0.12,
    "recent_churn": 0.12,
    "change_frequency": 0.06,
}


def analyze_risk(features: FeatureSet) -> RiskAnalysis:
    """Return deterministic file and repository risk from a feature set."""
    file_risks = [_score_file(file_feature) for file_feature in features.files]
    file_risks.sort(key=lambda item: (-item.risk_score, item.path))

    scores = [item.risk_score for item in file_risks]
    average_score = sum(scores) / len(scores) if scores else 0.0
    upper_score = _percentile(scores, 0.90) if scores else 0.0
    hotspot_count = sum(1 for item in file_risks if item.hotspot_category == "maintenance-hotspot")
    hotspot_proportion = hotspot_count / len(file_risks) if file_risks else 0.0

    # Average risk captures broad maintenance burden, the upper percentile
    # captures a tail of difficult files, and hotspot proportion prevents a
    # single outlier from defining the whole repository.
    repository_score = _round_score(
        0.55 * average_score + 0.30 * upper_score + 0.15 * (hotspot_proportion * 100.0)
    )
    high_risk_count = sum(item.risk_level in {"HIGH", "CRITICAL"} for item in file_risks)
    critical_count = sum(item.risk_level == "CRITICAL" for item in file_risks)

    return RiskAnalysis(
        schema_version=RISK_SCHEMA_VERSION,
        files=file_risks,
        repository_risk_score=repository_score,
        repository_risk_level=risk_level(repository_score),
        analyzed_file_count=len(file_risks),
        high_risk_file_count=high_risk_count,
        critical_file_count=critical_count,
        hotspot_count=hotspot_count,
        top_risk_files=[item.path for item in file_risks[:10]],
    )


def risk_level(score: float) -> str:
    """Map a bounded score to an explicit, stable risk level."""
    bounded_score = max(0.0, min(100.0, float(score)))
    if bounded_score < 25.0:
        return "LOW"
    if bounded_score < 50.0:
        return "MEDIUM"
    if bounded_score < 75.0:
        return "HIGH"
    return "CRITICAL"


def _score_file(file_feature: FileFeatureVector) -> FileRisk:
    available_git = file_feature.git_history_available
    raw_values: Dict[str, Optional[float]] = {
        "complexity": _safe_number(file_feature.cyclomatic_complexity),
        "nesting": _safe_number(file_feature.max_nesting_depth),
        "lines_of_code": _safe_number(file_feature.lines_of_code),
        "dependencies": _safe_number(file_feature.dependency_count),
        "dependents": _safe_number(file_feature.dependent_count),
        "centrality": _safe_number(max(file_feature.degree_centrality, file_feature.betweenness_centrality)),
        "churn": _safe_number(file_feature.git_churn if available_git else None),
        "recent_churn": _safe_number(file_feature.git_recent_churn if available_git else None),
        "change_frequency": _safe_number(file_feature.git_change_frequency if available_git else None),
    }

    active_weights = {name: weight for name, weight in WEIGHTS.items() if raw_values[name] is not None}
    total_weight = sum(active_weights.values())
    factors: List[RiskFactor] = []
    for name, weight in active_weights.items():
        normalized = _normalize(name, raw_values[name] or 0.0)
        contribution = (weight / total_weight) * normalized * 100.0 if total_weight else 0.0
        factors.append(
            RiskFactor(
                name=name,
                value=round(normalized, 6),
                contribution=round(contribution, 4),
                explanation=_factor_explanation(name, raw_values[name] or 0.0, normalized),
            )
        )

    factors.sort(key=lambda item: (-item.contribution, item.name))
    score = _round_score(sum(item.contribution for item in factors))
    hotspot_score, hotspot_category = _hotspot(raw_values)
    reasons = [factor.explanation for factor in factors if factor.contribution >= 5.0]
    if not reasons and factors:
        reasons = [factors[0].explanation]

    return FileRisk(
        path=file_feature.relative_path,
        risk_score=score,
        risk_level=risk_level(score),
        hotspot_score=hotspot_score,
        hotspot_category=hotspot_category,
        factors=factors,
        reasons=reasons,
    )


def _normalize(name: str, value: float) -> float:
    cap = CAPS[name]
    value = max(0.0, float(value))
    if name == "complexity":
        value = max(0.0, value - 1.0)
        cap -= 1.0
    if name in {"lines_of_code", "churn", "recent_churn"}:
        # Log scaling keeps very large repositories bounded without making
        # modest changes disappear entirely.
        return min(1.0, math.log1p(value) / math.log1p(cap))
    return min(1.0, value / cap)


def _hotspot(values: Dict[str, Optional[float]]) -> Tuple[float, str]:
    complexity = _normalize("complexity", values["complexity"] or 0.0)
    evolution_values = [
        _normalize("churn", values["churn"] or 0.0),
        _normalize("recent_churn", values["recent_churn"] or 0.0),
        _normalize("change_frequency", values["change_frequency"] or 0.0),
    ]
    dependency = max(
        _normalize("dependencies", values["dependencies"] or 0.0),
        _normalize("dependents", values["dependents"] or 0.0),
        _normalize("centrality", values["centrality"] or 0.0),
    )
    evolution = sum(evolution_values) / len(evolution_values) if any(evolution_values) else 0.0
    score = _round_score(100.0 * (0.35 * complexity + 0.35 * evolution + 0.30 * dependency))

    signal_count = sum(
        signal >= 0.5 for signal in (complexity, evolution, dependency)
    )
    if score >= 55.0 and signal_count >= 2:
        category = "maintenance-hotspot"
    elif complexity >= 0.5 and evolution < 0.25:
        category = "complex"
    elif evolution >= 0.5 and complexity < 0.5:
        category = "volatile"
    elif dependency >= 0.5:
        category = "dependency-critical"
    else:
        category = "stable"
    return score, category


def _factor_explanation(name: str, raw_value: float, normalized: float) -> str:
    labels = {
        "complexity": "high cyclomatic complexity",
        "nesting": "deep nesting",
        "lines_of_code": "large amount of code",
        "dependencies": "many dependencies",
        "dependents": "many dependents",
        "centrality": "high dependency centrality",
        "churn": "high historical churn",
        "recent_churn": "high recent churn",
        "change_frequency": "frequent historical changes",
    }
    label = labels[name]
    if normalized >= 0.75:
        strength = "very"
    elif normalized >= 0.5:
        strength = "high"
    elif normalized >= 0.25:
        strength = "moderate"
    else:
        strength = "low"
    return f"{strength} {label} ({_format_number(raw_value)})"


def _safe_number(value: object) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(0.0, number)


def _percentile(values: Sequence[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _round_score(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 4)


def _format_number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")

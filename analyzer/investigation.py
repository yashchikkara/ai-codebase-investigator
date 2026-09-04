"""Deterministic file investigation workflow for V0.8."""

from __future__ import annotations

from typing import List

from .intelligence import impact_analysis
from .models import AnalysisResult, FileInvestigation, InvestigationStep

INVESTIGATION_SCHEMA_VERSION = "0.8"


def investigate_file(result: AnalysisResult, target_path: str) -> FileInvestigation:
    """Produce a structured investigation for one repository file."""

    path = target_path.replace("\\", "/")
    feature_by_path = {f.relative_path: f for f in (result.features.files if result.features else [])}
    risk_by_path = {f.path: f for f in (result.risk.files if result.risk else [])}
    priority_by_path = {p.path: p for p in (result.intelligence.priorities if result.intelligence else [])}
    feature = feature_by_path.get(path)
    risk = risk_by_path.get(path)
    priority = priority_by_path.get(path)

    if feature is None:
        return FileInvestigation(
            schema_version=INVESTIGATION_SCHEMA_VERSION,
            path=path,
            warnings=[f"File '{path}' was not found in the analyzed repository."],
        )

    impact = impact_analysis(result, path)
    steps = [
        _importance_step(feature),
        InvestigationStep(
            question="What depends on this file?",
            answer=f"{len(impact.direct_dependents)} direct and {len(impact.transitive_dependents)} transitive dependents.",
            evidence=_limited_list("Direct dependents", impact.direct_dependents) + _limited_list("Transitive dependents", impact.transitive_dependents),
            severity="warning" if len(impact.transitive_dependents) >= 5 else "info",
        ),
        InvestigationStep(
            question="What does this file depend on?",
            answer=f"{len(impact.direct_dependencies)} direct and {len(impact.transitive_dependencies)} transitive dependencies.",
            evidence=_limited_list("Direct dependencies", impact.direct_dependencies) + _limited_list("Transitive dependencies", impact.transitive_dependencies),
            severity="info",
        ),
        _risk_step(risk),
        _activity_step(feature),
        InvestigationStep(
            question="What could be affected if it changes?",
            answer=f"{len(impact.affected_files)} files are in the affected set.",
            evidence=[
                f"Impact score: {impact.impact_score:.1f}/100",
                f"Dependency reach: {len(impact.transitive_dependents)} transitive dependents",
                *_limited_list("Affected files", impact.affected_files),
            ],
            severity="critical" if len(impact.affected_files) > 10 else "warning" if impact.affected_files else "info",
        ),
        _first_action_step(priority, risk, feature),
    ]

    return FileInvestigation(
        schema_version=INVESTIGATION_SCHEMA_VERSION,
        path=path,
        steps=steps,
        recommended_actions=_recommended_actions(priority, risk, feature),
        warnings=list(impact.warnings),
    )


def _importance_step(feature: object) -> InvestigationStep:
    evidence: List[str] = []
    if getattr(feature, "is_entry_point", False):
        evidence.append("Likely entry point based on filename.")
    if getattr(feature, "dependent_count", 0) >= 5:
        evidence.append(f"{feature.dependent_count} files depend on it.")
    if getattr(feature, "degree_centrality", 0.0) >= 0.3:
        evidence.append(f"Dependency centrality is {feature.degree_centrality:.3f}.")
    if getattr(feature, "is_test_file", False):
        evidence.append("This file is classified as a test file.")
    if getattr(feature, "is_configuration_file", False):
        evidence.append("This file is classified as configuration.")
    if not evidence:
        evidence.append("No strong entry-point or dependency-centrality signal was detected.")
    return InvestigationStep(
        question="Why does this file matter?",
        answer=" ".join(evidence),
        evidence=evidence,
        severity="warning" if getattr(feature, "dependent_count", 0) >= 5 or getattr(feature, "is_entry_point", False) else "info",
    )


def _risk_step(risk: object) -> InvestigationStep:
    if risk is None:
        return InvestigationStep(
            question="Is this file risky?",
            answer="Risk data is unavailable for this file.",
            evidence=["No deterministic file-risk record was found."],
        )
    evidence = [
        f"Risk score: {risk.risk_score:.1f}/100 ({risk.risk_level}).",
        f"Hotspot category: {risk.hotspot_category}.",
        *[f"{factor.name}: {factor.explanation} (contribution {factor.contribution:.1f})" for factor in risk.factors[:5]],
    ]
    return InvestigationStep(
        question="Is this file risky?",
        answer=f"Risk is {risk.risk_level} at {risk.risk_score:.1f}/100.",
        evidence=evidence,
        severity="critical" if risk.risk_level == "CRITICAL" else "warning" if risk.risk_level == "HIGH" else "info",
    )


def _activity_step(feature: object) -> InvestigationStep:
    evidence = []
    if getattr(feature, "git_history_available", False):
        evidence.extend([
            f"Commit count: {getattr(feature, 'git_commit_count', None)}",
            f"Recent churn: {getattr(feature, 'git_recent_churn', None)} lines",
            f"Historical churn: {getattr(feature, 'git_churn', None)} lines",
            f"Change frequency: {getattr(feature, 'git_change_frequency', None)} per year",
            f"Days since last change: {getattr(feature, 'git_days_since_last_change', None)}",
        ])
    else:
        evidence.append("Git history is unavailable for this file.")
    recent_churn = getattr(feature, "git_recent_churn", None) or 0
    return InvestigationStep(
        question="Has this file been changing frequently?",
        answer="Recent churn is elevated." if recent_churn >= 200 else "No elevated recent churn signal was detected.",
        evidence=evidence,
        severity="warning" if recent_churn >= 200 else "info",
    )


def _first_action_step(priority: object, risk: object, feature: object) -> InvestigationStep:
    evidence: List[str] = []
    if priority:
        evidence.append(f"Priority score: {priority.priority_score:.1f}/100 ({priority.priority_level}).")
        evidence.append(f"Recommended action: {priority.recommended_action.replace('_', ' ')}.")
        evidence.extend(reason.detail for reason in priority.reasons[:3])
    if risk and risk.risk_score >= 50:
        evidence.append("Risk score is high enough to inspect the largest contributing factors first.")
    if getattr(feature, "dependent_count", 0) >= 5:
        evidence.append("Review dependent files before changing public behavior.")
    if not evidence:
        evidence.append("No immediate inspection priority was detected.")
    return InvestigationStep(
        question="What should a developer inspect first?",
        answer=priority.recommended_action.replace("_", " ").capitalize() if priority else "Review file risk and dependency usage.",
        evidence=evidence,
        severity="warning" if priority and priority.priority_level in {"HIGH", "CRITICAL"} else "info",
    )


def _recommended_actions(priority: object, risk: object, feature: object) -> List[str]:
    actions: List[str] = []
    if priority:
        action = priority.recommended_action
        if action == "review_dependencies":
            actions.append("Review direct and transitive dependents before modifying this file.")
        elif action == "inspect_recent_changes":
            actions.append("Review recent commits and churn before adding more changes.")
        elif action == "refactor_complexity":
            actions.append("Refactor complexity in small steps and protect behavior with tests.")
        elif action == "monitor":
            actions.append("Monitor this file for rising risk or activity.")
    if risk and risk.risk_level in {"HIGH", "CRITICAL"}:
        actions.append("Address the highest-contributing risk factors listed above.")
    if getattr(feature, "dependent_count", 0) >= 5:
        actions.append("Check callers for compatibility risk.")
    if not actions:
        actions.append("No immediate action required from current measurable signals.")
    return actions


def _limited_list(label: str, items: List[str], limit: int = 8) -> List[str]:
    if not items:
        return [f"{label}: none"]
    extra = f" (+{len(items) - limit} more)" if len(items) > limit else ""
    return [f"{label}: {', '.join(items[:limit])}{extra}"]

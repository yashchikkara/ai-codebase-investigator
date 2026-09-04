"""Code quality intelligence for V0.7/V0.8."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Set

from .models import AnalysisResult, QualityIntelligence, QualityIssue, Recommendation

QUALITY_SCHEMA_VERSION = "0.7"
TEST_DIR_NAMES = {"tests", "test", "__tests__", "spec", "specs", "test_suite"}
COMPLEXITY_HIGH = 15
LOC_LARGE = 500
DEPENDENT_HIGH = 8
RECENT_CHURN_HIGH = 200


def build_quality_intelligence(result: AnalysisResult) -> QualityIntelligence:
    """Produce ranked, measurable quality concerns from analyzer signals."""

    feature_files = result.features.files if result.features else []
    test_files: List[str] = []
    source_files: List[str] = []
    test_directories: Set[str] = set()

    for file_feature in feature_files:
        if file_feature.is_test_file:
            test_files.append(file_feature.relative_path)
            for index, part in enumerate(file_feature.relative_path.split("/")):
                if part.lower() in TEST_DIR_NAMES:
                    test_directories.add("/".join(file_feature.relative_path.split("/")[: index + 1]))
                    break
        elif not file_feature.is_generated_file and not file_feature.is_configuration_file and file_feature.language != "Unknown":
            source_files.append(file_feature.relative_path)

    likely_untested = _find_likely_untested(source_files, test_files, feature_files)
    issues = _quality_issues(result, likely_untested)
    recommendations = _recommendations(issues)

    return QualityIntelligence(
        schema_version=QUALITY_SCHEMA_VERSION,
        test_files=len(test_files),
        source_files=len(source_files),
        total_files=len(feature_files),
        test_source_ratio=round(len(test_files) / len(source_files), 4) if source_files else 0.0,
        test_directories=sorted(test_directories),
        likely_untested=sorted(likely_untested[:20]),
        issues=issues,
        recommendations=recommendations,
    )


def _quality_issues(result: AnalysisResult, likely_untested: List[str]) -> List[QualityIssue]:
    feature_files = result.features.files if result.features else []
    risk_files = result.risk.files if result.risk else []
    issues: List[QualityIssue] = []

    high_complexity = [f for f in feature_files if f.cyclomatic_complexity >= COMPLEXITY_HIGH]
    if high_complexity:
        files = [f.relative_path for f in sorted(high_complexity, key=lambda f: (-f.cyclomatic_complexity, f.relative_path))[:10]]
        issues.append(QualityIssue(
            code="high_complexity",
            title="High complexity files",
            severity=_severity(len(high_complexity), 1, 5),
            score=_score(len(high_complexity), 8),
            evidence=[f"{len(high_complexity)} files have cyclomatic complexity at or above {COMPLEXITY_HIGH}."],
            files=files,
            recommendation="Refactor the highest-complexity files first and add focused tests around the changed paths.",
        ))

    large_files = [f for f in feature_files if f.lines_of_code >= LOC_LARGE]
    if large_files:
        files = [f.relative_path for f in sorted(large_files, key=lambda f: (-f.lines_of_code, f.relative_path))[:10]]
        issues.append(QualityIssue(
            code="large_files",
            title="Large source files",
            severity=_severity(len(large_files), 2, 6),
            score=_score(len(large_files), 10),
            evidence=[f"{len(large_files)} files have at least {LOC_LARGE} lines of code."],
            files=files,
            recommendation="Split large files where cohesive responsibilities can be separated without changing behavior.",
        ))

    connected = [f for f in feature_files if f.dependent_count >= DEPENDENT_HIGH]
    if connected:
        files = [f.relative_path for f in sorted(connected, key=lambda f: (-f.dependent_count, f.relative_path))[:10]]
        issues.append(QualityIssue(
            code="dependency_critical",
            title="Dependency-critical modules",
            severity=_severity(len(connected), 1, 4),
            score=_score(len(connected), 6),
            evidence=[f"{len(connected)} files are depended on by at least {DEPENDENT_HIGH} other files."],
            files=files,
            recommendation="Review callers and compatibility before changing dependency-critical modules.",
        ))

    if result.git_history and result.git_history.available:
        churn = [path for path, h in result.git_history.files.items() if h.recent_churn >= RECENT_CHURN_HIGH]
        if churn:
            issues.append(QualityIssue(
                code="frequent_change",
                title="Frequently changed files",
                severity=_severity(len(churn), 2, 6),
                score=_score(len(churn), 10),
                evidence=[f"{len(churn)} files have recent churn of at least {RECENT_CHURN_HIGH} lines."],
                files=sorted(churn[:10]),
                recommendation="Inspect high-churn files for unstable responsibilities or missing regression tests.",
            ))

    hotspots = [item.path for item in risk_files if item.hotspot_category == "maintenance-hotspot"]
    if hotspots:
        issues.append(QualityIssue(
            code="maintenance_hotspot",
            title="Maintenance hotspots",
            severity=_severity(len(hotspots), 1, 5),
            score=_score(len(hotspots), 8),
            evidence=[f"{len(hotspots)} files combine strong complexity, dependency, or activity signals."],
            files=hotspots[:10],
            recommendation="Prioritize hotspots because multiple independent risk signals overlap there.",
        ))

    stale_hotspots = [
        item.path for item in risk_files
        if item.risk_score >= 50
        and (not result.features or (getattr(_feature(result, item.path), "git_days_since_last_change", None) or 999999) > 180)
    ]
    if stale_hotspots:
        issues.append(QualityIssue(
            code="stale_hotspot",
            title="Stale high-risk areas",
            severity=_severity(len(stale_hotspots), 2, 6),
            score=_score(len(stale_hotspots), 10),
            evidence=[f"{len(stale_hotspots)} high-risk files appear inactive for more than 180 days or lack recent Git data."],
            files=stale_hotspots[:10],
            recommendation="Review stale high-risk files before relying on them for new work.",
        ))

    if likely_untested:
        issues.append(QualityIssue(
            code="likely_untested_complexity",
            title="Likely untested complex files",
            severity=_severity(len(likely_untested), 3, 8),
            score=_score(len(likely_untested), 12),
            evidence=[f"{len(likely_untested)} non-trivial source files have no obvious matching test file."],
            files=likely_untested[:10],
            recommendation="Add tests around the highest-risk likely untested files.",
        ))

    issues.sort(key=lambda issue: (-issue.score, issue.code))
    return issues


def _recommendations(issues: List[QualityIssue]) -> List[Recommendation]:
    recommendations: List[Recommendation] = []
    for issue in issues[:8]:
        recommendations.append(Recommendation(
            code=f"recommend_{issue.code}",
            title=issue.title,
            priority=issue.severity,
            action=issue.recommendation,
            evidence=list(issue.evidence),
            files=list(issue.files[:5]),
        ))
    if not recommendations:
        recommendations.append(Recommendation(
            code="continue_monitoring",
            title="Continue monitoring",
            priority="LOW",
            action="No significant quality concern was detected from current measurable signals.",
            evidence=["No quality issue exceeded the configured thresholds."],
            files=[],
        ))
    return recommendations


def _find_likely_untested(source_files: List[str], test_files: List[str], feature_files: list) -> List[str]:
    tested_stems: Set[str] = set()
    for test_path in test_files:
        stem = Path(test_path).stem.lower()
        tested_stems.add(stem)
        for prefix in ("test_", "tests_"):
            if stem.startswith(prefix):
                tested_stems.add(stem[len(prefix):])
        for suffix in ("_test", "_spec"):
            if stem.endswith(suffix):
                tested_stems.add(stem[: -len(suffix)])

    complexity_map: Dict[str, int] = {
        f.relative_path: f.cyclomatic_complexity
        for f in feature_files
        if hasattr(f, "cyclomatic_complexity")
    }
    untested = []
    for source_path in source_files:
        stem = Path(source_path).stem.lower()
        filename = Path(source_path).name.lower()
        if stem in tested_stems:
            continue
        if any(filename in test_path.lower() or stem in test_path.lower() for test_path in test_files):
            continue
        if complexity_map.get(source_path, 1) >= 3:
            untested.append(source_path)
    return sorted(untested, key=lambda path: (-complexity_map.get(path, 0), path))


def _feature(result: AnalysisResult, path: str):
    if not result.features:
        return None
    return next((item for item in result.features.files if item.relative_path == path), None)


def _score(count: int, cap: int) -> float:
    return round(min(100.0, 100.0 * count / max(1, cap)), 2)


def _severity(count: int, high: int, critical: int) -> str:
    if count >= critical:
        return "CRITICAL"
    if count >= high:
        return "HIGH"
    return "MEDIUM"

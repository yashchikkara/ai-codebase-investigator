import json

from analyzer.cli import main
from analyzer.models import FileFeatureVector, FeatureSet, RepositoryFeatureVector
from analyzer.risk import analyze_risk, risk_level


def _file(name="app.py", **overrides):
    values = {
        "path": f"/tmp/{name}",
        "relative_path": name,
        "language": "Python",
        "extension": ".py",
        "file_type": "source",
    }
    values.update(overrides)
    return FileFeatureVector(**values)


def _features(*files):
    return FeatureSet(
        schema_version="0.3",
        repository=RepositoryFeatureVector(repository="/tmp/repo", total_files=len(files)),
        files=list(files),
    )


def test_one_low_risk_file_is_bounded_and_explainable():
    result = analyze_risk(_features(_file()))
    file_risk = result.files[0]

    assert result.analyzed_file_count == 1
    assert 0 <= file_risk.risk_score <= 100
    assert file_risk.risk_level == "LOW"
    assert file_risk.hotspot_category == "stable"
    assert file_risk.reasons


def test_high_complexity_file_has_a_specific_reason():
    result = analyze_risk(_features(_file(cyclomatic_complexity=20, max_nesting_depth=9)))
    file_risk = result.files[0]

    assert file_risk.risk_score > 0
    assert any("complexity" in reason for reason in file_risk.reasons)
    assert file_risk.hotspot_category in {"complex", "maintenance-hotspot"}


def test_high_churn_file_is_volatile():
    result = analyze_risk(
        _features(
            _file(
                git_history_available=True,
                git_churn=1000,
                git_recent_churn=500,
                git_change_frequency=12,
            )
        )
    )
    file_risk = result.files[0]

    assert file_risk.risk_score > 0
    assert file_risk.hotspot_category == "volatile"
    assert any("churn" in reason for reason in file_risk.reasons)


def test_dependency_centrality_is_explained():
    result = analyze_risk(
        _features(_file(dependent_count=10, degree_centrality=1.0, betweenness_centrality=1.0))
    )
    file_risk = result.files[0]

    assert file_risk.hotspot_category == "dependency-critical"
    assert any("dependents" in reason or "centrality" in reason for reason in file_risk.reasons)


def test_combined_complexity_churn_and_dependencies_is_hotspot():
    result = analyze_risk(
        _features(
            _file(
                cyclomatic_complexity=20,
                max_nesting_depth=10,
                dependent_count=10,
                degree_centrality=1.0,
                git_history_available=True,
                git_churn=1000,
                git_recent_churn=500,
                git_change_frequency=12,
            )
        )
    )
    file_risk = result.files[0]

    assert file_risk.hotspot_category == "maintenance-hotspot"
    assert file_risk.hotspot_score >= 55
    assert file_risk.risk_level in {"HIGH", "CRITICAL"}


def test_missing_git_history_does_not_invent_git_factors():
    result = analyze_risk(_features(_file(git_history_available=False, git_churn=999999)))
    file_risk = result.files[0]

    assert all(not factor.name.startswith("churn") for factor in file_risk.factors)
    assert all(not factor.name == "change_frequency" for factor in file_risk.factors)


def test_zero_and_identical_values_are_safe():
    result = analyze_risk(_features(_file("a.py"), _file("b.py")))

    assert [item.risk_score for item in result.files] == [0.0, 0.0]
    assert result.repository_risk_score == 0.0
    assert result.repository_risk_level == "LOW"
    assert result.hotspot_count == 0


def test_extreme_values_are_capped_and_scores_remain_bounded():
    result = analyze_risk(
        _features(
            _file(
                lines_of_code=10**9,
                cyclomatic_complexity=10**9,
                max_nesting_depth=10**9,
                dependency_count=10**9,
                dependent_count=10**9,
                degree_centrality=10**9,
                git_history_available=True,
                git_churn=10**9,
                git_recent_churn=10**9,
                git_change_frequency=10**9,
            )
        )
    )

    assert 0 <= result.files[0].risk_score <= 100
    assert 0 <= result.files[0].hotspot_score <= 100
    assert 0 <= result.repository_risk_score <= 100


def test_risk_level_boundaries_are_explicit():
    assert risk_level(0) == "LOW"
    assert risk_level(24.9999) == "LOW"
    assert risk_level(25) == "MEDIUM"
    assert risk_level(49.9999) == "MEDIUM"
    assert risk_level(50) == "HIGH"
    assert risk_level(74.9999) == "HIGH"
    assert risk_level(75) == "CRITICAL"
    assert risk_level(100) == "CRITICAL"


def test_repository_aggregation_and_top_order_are_deterministic():
    result = analyze_risk(
        _features(
            _file("low.py"),
            _file("high.py", cyclomatic_complexity=20, git_history_available=True, git_recent_churn=500),
            _file("medium.py", cyclomatic_complexity=10),
        )
    )

    assert result.top_risk_files[0] == "high.py"
    assert result.analyzed_file_count == 3
    assert result.repository_risk_score > 0
    assert result.repository_risk_level in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    assert result.files == analyze_risk(_features(
        _file("low.py"),
        _file("high.py", cyclomatic_complexity=20, git_history_available=True, git_recent_churn=500),
        _file("medium.py", cyclomatic_complexity=10),
    )).files


def test_risk_result_is_json_serializable():
    result = analyze_risk(_features(_file(cyclomatic_complexity=8)))

    json.dumps(result.to_dict())
    assert result.to_dict()["schema_version"] == "0.4"


def test_cli_json_includes_risk(tmp_path, capsys):
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    exit_code = main([str(tmp_path), "--json", "--no-git"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert exit_code == 0
    assert payload["risk"]["schema_version"] == "0.4"
    assert payload["risk"]["analyzed_file_count"] == 1


def test_cli_human_output_includes_risk_summary(tmp_path, capsys):
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    exit_code = main([str(tmp_path), "--no-git"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Repository Risk:" in output
    assert "Top Risky Files:" in output

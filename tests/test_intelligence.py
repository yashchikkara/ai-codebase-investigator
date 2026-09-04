import json

from analyzer.engine import Analyzer
from analyzer.intelligence import analyze_intelligence, impact_analysis


def test_intelligence_priorities_impact_and_serialization(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "pkg").mkdir()
    (repo_dir / "pkg" / "core.py").write_text("class Core:\n    def run(self):\n        return 1\n", encoding="utf-8")
    (repo_dir / "pkg" / "service.py").write_text("from pkg.core import Core\n\ndef run():\n    return Core().run()\n", encoding="utf-8")
    (repo_dir / "app.py").write_text("from pkg.service import run\n\ndef main():\n    return run()\n", encoding="utf-8")

    result = Analyzer(with_history=False, with_intelligence=True).analyze_repository(str(repo_dir))

    assert result.intelligence is not None
    assert result.intelligence.schema_version == "0.6"
    assert result.intelligence.priorities
    assert result.intelligence.priorities[0].path
    impact = impact_analysis(result, "pkg/core.py")
    assert "pkg/service.py" in impact.direct_dependents
    assert "app.py" in impact.transitive_dependents
    assert "app.py" in impact.affected_files
    assert any(reason.evidence for reason in result.intelligence.priorities[0].reasons) or result.intelligence.priorities[0].reasons == []
    json.dumps(result.to_dict())


def test_intelligence_handles_missing_git_and_unknown_impact(tmp_path):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    result = Analyzer(with_history=False, with_intelligence=True).analyze_repository(str(repo_dir))
    intelligence = analyze_intelligence(result, ["missing.py"])

    assert intelligence.warnings
    assert intelligence.impacts[0].warnings
    assert intelligence.hotspot_trends[0].trend == "insufficient_history"
    assert intelligence.recently_changed_files == []

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import Analyzer
from .git_history import DEFAULT_RECENT_DAYS
from .ml_dataset import build_historical_dataset, dataset_from_features, split_dataset
from .ml_model import BaselineRiskModel
from .dashboard_server import serve_dashboard
from .repository_loader import RepositoryLoader, RepositorySourceError, RepositorySourceInfo, user_payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Codebase Investigator")
    parser.add_argument("repository_path", help="Path to the repository to analyze")
    parser.add_argument("--json", action="store_true", help="Output analysis results as JSON")
    parser.add_argument("--output", help="Write JSON output to a file")
    parser.add_argument("--with-history", action="store_true", help="Include read-only Git history features")
    parser.add_argument("--no-git", action="store_true", help="Disable read-only Git history analysis")
    parser.add_argument("--recent-days", type=int, default=DEFAULT_RECENT_DAYS, help="Recent Git history window in days")
    parser.add_argument("--build-dataset", action="store_true", help="Build a leakage-aware historical ML dataset")
    parser.add_argument("--train-model", action="store_true", help="Train and save the baseline ML model")
    parser.add_argument("--evaluate-model", action="store_true", help="Evaluate a saved baseline ML model")
    parser.add_argument("--predict", action="store_true", help="Run predictions using a saved baseline ML model")
    parser.add_argument("--model-path", default=".aci-risk-model.pkl", help="Path for a saved ML model")
    parser.add_argument("--dataset-output", help="Optional path for the generated dataset JSON")
    parser.add_argument("--intelligence", action="store_true", help="Include deterministic developer intelligence")
    parser.add_argument("--prioritize", action="store_true", help="Print the intelligence priority queue")
    parser.add_argument("--impact", action="append", help="Analyze dependency impact for a relative file path")
    parser.add_argument("--recent-changes", action="store_true", help="Print recently changed files")
    parser.add_argument("--dashboard", action="store_true", help="Start the local developer intelligence dashboard")
    parser.add_argument("--host", default="127.0.0.1", help="Dashboard bind host")
    parser.add_argument("--port", type=int, default=8765, help="Dashboard bind port")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.dashboard:
            serve_dashboard(args.repository_path, host=args.host, port=args.port, no_git=args.no_git)
            return 0
        if args.build_dataset or args.train_model or args.evaluate_model:
            with RepositoryLoader().load(args.repository_path) as source:
                return _run_ml_command(args, source.path)

        with RepositoryLoader().load(args.repository_path) as source:
            wants_intelligence = args.intelligence or args.prioritize or args.recent_changes or bool(args.impact)
            result = Analyzer(with_history=not args.no_git, recent_days=args.recent_days, with_intelligence=wants_intelligence).analyze_repository(str(source.path))
            if args.impact or (wants_intelligence and result.intelligence is None):
                from .intelligence import analyze_intelligence
                result.intelligence = analyze_intelligence(result, args.impact)
            if args.predict:
                model = BaselineRiskModel.load(args.model_path)
                current_dataset = dataset_from_features(result.features)
                result.ml_predictions = [model.predict(row.relative_path, row.features) for row in current_dataset.rows]
            payload = user_payload(result, source.source_info)
    except (FileNotFoundError, NotADirectoryError, RepositorySourceError) as exc:
        print(f"Error: {exc}")
        return 2
    except Exception as exc:  # pragma: no cover - broad safety net
        print(f"Unexpected error: {exc}")
        return 1

    if args.json or args.output:
        if args.output:
            output_path = Path(args.output)
            output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    if result.intelligence is not None and (args.prioritize or args.recent_changes or args.impact):
        if args.prioritize:
            print("Priority Queue:")
            for index, item in enumerate(result.intelligence.priorities[:10], start=1):
                print(f"{index}. {item.path} - {item.priority_score:.1f} - {item.recommended_action}")
                for reason in item.reasons[:2]:
                    print(f"   - {reason.detail}")
        if args.recent_changes:
            print("Recently Changed:")
            for path in result.intelligence.recently_changed_files[:20]:
                print(f"- {path}")
        if args.impact:
            for impact in result.intelligence.impacts:
                print(f"Impact: {impact.target_path} ({impact.impact_score:.1f})")
                print(f"  Dependents: {', '.join(impact.transitive_dependents) or 'none'}")
        return 0

    print(f"Repository: {payload.get('repository', result.repository)}")
    print(f"Files: {result.file_count}")
    print(f"Languages: {sorted({entry.language for entry in result.files})}")
    print(f"Symbols: {result.total_symbols}")
    print(f"Classes: {result.total_classes}")
    print(f"Functions: {result.total_functions}")
    print(f"Dependencies: {result.graph.edge_count}")
    print(f"Graph nodes: {result.graph.node_count}")
    print(f"Parsing errors: {len(result.parsing_errors)}")
    if result.risk is not None:
        print(f"Repository Risk: {result.risk.repository_risk_level} ({result.risk.repository_risk_score:.1f})")
        print("Top Risky Files:")
        for index, file_risk in enumerate(result.risk.files[:5], start=1):
            print(f"{index}. {file_risk.path} - {file_risk.risk_score:.1f} - {file_risk.risk_level}")
            for reason in file_risk.reasons[:3]:
                print(f"   - {reason}")
    if result.warnings:
        print("Warnings:")
        for warning in result.warnings[:10]:
            print(f"  - {warning}")
    return 0


def _run_ml_command(args: argparse.Namespace, repository_path: str) -> int:
    dataset = build_historical_dataset(repository_path)
    if args.dataset_output:
        Path(args.dataset_output).write_text(json.dumps(dataset.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
    if args.build_dataset and not args.train_model and not args.evaluate_model:
        print(json.dumps(dataset.to_dict(), indent=2, sort_keys=True))
        return 0 if dataset.available else 3
    if not dataset.available:
        print(f"ML dataset unavailable: {dataset.message}")
        return 3

    if args.train_model:
        model = BaselineRiskModel()
        train_rows, test_rows = model.train(dataset)
        model.save(args.model_path)
        evaluation = model.evaluate(test_rows)
        print(json.dumps({
            "model_path": str(Path(args.model_path).resolve()),
            "train_rows": len(train_rows),
            "test_rows": len(test_rows),
            "evaluation": evaluation.to_dict(),
        }, indent=2, sort_keys=True))
        return 0

    model = BaselineRiskModel.load(args.model_path)
    train_rows, test_rows, message = split_dataset(dataset)
    if message:
        print(f"ML evaluation unavailable: {message}")
        return 3
    evaluation = model.evaluate(test_rows)
    print(json.dumps(evaluation.to_dict(), indent=2, sort_keys=True))
    return 0 if evaluation.available else 3

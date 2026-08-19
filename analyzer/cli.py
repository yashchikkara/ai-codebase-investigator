from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import Analyzer
from .git_history import DEFAULT_RECENT_DAYS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Codebase Investigator")
    parser.add_argument("repository_path", help="Path to the repository to analyze")
    parser.add_argument("--json", action="store_true", help="Output analysis results as JSON")
    parser.add_argument("--output", help="Write JSON output to a file")
    parser.add_argument("--with-history", action="store_true", help="Include read-only Git history features")
    parser.add_argument("--no-git", action="store_true", help="Disable read-only Git history analysis")
    parser.add_argument("--recent-days", type=int, default=DEFAULT_RECENT_DAYS, help="Recent Git history window in days")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        result = Analyzer(with_history=not args.no_git, recent_days=args.recent_days).analyze_repository(args.repository_path)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"Error: {exc}")
        return 2
    except Exception as exc:  # pragma: no cover - broad safety net
        print(f"Unexpected error: {exc}")
        return 1

    payload = result.to_dict()

    if args.json or args.output:
        if args.output:
            output_path = Path(args.output)
            output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    print(f"Repository: {result.repository}")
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

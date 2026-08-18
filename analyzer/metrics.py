from __future__ import annotations

from pathlib import Path
from typing import List

from .models import FileMetrics, ParseResult


def compute_metrics_for_file(path: str, parse_result: ParseResult) -> FileMetrics:
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""

    lines = text.splitlines()
    blank_lines = sum(1 for line in lines if line.strip() == "")
    comment_lines = sum(1 for line in lines if line.strip().startswith("#"))
    loc = sum(1 for line in lines if line.strip() and not line.strip().startswith("#"))
    function_count = len(parse_result.functions)
    class_count = len(parse_result.classes)
    complexity = max((item.complexity for item in parse_result.functions), default=1)
    max_nesting_depth = max((item.nesting_level for item in parse_result.functions), default=0)

    return FileMetrics(
        path=str(file_path),
        lines_of_code=loc,
        blank_lines=blank_lines,
        comment_lines=comment_lines,
        function_count=function_count,
        class_count=class_count,
        import_count=len(parse_result.imports),
        cyclomatic_complexity=complexity,
        max_nesting_depth=max_nesting_depth,
        language=parse_result.language,
    )

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from .models import ClassInfo, FunctionInfo, ImportInfo, ParseError, ParseResult, SymbolInfo


def parse_file(path: str) -> ParseResult:
    file_path = Path(path)
    language = detect_language(file_path)

    if language != "Python":
        return lightweight_parse(path, language)

    try:
        source = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ParseResult(
                path=str(file_path),
                language="Python",
                parsed=False,
                partial=False,
                errors=[ParseError(message=str(exc), source_file=str(file_path))],
            )

    try:
        tree = ast.parse(source, filename=str(file_path))
    except SyntaxError as exc:
        return ParseResult(
            path=str(file_path),
            language="Python",
            parsed=False,
            partial=False,
            errors=[ParseError(message=str(exc), line=exc.lineno, source_file=str(file_path))],
        )

    imports: List[ImportInfo] = []
    classes: List[ClassInfo] = []
    functions: List[FunctionInfo] = []
    symbols: List[SymbolInfo] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imported = extract_imports(node)
            imports.extend(imported)

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            class_info = build_class_info(node)
            class_info.source_file = str(file_path)
            classes.append(class_info)
            symbols.append(SymbolInfo(class_info.name, "class", class_info.lineno, str(file_path)))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method_info = build_function_info(child, parent_class=node.name)
                    method_info.source_file = str(file_path)
                    functions.append(method_info)
                    symbols.append(SymbolInfo(method_info.name, "method", method_info.lineno, str(file_path), class_info.name))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_info = build_function_info(node)
            func_info.source_file = str(file_path)
            functions.append(func_info)
            symbols.append(SymbolInfo(func_info.name, "function", func_info.lineno, str(file_path)))

    return ParseResult(
        path=str(file_path),
        language="Python",
        parsed=True,
        partial=False,
        imports=imports,
        classes=classes,
        functions=functions,
        symbols=symbols,
    )


def detect_language(path: Path) -> str:
    suffix = path.suffix.lower()
    mapping = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".ts": "TypeScript",
        ".tsx": "TypeScript",
        ".java": "Java",
        ".c": "C",
        ".h": "C",
        ".cpp": "C++",
        ".cc": "C++",
        ".cxx": "C++",
        ".go": "Go",
        ".rs": "Rust",
        ".cs": "C#",
        ".php": "PHP",
        ".rb": "Ruby",
        ".kt": "Kotlin",
        ".swift": "Swift",
        ".html": "HTML",
        ".htm": "HTML",
        ".css": "CSS",
        ".sql": "SQL",
        ".sh": "Shell",
        ".bash": "Shell",
        ".zsh": "Shell",
    }
    return mapping.get(suffix, "Unknown")


def extract_imports(node: ast.AST) -> List[ImportInfo]:
    imports: List[ImportInfo] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            imports.append(ImportInfo(module=alias.name, alias=alias.asname, line=getattr(node, "lineno", None), kind="import"))
    elif isinstance(node, ast.ImportFrom):
        module = node.module or ""
        for alias in node.names:
            imports.append(
                ImportInfo(
                    module=module,
                    imported_name=alias.name,
                    alias=alias.asname,
                    line=getattr(node, "lineno", None),
                    kind="from_import",
                )
            )
    return imports


def build_function_info(node: ast.FunctionDef | ast.AsyncFunctionDef, parent_class: Optional[str] = None) -> FunctionInfo:
    args = []
    for arg in node.args.args:
        args.append(arg.arg)
    for arg in node.args.kwonlyargs:
        args.append(arg.arg)
    if node.args.vararg:
        args.append(node.args.vararg.arg)
    if node.args.kwarg:
        args.append(node.args.kwarg.arg)

    decorators = [ast.unparse(dec) for dec in node.decorator_list]
    docstring = ast.get_docstring(node)
    return_annotation = ast.unparse(node.returns) if node.returns is not None else None

    return FunctionInfo(
        name=node.name,
        lineno=node.lineno,
        end_lineno=getattr(node, "end_lineno", None),
        args=args,
        decorators=decorators,
        return_annotation=return_annotation,
        docstring=docstring,
        is_method=parent_class is not None,
        parent_class=parent_class,
        nesting_level=estimate_max_nesting_depth(node),
        complexity=estimate_function_complexity(node),
        source_file=None,
    )


def build_class_info(node: ast.ClassDef) -> ClassInfo:
    methods = [child.name for child in node.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))]
    docstring = ast.get_docstring(node)
    bases = [ast.unparse(base) for base in node.bases]
    decorators = [ast.unparse(dec) for dec in node.decorator_list]
    return ClassInfo(
        name=node.name,
        lineno=node.lineno,
        end_lineno=getattr(node, "end_lineno", None),
        bases=bases,
        decorators=decorators,
        docstring=docstring,
        methods=methods,
        source_file=None,
    )


def estimate_function_complexity(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler, ast.IfExp, ast.BoolOp, ast.And, ast.Or)):
            complexity += 1
        if isinstance(child, ast.comprehension):
            complexity += 1
    return complexity


def estimate_max_nesting_depth(node: ast.AST) -> int:
    nested_types = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.With,
        ast.AsyncWith,
        ast.Try,
        ast.ExceptHandler,
        ast.IfExp,
    )

    def visit(child: ast.AST, depth: int) -> int:
        next_depth = depth + 1 if isinstance(child, nested_types) else depth
        child_depths = [visit(grandchild, next_depth) for grandchild in ast.iter_child_nodes(child)]
        return max([next_depth, *child_depths])

    return max((visit(child, 0) for child in ast.iter_child_nodes(node)), default=0)


def lightweight_parse(path: str, language: str) -> ParseResult:
    file_path = Path(path)
    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParseResult(
            path=str(file_path),
            language=language,
            parsed=False,
            partial=False,
            errors=[ParseError(message=str(exc), source_file=str(file_path))],
        )

    imports: List[ImportInfo] = []
    functions: List[FunctionInfo] = []
    classes: List[ClassInfo] = []
    patterns = [
        (r"^\s*(?:import|include)\s+([A-Za-z0-9_\.]+)", "import"),
        (r"^\s*(?:from)\s+([A-Za-z0-9_\.]+)\s+(?:import|include)\s+([A-Za-z0-9_\*]+)", "from_import"),
        (r"^\s*(?:class|struct)\s+([A-Za-z_][A-Za-z0-9_]*)", "class"),
        (r"^\s*(?:def|fn|function)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", "function"),
    ]

    for lineno, line in enumerate(content.splitlines(), start=1):
        for pattern, kind in patterns:
            match = re.match(pattern, line)
            if match:
                if kind == "import":
                    imports.append(ImportInfo(module=match.group(1), line=lineno, kind="import"))
                elif kind == "from_import":
                    imports.append(ImportInfo(module=match.group(1), imported_name=match.group(2), line=lineno, kind="from_import"))
                elif kind == "class":
                    classes.append(ClassInfo(name=match.group(1), lineno=lineno, source_file=str(file_path)))
                elif kind == "function":
                    functions.append(FunctionInfo(name=match.group(1), lineno=lineno, source_file=str(file_path)))
                break

    return ParseResult(
        path=str(file_path),
        language=language,
        parsed=False,
        partial=True,
        imports=imports,
        classes=classes,
        functions=functions,
        symbols=[SymbolInfo(item.name, "function" if isinstance(item, FunctionInfo) else "class", item.lineno, str(file_path)) for item in (functions + classes)],
        unsupported_reason=None,
    )

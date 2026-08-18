# AI Codebase Investigator

AI Codebase Investigator is a deterministic repository intelligence layer for static codebase analysis. It inspects an arbitrary software repository and produces structured data about files, symbols, dependencies, graph structure, and code metrics without executing repository code.

## What problem it solves

Modern engineering teams need a reliable way to understand a codebase before making changes, designing ML features, or building agentic tooling. This project provides a safe, deterministic foundation for that understanding by producing machine-consumable repository metadata and static analysis artifacts.

## Current V0.1 capabilities

This version focuses on the underlying repository intelligence layer:

- repository discovery and metadata
- recursive file scanning
- language detection
- Python AST parsing
- lightweight support for non-Python files
- symbol extraction
- import and dependency extraction
- dependency graph construction
- static code metrics
- JSON-serializable analysis results
- command-line reporting

## Architecture

The analysis pipeline is intentionally simple and structured:

Repository -> Repository Loader -> File Scanner -> Language Detection -> Source Parser -> Symbol Extraction -> Dependency Extraction -> Dependency Graph -> Code Metrics -> Analysis Result -> CLI / JSON output

This design supports future ML, agentic, and LLM-assisted layers without rewriting the data model.

## Installation

```bash
python -m venv .venv
. .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

## Usage

```bash
python -m analyzer .
python -m analyzer . --json
python -m analyzer . --output analysis.json
```

## CLI examples

```bash
python -m analyzer .
python -m analyzer C:/path/to/project --json
python -m analyzer . --output report.json
```

## JSON output

The CLI can emit JSON-serializable analysis result data. This is intended for downstream ML, agentic, or dashboard tooling.

## Supported languages

The initial implementation supports useful detection for:

- Python
- JavaScript
- TypeScript
- Java
- C
- C++
- Go
- Rust
- C#
- PHP
- Ruby
- Kotlin
- Swift
- HTML
- CSS
- SQL
- Shell

Python files are parsed using the standard library AST. Other languages are handled with lightweight static detection rather than full parsing.

## Security model

This tool is intentionally static-analysis only.

It never:

- imports repository modules
- executes repository code
- runs setup scripts or package installation scripts
- executes tests or shell scripts found in the repository
- executes discovered binaries or programs

The analyzer treats repositories as untrusted input and does not run arbitrary code from them. This is a critical safety property for any future ML or agentic system built on top of the results.

## Testing

```bash
pytest
```

## Current limitations

- Python parsing is strongest; non-Python languages are lightly analyzed.
- Import resolution is heuristic rather than full semantic resolution.
- This is not a full compiler or type checker.
- This version intentionally avoids execution of analyzed code.
- The repository is treated as untrusted static input.

## Future roadmap

### V0.2: ML-based code risk prediction

Use the structured analysis output to train or evaluate risk prediction features based on complexity, dependency structure, churn, and other repository metrics.

### V0.3: Agentic investigation

Add workflow-based investigation of suspicious files, dependency chains, and likely root-cause areas.

### V0.4: LLM-assisted explanations

Provide structured explanations for high-risk or complex modules using LLM-powered summarization layered on top of deterministic repository analysis.

### V0.5: Web dashboard

Expose the structured investigation results in a web-based interface for browsing repositories and findings.

## License

This project is distributed under the MIT license. See the LICENSE file for details.

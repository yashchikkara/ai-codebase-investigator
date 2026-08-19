# AI Codebase Investigator

AI Codebase Investigator is a deterministic repository intelligence layer for static codebase analysis. It inspects an arbitrary software repository and produces structured data about files, symbols, dependencies, graph structure, and code metrics without executing repository code.

## What problem it solves

Modern engineering teams need a reliable way to understand a codebase before making changes, designing ML features, or building agentic tooling. This project provides a safe, deterministic foundation for that understanding by producing machine-consumable repository metadata and static analysis artifacts.

## Current V0.1 capabilities

The foundation focuses on the underlying repository intelligence layer:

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

## Current V0.2 capabilities

V0.2 adds a deterministic, ML-ready feature extraction layer on top of the V0.1 analysis result. It does not train a model and does not use an LLM.

Feature extraction currently provides:

- repository-level feature vectors
- file-level feature vectors
- symbol-level feature vectors for parsed functions, methods, and classes
- language distribution
- LOC, blank-line, and comment-line totals
- function, class, import, symbol, and dependency counts
- graph degree, in-degree, out-degree, and centrality features for internal dependencies
- symbol density, complexity per function, and dependency density
- deterministic file role indicators for tests, generated files, configuration files, and likely entry points
- explicit Git-history placeholder fields set to `null` until V0.3 history analysis exists

## Architecture

The analysis pipeline is intentionally simple and structured:

Repository -> Repository Loader -> File Scanner -> Language Detection -> Source Parser -> Symbol Extraction -> Dependency Extraction -> Dependency Graph -> Code Metrics -> Analysis Result -> CLI / JSON output

V0.2 extends the pipeline with feature extraction:

Analysis Result -> Feature Extraction -> Repository/File/Symbol Feature Vectors

This design supports future ML, agentic, and LLM-assisted layers without rewriting the data model.

## Installation

```bash
python -m venv .venv
. .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

The requirements file installs the project in editable mode with its development
dependencies, so the `analyzer` package is importable by both the CLI and test
suite from a fresh clone.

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

The JSON payload includes a top-level `features` object:

- `features.schema_version`
- `features.repository`
- `features.files`
- `features.symbols`

These feature vectors are stable, deterministic, and designed to be consumed directly by future risk-scoring or ML layers.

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
pip install -r requirements.txt
pytest
```

## Current limitations

- Python parsing is strongest; non-Python languages are lightly analyzed.
- Import resolution is heuristic rather than full semantic resolution.
- This is not a full compiler or type checker.
- This version intentionally avoids execution of analyzed code.
- The repository is treated as untrusted static input.

## Future roadmap

### V0.2: ML-ready feature extraction

Build deterministic feature vectors from static analysis results. This phase is implemented without model training.

### V0.3: Git history analysis

Add optional safe Git metadata analysis for churn, age, contributors, and hotspot features.

### V0.4: Baseline code risk scoring

Use the structured analysis output and feature vectors to produce deterministic, explainable risk scores before introducing ML.

### V0.5: Agentic investigation

Add workflow-based investigation of suspicious files, dependency chains, and likely root-cause areas.

### V0.6: LLM-assisted explanations

Provide structured explanations for high-risk or complex modules using LLM-powered summarization layered on top of deterministic repository analysis.

### V0.7: Web dashboard

Expose the structured investigation results in a web-based interface for browsing repositories and findings.

## License

This project is distributed under the MIT license. See the LICENSE file for details.

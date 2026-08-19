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
- explicit nullable evolution fields ready for Git history data

## Current V0.3 capabilities

V0.3 adds an optional, read-only Git history and repository evolution layer. It uses GitPython to inspect commit metadata without checking out branches, modifying the repository, running hooks, or executing analyzed code.

Per-file history features include:

- commit count and recent commit count
- author count
- lines added, lines deleted, total churn, and recent churn
- last modified and first known commit timestamps
- approximate file age and days since last change
- change frequency and a deterministic historical hotspot score

When a repository is not Git-controlled, history remains unavailable and the static analysis continues with nullable Git feature fields. A Git repository with no commits is handled gracefully with zero-valued history records.

## Architecture

The analysis pipeline is intentionally simple and structured:

Repository -> Repository Loader -> File Scanner -> Language Detection -> Source Parser -> Symbol Extraction -> Dependency Extraction -> Dependency Graph -> Code Metrics -> Analysis Result -> CLI / JSON output

V0.2 extends the pipeline with feature extraction:

Analysis Result -> Feature Extraction -> Repository/File/Symbol Feature Vectors

V0.3 extends feature extraction with one shared read-only Git history scan:

Analysis Result -> Git History -> Evolution Features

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
python -m analyzer . --json --no-git
```

## CLI examples

```bash
python -m analyzer .
python -m analyzer C:/path/to/project --json
python -m analyzer . --output report.json
python -m analyzer . --json --no-git
```

## JSON output

The CLI can emit JSON-serializable analysis result data. This is intended for downstream ML, agentic, or dashboard tooling.

The JSON payload includes top-level `features` and `git_history` objects:

- `features.schema_version`
- `features.repository`
- `features.files`
- `features.symbols`
- `git_history.files`

When Git history is unavailable, `git_history.available` is `false` and Git-derived feature values remain `null` where appropriate.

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

### V0.3: Git history / repository evolution features

This phase is implemented. It adds read-only Git metadata analysis for churn, age, contributors, and hotspot features.

### V0.4: ML-based code risk prediction

Use the structured static and historical feature vectors for ML-based code risk prediction. Model training is not implemented yet.

### V0.5: Agentic investigation

Add workflow-based investigation of suspicious files, dependency chains, and likely root-cause areas.

### V0.6: LLM-assisted explanations

Provide structured explanations for high-risk or complex modules using LLM-powered summarization layered on top of deterministic repository analysis.

### V0.7: Web dashboard

Expose the structured investigation results in a web-based interface for browsing repositories and findings.

## License

This project is distributed under the MIT license. See the LICENSE file for details.

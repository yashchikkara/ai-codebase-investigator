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

V0.4 adds explainable deterministic risk intelligence:

Feature Vectors -> Risk Factors -> File Risk -> Hotspots -> Repository Risk

V0.5 adds an explicit ML experimentation layer:

Historical Git Snapshots -> Leakage-safe Dataset -> Logistic Regression -> Evaluation / Prediction

V0.6 adds deterministic developer intelligence and a local dashboard:

AnalysisResult -> Intelligence Layer -> JSON/API -> Developer Dashboard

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

## Analyzing GitHub Repositories

The analyzer accepts HTTPS GitHub repository URLs as an alternative to local folders:

```bash
python -m analyzer https://github.com/OWNER/REPOSITORY
python -m analyzer https://github.com/OWNER/REPOSITORY --json
python -m analyzer https://github.com/OWNER/REPOSITORY --dashboard
```

GitHub URLs are validated, cloned into a temporary directory using GitPython, and passed through the existing analyzer unchanged. Temporary clones are removed when the command or dashboard session ends. The JSON payload includes `repository_source` metadata with the source type, URL, owner, repository name, and default branch when available. Temporary filesystem paths are not exposed for GitHub dashboard/API output.

The analyzer performs static analysis only. It does not execute code from analyzed repositories, run setup scripts, install packages, execute npm scripts, or run repository tests. Credentials and embedded authentication URLs are rejected.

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

## Current V0.4 capabilities

V0.4 converts the existing static and Git-history feature vectors into bounded, explainable risk indicators. It does not train an ML model and does not use an LLM.

Risk factors include:

- cyclomatic complexity and maximum nesting depth
- lines of code
- dependencies, dependents, and graph centrality
- historical churn, recent churn, and change frequency when Git history is available

Raw values use interpretable caps and logarithmic scaling for LOC and churn. This prevents large numeric values from dominating the score, while still allowing a single complex file or a one-file repository to receive a meaningful result. Missing Git values are omitted and the available factor weights are renormalized.

File scores range from 0 to 100 with explicit levels:

- `LOW`: below 25
- `MEDIUM`: 25 to below 50
- `HIGH`: 50 to below 75
- `CRITICAL`: 75 and above

Each file risk contains normalized factor values, score contributions, and factor-specific reasons such as high recent churn, deep nesting, many dependents, or high complexity.

Hotspots combine complexity, evolution activity, and dependency importance. Files may be classified as `stable`, `complex`, `volatile`, `dependency-critical`, or `maintenance-hotspot`. A maintenance hotspot requires both a substantial combined score and at least two strong signal groups, so stable complex files are distinguishable from frequently changing complex files.

Repository risk combines average file risk, the 90th-percentile file risk, and the proportion of maintenance hotspots. This limits the influence of one extreme file while still exposing a risky tail and broad hotspot burden.

Human-readable output includes a concise repository risk summary and the top risky files. JSON output includes a top-level `risk` object with file explanations and repository counts.

## Current V0.5 capabilities

V0.5 provides a small, explicit baseline ML workflow on top of the existing feature pipeline. It does not train during normal analysis and it does not replace deterministic V0.4 risk.

### Dataset and labels

The historical dataset uses Git commit snapshots. A row observes the parent tree immediately before a commit. Static metrics are computed from the parent blob, and historical counts include only information available at or before that observation. The binary label is `1` when the same file is touched by a later commit within the configured label window, otherwise `0`.

The observation and label windows are separate concepts. Future commits used for labels are never included in the row's historical input features. Dataset rows are deterministic and JSON serializable. The builder reports insufficient history instead of fabricating labels when there are too few commits, too few snapshots, or only one label class.

### Baseline model and evaluation

The baseline is a scikit-learn `LogisticRegression` model with a `StandardScaler`, fixed random state, and a transparent numeric feature schema drawn from the existing file features. The split is file-disjoint: complete file histories stay in either training or test data, avoiding random mixing of commits from one file across both sides.

Evaluation reports accuracy, precision, recall, and F1. ROC-AUC is included only when both test classes are present. Metrics are not reported when the dataset or split is insufficient.

### ML commands

```bash
python -m analyzer . --build-dataset --dataset-output dataset.json
python -m analyzer . --train-model --model-path risk-model.pkl
python -m analyzer . --evaluate-model --model-path risk-model.pkl
python -m analyzer . --predict --model-path risk-model.pkl --json
```

Model files are loaded only when explicitly requested and are not executed as repository code. Normal analysis continues to work with no trained model:

```bash
python -m analyzer .
python -m analyzer . --json --no-git
```

When a model is available, predictions appear in `ml_predictions` alongside the deterministic `risk` result. A prediction contains a binary class (`0` or `1`), probability, model version, and file path.

### V0.5 limitations

Meaningful model quality requires sufficient historical repositories and varied future-change labels. The current baseline uses static parent-blob metrics and lightweight historical features; dependency graph features are zero in historical snapshots because reconstructing a complete historical graph is outside this baseline scope. A model trained on one small repository is an experiment, not a validated production predictor.

## Current V0.6 capabilities

V0.6 turns existing analysis into actionable developer intelligence without adding an LLM, agent, or new analysis engine. It provides:

- deterministic file prioritization using risk, dependency reach, recent activity, hotspot score, and optional ML probability
- direct and transitive dependency impact analysis
- structured explanations with rule codes, evidence, and recommended actions
- hotspot trend categories such as emerging, persistent, declining, and insufficient history
- recently changed file intelligence
- structural-versus-historical risk conflict detection
- a local dashboard consuming the analyzer's real JSON output

The dashboard is intentionally isolated from the analyzer core and uses only Python's standard-library HTTP server. Start it with:

```bash
python -m analyzer . --dashboard
python -m analyzer . --dashboard --no-git --port 9000
```

Then open `http://127.0.0.1:8765`. The dashboard includes repository overview, risk distribution, priority queue, file details, deterministic reasons, dependency graph, impact explorer, Git activity, hotspot trends, search/filtering, and optional ML predictions.

The API endpoint is `GET /api/analysis`. It serves the same JSON-compatible `AnalysisResult` produced by the analyzer, so the UI does not duplicate static analysis or risk logic. V0.6 remains deterministic and static-analysis-first; the dashboard does not execute repository code.

Additional CLI views are available without changing normal commands:

```bash
python -m analyzer . --prioritize
python -m analyzer . --recent-changes
python -m analyzer . --impact analyzer/parser.py
python -m analyzer . --json --intelligence
```

V0.6 limitations: impact analysis uses the current internal dependency graph, historical trend quality depends on available Git history, and the optional ML signal is never treated as authoritative.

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

### V0.4: Explainable deterministic risk intelligence

This phase is implemented. It adds bounded file risk scores, factor-level explanations, hotspot categories, and repository risk summaries. It does not train an ML model.

### V0.5: ML-based code risk prediction

This phase is implemented as a transparent baseline experiment. It provides leakage-aware historical datasets, logistic regression training, file-disjoint evaluation, and explicit predictions. It does not claim production accuracy.

### V0.6: Codebase intelligence and dashboard

This phase is implemented with deterministic prioritization, impact analysis, explanations, hotspot trends, recent-change intelligence, structural/history conflict signals, and a local data-backed dashboard.

### V0.7: Agentic investigation

Add workflow-based investigation of suspicious files, dependency chains, and likely root-cause areas.

### V0.8: LLM-assisted explanations

Provide structured explanations for high-risk or complex modules using LLM-powered summarization layered on top of deterministic repository analysis.

### V0.9: Web dashboard expansion

Expose the structured investigation results in a web-based interface for browsing repositories and findings.

## License

This project is distributed under the MIT license. See the LICENSE file for details.

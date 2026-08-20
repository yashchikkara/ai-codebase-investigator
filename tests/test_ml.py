import json
from pathlib import Path

from git import Actor, Repo

from analyzer.cli import main
from analyzer.ml_dataset import FEATURE_NAMES, build_historical_dataset, dataset_from_features, split_dataset
from analyzer.ml_model import BaselineRiskModel
from analyzer.models import FileFeatureVector, FeatureSet, MLDataset, MLDatasetRow, RepositoryFeatureVector


def _commit(repo, files, name="Author", date=None):
    actor = Actor(name, f"{name.lower()}@example.com")
    for path, content in files.items():
        file_path = Path(repo.working_tree_dir) / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        repo.index.add([path])
    commit_kwargs = {"author": actor, "committer": actor}
    if date is not None:
        commit_kwargs["author_date"] = date
        commit_kwargs["commit_date"] = date
    repo.index.commit("update", **commit_kwargs)


def _feature_set():
    file_feature = FileFeatureVector(
        path="/tmp/app.py",
        relative_path="app.py",
        language="Python",
        extension=".py",
        file_type="source",
        lines_of_code=10,
        function_count=1,
        cyclomatic_complexity=2,
    )
    return FeatureSet(
        schema_version="0.3",
        repository=RepositoryFeatureVector(repository="/tmp/repo", total_files=1),
        files=[file_feature],
    )


def _row(path, timestamp, label):
    return MLDatasetRow(
        repository="repo",
        relative_path=path,
        observation_timestamp=timestamp,
        features={name: float(index + 1) for index, name in enumerate(FEATURE_NAMES)},
        label=label,
        label_definition="test label",
    )


def test_feature_to_dataset_conversion_is_deterministic():
    first = dataset_from_features(_feature_set(), observation_timestamp="2026-01-01T00:00:00+00:00")
    second = dataset_from_features(_feature_set(), observation_timestamp="2026-01-01T00:00:00+00:00")

    assert first.to_dict() == second.to_dict()
    assert first.rows[0].label is None
    assert first.feature_names == FEATURE_NAMES
    json.dumps(first.to_dict())


def test_historical_dataset_labels_future_changes_without_faking_insufficient_history(tmp_path):
    repo_dir = tmp_path / "history"
    repo_dir.mkdir()
    repo = Repo.init(repo_dir)
    _commit(repo, {"a.py": "a = 1\n", "b.py": "b = 1\n"}, date="2026-01-01T00:00:00+0000")
    _commit(repo, {"a.py": "a = 2\n"}, "Alice", "2026-01-02T00:00:00+0000")
    _commit(repo, {"b.py": "b = 2\n"}, "Bob", "2026-01-03T00:00:00+0000")
    _commit(repo, {"a.py": "a = 3\n"}, "Alice", "2026-01-31T00:00:00+0000")
    _commit(repo, {"b.py": "b = 3\n"}, "Bob", "2026-02-10T00:00:00+0000")

    dataset = build_historical_dataset(str(repo_dir), minimum_rows=2)

    assert dataset.available is True
    assert dataset.labeled_row_count >= 2
    assert {row.label for row in dataset.rows} == {0, 1}
    assert all(row.label_definition for row in dataset.rows)
    json.dumps(dataset.to_dict())


def test_insufficient_history_is_reported(tmp_path):
    repo_dir = tmp_path / "short"
    repo_dir.mkdir()
    repo = Repo.init(repo_dir)
    _commit(repo, {"app.py": "value = 1\n"})

    dataset = build_historical_dataset(str(repo_dir))

    assert dataset.available is False
    assert dataset.message
    assert "commits" in dataset.message


def test_split_is_file_disjoint_and_deterministic():
    dataset = MLDataset(
        schema_version="0.5",
        feature_names=list(FEATURE_NAMES),
        rows=[
            _row("a.py", "2026-01-01T00:00:00+00:00", 0),
            _row("a.py", "2026-01-02T00:00:00+00:00", 1),
            _row("b.py", "2026-01-01T00:00:00+00:00", 0),
            _row("b.py", "2026-01-02T00:00:00+00:00", 1),
        ],
    )

    train, test, message = split_dataset(dataset)

    assert message is None
    assert {row.relative_path for row in train}.isdisjoint({row.relative_path for row in test})
    assert split_dataset(dataset)[:2] == (train, test)


def test_model_training_prediction_evaluation_and_save_load(tmp_path):
    dataset = MLDataset(
        schema_version="0.5",
        feature_names=list(FEATURE_NAMES),
        rows=[
            _row("a.py", "2026-01-01T00:00:00+00:00", 0),
            _row("b.py", "2026-01-01T00:00:00+00:00", 0),
            _row("c.py", "2026-01-01T00:00:00+00:00", 1),
            _row("d.py", "2026-01-01T00:00:00+00:00", 1),
        ],
    )
    model = BaselineRiskModel()

    train_rows, test_rows = model.train(dataset)
    prediction = model.predict("new.py", {name: 1.0 for name in FEATURE_NAMES})
    evaluation = model.evaluate(test_rows)
    model_path = tmp_path / "model.pkl"
    model.save(model_path)
    loaded_prediction = BaselineRiskModel.load(model_path).predict("new.py", {name: 1.0 for name in FEATURE_NAMES})

    assert train_rows and test_rows
    assert prediction.available is True
    assert 0.0 <= prediction.probability <= 1.0
    assert evaluation.available is True
    assert "accuracy" in evaluation.metrics
    assert loaded_prediction.to_dict() == prediction.to_dict()
    json.dumps(evaluation.to_dict())


def test_single_class_training_is_rejected():
    dataset = MLDataset(
        schema_version="0.5",
        feature_names=list(FEATURE_NAMES),
        rows=[_row("a.py", "2026-01-01T00:00:00+00:00", 0), _row("b.py", "2026-01-01T00:00:00+00:00", 0)],
    )

    try:
        BaselineRiskModel().train(dataset)
    except ValueError as exc:
        assert "both label classes" in str(exc) or "split" in str(exc)
    else:
        raise AssertionError("single-class training should be rejected")


def test_cli_dataset_command_reports_insufficient_history(tmp_path, capsys):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    Repo.init(repo_dir)

    exit_code = main([str(repo_dir), "--build-dataset"])
    output = capsys.readouterr().out

    assert exit_code == 3
    assert '"available": false' in output

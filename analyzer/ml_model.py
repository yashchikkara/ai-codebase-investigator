"""Transparent scikit-learn baseline for future-change prediction."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .models import MLDataset, MLEvaluation, MLPrediction, MLDatasetRow
from .ml_dataset import FEATURE_NAMES, split_dataset

MODEL_VERSION = "0.5-logistic-regression"


class BaselineRiskModel:
    """A deterministic logistic-regression classifier for future file changes."""

    def __init__(self, feature_names: Sequence[str] | None = None) -> None:
        self.feature_names = list(feature_names or FEATURE_NAMES)
        self.model_version = MODEL_VERSION
        self._estimator = None

    @property
    def is_fitted(self) -> bool:
        return self._estimator is not None

    def train(self, dataset: MLDataset, test_fraction: float = 0.25) -> Tuple[List[MLDatasetRow], List[MLDatasetRow]]:
        """Fit on file-disjoint training groups and return the held-out rows."""
        train_rows, test_rows, message = split_dataset(dataset, test_fraction)
        if message:
            raise ValueError(message)
        if len({row.label for row in train_rows}) < 2:
            raise ValueError("Training data must contain both label classes.")

        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        self._estimator = Pipeline(
            steps=[
                ("scale", StandardScaler()),
                ("classifier", LogisticRegression(random_state=42, max_iter=1000)),
            ]
        )
        self._estimator.fit(
            [_row_vector(row, self.feature_names) for row in train_rows],
            [int(row.label) for row in train_rows],
        )
        return train_rows, test_rows

    def predict(self, relative_path: str, features: Dict[str, float]) -> MLPrediction:
        if not self.is_fitted:
            return MLPrediction(False, relative_path=relative_path, model_version=self.model_version, reason="Model has not been trained.")
        vector = [_feature_value(features, name) for name in self.feature_names]
        probability = float(self._estimator.predict_proba([vector])[0][1])
        predicted_class = int(self._estimator.predict([vector])[0])
        return MLPrediction(
            available=True,
            relative_path=relative_path,
            probability=round(probability, 6),
            predicted_class=predicted_class,
            model_version=self.model_version,
        )

    def evaluate(self, rows: Sequence[MLDatasetRow]) -> MLEvaluation:
        if not self.is_fitted:
            return MLEvaluation(False, message="Model has not been trained.")
        if not rows:
            return MLEvaluation(False, message="No held-out rows are available for evaluation.")

        from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

        vectors = [_row_vector(row, self.feature_names) for row in rows]
        expected = [int(row.label) for row in rows]
        predicted = [int(value) for value in self._estimator.predict(vectors)]
        probabilities = [float(value) for value in self._estimator.predict_proba(vectors)[:, 1]]
        metrics = {
            "accuracy": round(float(accuracy_score(expected, predicted)), 6),
            "precision": round(float(precision_score(expected, predicted, zero_division=0)), 6),
            "recall": round(float(recall_score(expected, predicted, zero_division=0)), 6),
            "f1": round(float(f1_score(expected, predicted, zero_division=0)), 6),
        }
        if len(set(expected)) == 2:
            metrics["roc_auc"] = round(float(roc_auc_score(expected, probabilities)), 6)
        return MLEvaluation(True, sample_count=len(rows), metrics=metrics)

    def save(self, path: str | Path) -> None:
        if not self.is_fitted:
            raise ValueError("Cannot save an unfitted model.")
        payload = {
            "model_version": self.model_version,
            "feature_names": self.feature_names,
            "estimator": self._estimator,
        }
        with Path(path).open("wb") as handle:
            pickle.dump(payload, handle, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def load(cls, path: str | Path) -> "BaselineRiskModel":
        with Path(path).open("rb") as handle:
            payload = pickle.load(handle)
        model = cls(payload["feature_names"])
        model.model_version = payload["model_version"]
        model._estimator = payload["estimator"]
        return model


def _row_vector(row: MLDatasetRow, feature_names: Sequence[str]) -> List[float]:
    return [_feature_value(row.features, name) for name in feature_names]


def _feature_value(features: Dict[str, float], name: str) -> float:
    value = features.get(name, 0.0)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number == number and abs(number) != float("inf") else 0.0

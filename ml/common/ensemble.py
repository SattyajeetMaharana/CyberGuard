"""Model-independent probability voting and validation threshold selection."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.metrics import f1_score


def _matrix(probabilities: Sequence[Sequence[float]]) -> np.ndarray:
    values = np.asarray(probabilities, dtype=float)
    if values.ndim != 2 or values.shape[0] == 0 or values.shape[1] == 0:
        raise ValueError("probabilities must be a non-empty model-by-sample matrix")
    if not np.isfinite(values).all() or ((values < 0) | (values > 1)).any():
        raise ValueError("probabilities must be finite and in [0, 1]")
    return values


def hard_vote(probabilities: Sequence[Sequence[float]], threshold: float = 0.5) -> np.ndarray:
    values = _matrix(probabilities)
    if not 0 <= threshold <= 1: raise ValueError("threshold must be in [0, 1]")
    decisions = values >= threshold
    return (decisions.sum(axis=0) >= (values.shape[0] / 2)).astype(int)


def soft_vote(probabilities: Sequence[Sequence[float]], weights: Sequence[float] | None = None) -> np.ndarray:
    values = _matrix(probabilities)
    weight_array = np.ones(values.shape[0]) if weights is None else np.asarray(weights, dtype=float)
    if weight_array.shape != (values.shape[0],) or not np.isfinite(weight_array).all() or (weight_array < 0).any() or weight_array.sum() <= 0:
        raise ValueError("weights must be finite, non-negative, and match model count")
    return np.average(values, axis=0, weights=weight_array)


def optimize_threshold(y_true: Sequence[int], probabilities: Sequence[float]) -> dict[str, float]:
    labels = np.asarray(y_true, dtype=int)
    probs = np.asarray(probabilities, dtype=float)
    if labels.ndim != 1 or probs.shape != labels.shape or len(labels) == 0:
        raise ValueError("labels and probabilities must be non-empty vectors of equal length")
    if not set(np.unique(labels)).issubset({0, 1}) or not np.isfinite(probs).all() or ((probs < 0) | (probs > 1)).any():
        raise ValueError("expected binary labels and probabilities in [0, 1]")
    candidates = np.unique(np.concatenate(([0.0, 0.5, 1.0], probs)))
    scored = [(float(f1_score(labels, probs >= threshold, zero_division=0)), float(threshold)) for threshold in candidates]
    score, threshold = max(scored, key=lambda item: (item[0], -abs(item[1] - 0.5)))
    return {"threshold": threshold, "validation_f1": score}

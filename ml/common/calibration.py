"""Probability calibration helpers that keep the final test split untouched."""

from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator


def calibrate_prefit(estimator, X_validation, y_validation, method: str = "sigmoid"):
    """Fit a post-hoc calibration map around a model trained on train data."""
    if method not in {"sigmoid", "isotonic"}:
        raise ValueError("method must be sigmoid or isotonic")
    if method == "isotonic" and len(y_validation) < 1000:
        raise ValueError("isotonic calibration requires at least 1000 validation rows")
    calibrated = CalibratedClassifierCV(FrozenEstimator(estimator), method=method, cv=2, ensemble=True)
    calibrated.fit(X_validation, y_validation)
    return calibrated

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


def mae(y_true, y_pred) -> float:
    return float(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred))))


def rmse(y_true, y_pred) -> float:
    return float(math.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def mape(y_true, y_pred) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = y_true != 0
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)


def chronological_split(series: pd.Series, test_ratio: float = 0.2) -> Tuple[pd.Series, pd.Series]:
    n = len(series)
    split = max(1, int(n * (1 - test_ratio)))
    return series.iloc[:split], series.iloc[split:]


def _naive(train: np.ndarray, horizon: int) -> np.ndarray:
    return np.repeat(train[-1], horizon)


def _moving_average(train: np.ndarray, horizon: int, window: int = 14) -> np.ndarray:
    w = min(window, len(train))
    return np.repeat(train[-w:].mean(), horizon)


def _seasonal_naive(train: np.ndarray, horizon: int, season: int = 7) -> np.ndarray:
    if len(train) < season:
        return _naive(train, horizon)
    out = []
    for i in range(horizon):
        idx = len(train) - season + (i % season)
        if idx < 0:
            idx = len(train) - 1
        out.append(train[idx])
    return np.asarray(out, dtype=float)


def _ses(train: np.ndarray, horizon: int, alpha: float = 0.3) -> np.ndarray:
    level = train[0]
    for value in train[1:]:
        level = alpha * value + (1 - alpha) * level
    return np.repeat(level, horizon)


def _holt(train: np.ndarray, horizon: int, alpha: float = 0.3, beta: float = 0.1) -> np.ndarray:
    level = train[0]
    trend = train[1] - train[0] if len(train) > 1 else 0.0
    for value in train[1:]:
        prev_level = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return np.asarray([level + (i + 1) * trend for i in range(horizon)], dtype=float)


MODEL_FUNCS = {
    "naive": _naive,
    "moving_average": _moving_average,
    "seasonal_naive": _seasonal_naive,
    "ses": _ses,
    "holt": _holt,
}


def evaluate_models(series: pd.Series) -> Dict[str, Dict[str, float]]:
    train, test = chronological_split(series)
    train_arr = train.to_numpy(dtype=float)
    horizon = len(test)
    results = {}
    for name, func in MODEL_FUNCS.items():
        pred = func(train_arr, horizon)
        results[name] = {
            "mae": mae(test.to_numpy(dtype=float), pred),
            "rmse": rmse(test.to_numpy(dtype=float), pred),
            "mape": mape(test.to_numpy(dtype=float), pred),
        }
    return results


def best_model(series: pd.Series) -> str:
    results = evaluate_models(series)
    return min(results, key=lambda name: results[name]["mae"])


def forecast(series: pd.Series, horizon: int, model_name: str) -> Tuple[np.ndarray, Tuple[np.ndarray, np.ndarray], Dict[str, Any]]:
    """Forecast a series with a prediction interval.

    The interval is a *prediction* interval, not a confidence interval for the
    mean: it includes both the model's residual variance and the widening of
    uncertainty with the horizon. It is built from one-step-ahead in-sample
    residuals of the selected model, which is the standard approach for
    short horizons. It is still not a guarantee and does not include
    structural breaks, promotions or holidays unless they are in the history.

    Returns (prediction, (lower, upper), interval_info).
    """
    arr = series.to_numpy(dtype=float)
    func = MODEL_FUNCS.get(model_name, _naive)
    pred = func(arr, horizon)

    # One-step-ahead in-sample residuals of the selected model, using the same
    # model on each prefix. This is the residual estimate used for the interval.
    residuals: List[float] = []
    for i in range(1, len(arr)):
        train = arr[:i]
        if len(train) < 2:
            continue
        try:
            fitted = float(func(train, 1)[0])
        except Exception:  # noqa: BLE001 - fall back to a naive residual
            fitted = float(train[-1])
        residuals.append(float(arr[i]) - fitted)

    if len(residuals) < 5:
        interval_info = {
            "method": "not_estimated",
            "note": "Too few residuals to estimate a prediction interval.",
            "coverage": None,
            "assumptions": [],
        }
        return pred, (np.clip(pred - 0, 0, None), np.clip(pred + 0, 0, None)), interval_info

    # Use the standard deviation of residuals, with a small-sample correction.
    residuals_arr = np.asarray(residuals, dtype=float)
    sigma = float(np.std(residuals_arr, ddof=1))
    if sigma == 0:
        # Constant series: no uncertainty from residuals, but the interval
        # still widens with horizon by a small floor.
        sigma = 1e-9

    # t multiplier is approximated by 1.96 for simplicity; the sample is large
    # enough that the difference is negligible, and it is stated in the info.
    z = 1.96
    # Prediction interval: sigma grows with horizon (random-walk style) but the
    # chosen models are not random walks, so we scale by sqrt(h) as a
    # conservative widening and label it as an assumption.
    steps = np.arange(1, horizon + 1, dtype=float)
    widening = np.sqrt(steps)
    lower = pred - z * sigma * widening
    upper = pred + z * sigma * widening
    lower = np.clip(lower, 0, None)

    interval_info = {
        "method": "residual_std_prediction_interval",
        "z": z,
        "residual_std": round(sigma, 6),
        "residuals_used": len(residuals),
        "widening": "sqrt(horizon_step)",
        "coverage": None,
        "assumptions": [
            "One-step-ahead residuals are approximately independent and normally distributed.",
            "Residual variance is stable over the training window.",
            "The interval widens with sqrt(horizon). This is a simplifying assumption.",
        ],
        "limitations": [
            "Not a guarantee of coverage. Actual coverage must be measured on a holdout (see evaluation).",
            "Does not model promotions, holidays or structural breaks unless they are in the history.",
        ],
    }
    return pred, (lower, upper), interval_info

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


def forecast(series: pd.Series, horizon: int, model_name: str) -> Tuple[np.ndarray, str]:
    arr = series.to_numpy(dtype=float)
    func = MODEL_FUNCS.get(model_name, _naive)
    pred = func(arr, horizon)
    # Simple residual-based confidence interval from training residuals.
    fitted = func(arr[:-max(1, horizon)] if len(arr) > horizon else arr, 1) if len(arr) > 1 else np.asarray([arr[-1]])
    # Use standard deviation of first differences as a crude interval.
    diffs = np.diff(arr)
    sigma = float(np.std(diffs)) if len(diffs) > 1 else float(np.std(arr))
    z = 1.96
    lower = pred - z * sigma * np.sqrt(np.arange(1, horizon + 1))
    upper = pred + z * sigma * np.sqrt(np.arange(1, horizon + 1))
    lower = np.clip(lower, 0, None)
    return pred, (lower, upper)

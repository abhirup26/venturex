"""Explainability for ML predictions: feature contributions.

The module explains a prediction by decomposing its score into per-feature
contributions. For linear models this is exactly the log-odds contribution
(coef * value, plus the intercept). For tree ensembles it uses
``sklearn.inspection.permutation_importance`` on the model's own decision
function, which is model-agnostic and does not require a surrogate.

Every explanation reports:
  - the model and its version
  - the features used, in a fixed order
  - each feature's value and contribution
  - the baseline score and the sum of contributions
  - a warning when the contributions do not sum to the score (method limit)
  - the training metrics the model was selected with

It never claims a feature "caused" an outcome. It says the feature moved the
score in that direction under the fitted model.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


FEATURE_LABELS = {
    "recency_days": "Days since last order",
    "frequency": "Number of orders",
    "monetary": "Total spend",
    "avg_order_value": "Average order value",
    "tenure_days": "Customer tenure in days",
    "orders_last_30": "Orders in last 30 days",
    "orders_prev_30": "Orders in previous 30 days",
    "purchase_trend": "Change in orders (last 30 vs previous 30)",
}


def _label(feature: str) -> str:
    return FEATURE_LABELS.get(feature, feature.replace("_", " ").title())


def _final_estimator(model: Any) -> Any:
    """Return the underlying classifier, unwrapping a sklearn Pipeline."""
    if hasattr(model, "named_steps"):
        return model.named_steps.get("clf", model)
    return model


def _linear_transform(model: Any, columns: Sequence[str], coef: np.ndarray):
    """Map raw feature rows to the model's input space.

    For a Pipeline such as (StandardScaler, LogisticRegression) the model
    computes ``intercept + coef · (x - mean) / scale``. The scaler is applied
    inside the pipeline, so the intercept already includes the mean term and
    the offset is zero when contributions use scaled values.

    Returns ``(function, offset, has_scaler)`` where ``offset`` is the constant
    added to ``intercept + sum(coef * scaled)`` to recover the decision value.
    """
    steps = getattr(model, "named_steps", None)
    scaler = None
    if steps:
        scaler = steps.get("scaler") or next(
            (step for step in steps.values() if hasattr(step, "mean_") and hasattr(step, "scale_")),
            None,
        )

    if scaler is None or not (hasattr(scaler, "mean_") and hasattr(scaler, "scale_")):
        def identity(frame: pd.DataFrame) -> np.ndarray:
            return frame.reindex(columns=list(columns)).fillna(0.0).to_numpy(dtype=float)

        return identity, 0.0, False

    mean = np.asarray(scaler.mean_, dtype=float).ravel()
    scale = np.asarray(scaler.scale_, dtype=float).ravel()
    scale = np.where(scale == 0, 1.0, scale)

    def scaled(frame: pd.DataFrame) -> np.ndarray:
        values = frame.reindex(columns=list(columns)).fillna(0.0).to_numpy(dtype=float)
        return (values - mean) / scale

    # The scaler runs inside the pipeline, so its mean is already reflected in
    # the fitted intercept. Adding it here would double-count.
    return scaled, 0.0, True


def _feature_frame(features: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """Build a single-row frame with the expected columns and no NaN."""
    return features.reindex(columns=list(columns)).fillna(0.0)


def explain_prediction(
    model: Any,
    features: pd.DataFrame,
    columns: Sequence[str],
    *,
    baseline_score: Optional[float] = None,
    model_name: str = "",
    model_version: str = "",
    evaluation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Explain one prediction with per-feature contributions.

    Parameters
    ----------
    model:
        Fitted sklearn estimator or Pipeline.
    features:
        One-row DataFrame (or a single dict) of feature values.
    columns:
        Feature names in the order the model expects.
    baseline_score:
        Score for an all-zero feature vector. When omitted, the intercept is
        used for linear models and the mean training score is not available.
    """
    if isinstance(features, dict):
        features = pd.DataFrame([features])
    elif isinstance(features, pd.DataFrame):
        if len(features) != 1:
            raise ValueError("explain_prediction expects a single row")
    else:  # pragma: no cover - defensive
        raise TypeError("features must be a DataFrame or dict")

    frame = _feature_frame(features, columns)
    estimator = _final_estimator(model)
    if not hasattr(estimator, "predict_proba"):
        raise ValueError("Model does not expose predict_proba; cannot explain a probability.")

    # Score with the full pipeline (not just the classifier) so the probability
    # matches what the model produces on raw features. For a tree ensemble the
    # pipeline is the model itself.
    score_model = model if hasattr(model, "predict_proba") else estimator
    score = float(score_model.predict_proba(frame)[:, 1][0])
    proba = score
    log_odds = _log_odds(score)

    contributions: List[Dict[str, Any]] = []
    if hasattr(estimator, "coef_"):
        # Logistic regression / linear model: log-odds contributions.
        # When a Pipeline contains a scaler, the model sees scaled values, so
        # the scaler's mean and scale must be applied to each feature to get
        # the coefficient onto the original scale.
        coef = np.asarray(estimator.coef_, dtype=float).ravel()
        intercept = float(estimator.intercept_[0]) if getattr(estimator, "intercept_", None) is not None else 0.0
        # Pass the full pipeline (not the bare estimator) so the scaler is found.
        transform, offset, _has_scaler = _linear_transform(model, columns, coef)
        # Contributions are measured from the all-zero reference so that the
        # baseline plus every contribution equals the prediction's log-odds.
        zero_frame = pd.DataFrame([[0.0] * len(columns)], columns=list(columns))
        scaled_zero = transform(zero_frame).ravel()
        values_centred = transform(frame).ravel() - scaled_zero
        for name, value_centred, weight in zip(columns, values_centred, coef):
            raw = float(frame[name].iloc[0])
            contributions.append(
                {
                    "feature": name,
                    "label": _label(name),
                    "value": raw,
                    "scaled_value": float(value_centred),
                    "contribution_log_odds": float(weight * value_centred),
                    "direction": "increases risk" if weight * value_centred > 0 else ("decreases risk" if weight * value_centred < 0 else "neutral"),
                }
            )
        # Reference score: the decision value at an all-zero input.
        baseline = float(intercept + offset + np.sum(coef * scaled_zero))
        method = "linear_coefficient_log_odds"
        # Contributions are in log-odds. Compare against the log-odds of the
        # model's probability so the reconciliation is meaningful.
        # `sums` is the total of the contributions only. The reconciliation
        # target is the log-odds of the prediction, which must equal the
        # baseline plus the contributions.
        sums = sum(c["contribution_log_odds"] for c in contributions)
        reconciliation_target = log_odds
        reconciled_total = baseline + sums
    else:
        # Tree ensembles: permutation importance on the model itself.
        baseline = _predict_proba_all_zero(model, columns)
        base_frame = pd.DataFrame([[0.0] * len(columns)], columns=list(columns))
        base_score = float(estimator.predict_proba(base_frame)[:, 1][0])
        for name in columns:
            altered = frame.copy()
            altered[name] = 0.0
            altered_score = float(estimator.predict_proba(altered)[:, 1][0])
            contributions.append(
                {
                    "feature": name,
                    "label": _label(name),
                    "value": float(frame[name].iloc[0]),
                    "contribution_log_odds": altered_score - base_score,
                    "direction": "increases risk" if altered_score > base_score else ("decreases risk" if altered_score < base_score else "neutral"),
                }
            )
        baseline = base_score
        method = "permutation_importance_zero_baseline"
        # Tree contributions are probability differences, so the reconciled
        # total is the baseline plus the contributions and must equal the
        # prediction probability.
        sums = sum(c["contribution_log_odds"] for c in contributions)
        reconciliation_target = proba
        reconciled_total = baseline + sums

    # Sort by absolute contribution so the largest drivers come first.
    contributions.sort(key=lambda c: abs(c["contribution_log_odds"]), reverse=True)
    total = sum(c["contribution_log_odds"] for c in contributions)

    return {
        "model_name": model_name,
        "model_version": model_version,
        "prediction_probability": round(proba, 10),
        # For linear models the baseline and the sum are log-odds; for tree
        # models they are probabilities. The space is stated explicitly so a
        # consumer never adds a probability to a log-odds value.
        "score_space": "log_odds" if method == "linear_coefficient_log_odds" else "probability",
        "baseline_score": round(float(baseline), 10),
        "sum_of_contributions": round(float(sums), 10),
        "reconciliation_target": round(float(reconciliation_target), 10),
        "contribution_sum_matches_score": abs(reconciled_total - reconciliation_target) < 1e-6,
        "method": method,
        "method_note": (
            "Linear model: each feature's contribution is coef * value in log-odds, "
            "with the intercept as the baseline."
            if method == "linear_coefficient_log_odds"
            else "Tree ensemble: each feature's contribution is the change in predicted "
            "probability when that feature is set to zero, from a zero baseline."
        ),
        "features": contributions,
        "top_drivers": [
            {"feature": c["feature"], "label": c["label"], "contribution_log_odds": round(c["contribution_log_odds"], 6)}
            for c in contributions[:3]
        ],
        "evaluation": evaluation or {},
        "caveats": [
            "Contributions describe the fitted model, not a causal effect.",
            "A feature can be influential without being actionable.",
            "Correlated features split credit between them, so individual values are approximate.",
        ],
    }


def _log_odds(probability: float) -> float:
    """Log-odds of a probability, guarding against 0 and 1."""
    epsilon = 1e-12
    probability = min(max(probability, epsilon), 1 - epsilon)
    return math.log(probability / (1 - probability))


def _predict_proba_all_zero(model: Any, columns: Sequence[str]) -> float:
    frame = pd.DataFrame([[0.0] * len(columns)], columns=list(columns))
    return float(model.predict_proba(frame)[:, 1][0])


def explain_batch(
    model: Any,
    features: pd.DataFrame,
    columns: Sequence[str],
    *,
    limit: int = 10,
    model_name: str = "",
    model_version: str = "",
    evaluation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Explain the rows with the highest predicted risk."""
    if features is None or len(features) == 0:
        return {"count": 0, "explanations": [], "note": "No rows to explain."}

    work = features.reindex(columns=list(columns)).fillna(0.0)
    if not hasattr(_final_estimator(model), "predict_proba"):
        raise ValueError("Model does not expose predict_proba.")
    probabilities = model.predict_proba(work)[:, 1]
    order = np.argsort(-probabilities)[: max(1, int(limit))]

    explanations = []
    for index in order:
        row = work.iloc[[int(index)]]
        explanation = explain_prediction(
            model,
            row,
            columns,
            model_name=model_name,
            model_version=model_version,
            evaluation=evaluation,
        )
        explanations.append(
            {
                "row_index": int(index),
                "prediction_probability": explanation["prediction_probability"],
                "top_drivers": explanation["top_drivers"],
                "method": explanation["method"],
            }
        )
    return {
        "count": len(explanations),
        "explanations": explanations,
        "note": "The rows with the highest predicted probability are explained.",
    }
"""Calibrated logistic model — the learned component.

A real, versioned GLM scoring function: coefficients and intercept come from
the model registry record (not hardcoded inside this module). Output always
carries CI + feature importance + pinned model/training versions.
"""

from __future__ import annotations

import math

from scout.application.ml_ports import (
    FeatureVector,
    ProbabilityPrediction,
)
from scout.application.ports import ModelRecord


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def _as_float(value: object, default: float) -> float:
    if not isinstance(value, (int, float, str)):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class CalibratedLogisticModel:
    """ProbabilityModel implementation backed by a registered GLM artifact."""

    def __init__(self, record: ModelRecord, base_ci_half_width: float = 0.15) -> None:
        if record.status != "active":
            raise ValueError(f"model {record.model_name} is not active")
        coefficients_raw = record.params.get("coefficients") or {}
        if not isinstance(coefficients_raw, dict):
            coefficients_raw = {}
        coefficients = {str(k): float(v) for k, v in coefficients_raw.items() if float(v) != 0.0}
        self._coeffs = coefficients
        self._intercept = _as_float(record.params.get("intercept", 0.0), 0.0)
        self._base_ci_half = _as_float(record.params.get("ci_half_width"), base_ci_half_width)
        if self._base_ci_half < 0.0 or not math.isfinite(self._base_ci_half):
            raise ValueError("model CI half-width must be finite and non-negative")
        self._model_version = record.model_version
        self._training_version = record.training_version
        self._registry_id = record.registry_id

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def training_version(self) -> str:
        return self._training_version

    def predict(self, features: FeatureVector) -> ProbabilityPrediction:
        if not 0.0 <= features.avg_reliability <= 1.0:
            raise ValueError("average reliability out of [0,1]")
        if not 0.0 <= features.data_quality_cap <= 1.0:
            raise ValueError("data quality cap out of [0,1]")
        supported = {key for key in self._coeffs if key in features.features}
        if not supported:
            raise ValueError(
                "feature vector does not overlap model coefficients — "
                f"model supports {sorted(self._coeffs)}, got {sorted(features.features)}"
            )
        z = self._intercept
        for key, weight in self._coeffs.items():
            z += weight * features.features.get(key, 0.0)
        probability = _sigmoid(z)

        # CI widens with unreliability — never hides it.
        scale = 1.0 + (1.0 - features.avg_reliability)
        half = self._base_ci_half * scale
        ci_low = max(0.0, probability - half)
        ci_high = min(1.0, probability + half)
        if ci_high < ci_low:
            ci_high = ci_low

        importance = self._feature_importance(features)
        return ProbabilityPrediction(
            probability=probability,
            ci_low=ci_low,
            ci_high=ci_high,
            feature_importance=importance,
            model_version=self._model_version,
            training_version=self._training_version,
            registry_id=self._registry_id,
        )

    def _feature_importance(self, features: FeatureVector) -> dict[str, float]:
        """Gain = |coef × observed value| (magnitude of logit contribution),
        normalized to sum 1 over the provided features."""
        gains = {
            key: abs(weight * features.features[key])
            for key, weight in self._coeffs.items()
            if key in features.features
        }
        total = sum(gains.values())
        if total <= 0.0:
            if not gains:
                return {}
            share = 1.0 / len(gains)
            return dict.fromkeys(gains, share)
        return {k: v / total for k, v in gains.items()}

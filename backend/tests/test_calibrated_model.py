"""Calibrated GLM: prediction contract, CI invariant, feature importance."""

from __future__ import annotations

import pytest

from scout.application.ml_ports import FeatureVector
from scout.application.ports import ModelRecord
from scout.infrastructure.ml.calibrated_model import CalibratedLogisticModel

ACTIVE_RECORD = ModelRecord(
    model_name="calibrated-glm",
    model_version="v2",
    training_version="t2",
    status="active",
    params={
        "intercept": -1.0,
        "coefficients": {"expected_threat_p90": 1.5, "pressing_intensity": 0.5},
        "ci_half_width": 0.1,
    },
    metrics_snapshot={"brier": 0.18},
    artifact_uri="s3://bucket/glm-v2",
)


def test_rejects_non_active_model() -> None:
    from dataclasses import replace

    record = replace(ACTIVE_RECORD, status="candidate")
    with pytest.raises(ValueError):
        CalibratedLogisticModel(record)


def test_predict_contract() -> None:
    model = CalibratedLogisticModel(ACTIVE_RECORD)
    pred = model.predict(
        FeatureVector(
            features={"expected_threat_p90": 0.9, "pressing_intensity": 0.8},
            avg_reliability=0.9,
            data_quality_cap=0.95,
            season=2025,
        )
    )
    assert 0.0 <= pred.probability <= 1.0
    assert pred.ci_low <= pred.probability <= pred.ci_high
    assert abs(sum(pred.feature_importance.values()) - 1.0) < 1e-6
    assert pred.model_version == "v2"
    assert pred.training_version == "t2"


def test_positive_feature_raises_probability() -> None:
    model = CalibratedLogisticModel(ACTIVE_RECORD)
    low_features = {"expected_threat_p90": -2.0, "pressing_intensity": -2.0}
    high_features = {"expected_threat_p90": 2.0, "pressing_intensity": 2.0}
    low = model.predict(FeatureVector(low_features, 0.9, 0.95, 2025))
    high = model.predict(FeatureVector(high_features, 0.9, 0.95, 2025))
    assert high.probability > low.probability


def test_low_reliability_widens_ci() -> None:
    model = CalibratedLogisticModel(ACTIVE_RECORD)
    confident = model.predict(FeatureVector({"expected_threat_p90": 1.0}, 1.0, 0.95, 2025))
    shaky = model.predict(FeatureVector({"expected_threat_p90": 1.0}, 0.1, 0.95, 2025))
    assert (shaky.ci_high - shaky.ci_low) > (confident.ci_high - confident.ci_low)


def test_empty_feature_vector_is_rejected() -> None:
    from dataclasses import replace

    params = {"intercept": 0.0, "coefficients": {}, "ci_half_width": "wide"}
    record = replace(ACTIVE_RECORD, params=params)
    model = CalibratedLogisticModel(record)
    with pytest.raises(ValueError, match="does not overlap"):
        model.predict(FeatureVector({}, 0.8, 0.9, 2025))


def test_zero_contribution_features_still_have_importance() -> None:
    model = CalibratedLogisticModel(ACTIVE_RECORD)
    prediction = model.predict(FeatureVector({"expected_threat_p90": 0.0}, 0.8, 0.9, 2025))
    assert prediction.feature_importance == {"expected_threat_p90": 1.0}

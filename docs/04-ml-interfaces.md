# 04 — ML interfaces

## 1. Principles

- **LLMs never compute.** No metric, no percentile, no statistic is
  produced by an LLM. LLMs only *explain verified outputs* handed to them.
- Every prediction ships: prediction, confidence, confidence interval,
  evidence, feature importance, training version, model version,
  data quality grade. **Nothing in the contract may be omitted.**
- Never hide uncertainty: a thin baseline widens the CI and downgrades
  the confidence — not the prose.

## 2. Ports (compile-time contracts, `application/ml_ports.py`)

```python
class ProbabilityModel(Protocol):
    @property
    def model_version(self) -> str: ...
    @property
    def training_version(self) -> str: ...

    def predict(self, features: FeatureVector) -> ProbabilityPrediction:
        """probability + CI + per-feature importance + data quality"""

class RulesScorer(Protocol):
    def score(self, role: Role, metrics: MetricBundle) -> RulesCheckResult:
        """deterministic weighted role-fit, explainable per requirement"""

class Explainer(Protocol):
    def explain(self, record: DecisionRecord) -> str | None:
        """maps VERIFIED evidence -> grounded prose; returns None when off"""
```

## 3. The hybrid pipeline

```
ContextualMetrics ──► RulesScorer ──► rules_component (deterministic)
                   │
                   └─► ProbabilityModel ──► probability + CI + importance
                                             (feature vector built ONLY from
                                              verified contextual metrics)
        combine(weights, reliability) → DecisionScore
           confidence = f(rules_agreement, model_calibration, data_quality,
                          minutes_reliability)
```

Design intent:

1. **RulesScorer** — deterministic, auditable, no ML risk. Handles
   hard constraints (position eligibility, minutes threshold, role
   requirements). Explains each matched/missed requirement.
2. **ProbabilityModel** — calibrated, versioned. Baseline = logistic
   GLM over standardized contextual features pinned to
   `training_version`; artifact in `model_registry`. Swappable for a
   tree/embedding model later without touching the pipeline.
3. **Combine** — weights are config; agreement between deterministic and
   learned components modulates final confidence (a "two-source
   agreement" signal). Insufficient reliability ⇒ `INSUFFICIENT_DATA`,
   not a confident guess.

## 4. Trust mechanics

- `confidence ∈ (0,1)` computed from component agreement, calibration
  score, data-quality grade, and minutes reliability.
- `ci_low/ci_high` widen monotonically as samples fall below
  minimum-games-underpinning and as `data_quality_grade` degrades.
- Neurips-style: when `minutes < MGU`, we say so in the record
  (`explanation`) and cap confidence — never fudge the number.
- Feature importance comes from the model's explainer
  (GLM: standardized coefficients; later: SHAP). It explains *features*,
  never invents indices.

## 5. LLM explainer guardrails

Adapter in `infrastructure/llm/`. Given only a **verified DecisionRecord**
it:
- references only `evidence[]` ids/values present in the record
  (prompt pins the evidence set verbatim; contract check asserts every
  claims maps to a row),
- is forbidden from emitting a number not in the record,
- is off by default (`options.explain_llm=false`) — the audit contract
  stands without it.

## 6. Registry & reproducibility

- `model_registry` row per deploy; `UNIQUE (model_name, model_version)`.
- A decision stores `model_version` + `training_version`; replay = re-run
  the pinned artifact on the pinned feature definitions → byte-identical
  evidence. `audit_events` records every state change.
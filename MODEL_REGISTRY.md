# MODEL_REGISTRY

> Every model artifact is pinned: model version, training version, parameters,
> evaluation snapshot, status, artifact URI. Re-derivation from registry +
> feature code must reproduce byte-identical output (golden records).

## Registry ledger (curated store `model_registry` + baseline)

| Name | Version | Training version | Status | Component | Coefficients (params) | Eval snapshot | Artifact |
|------|---------|------------------|--------|-----------|----------------------|---------------|----------|
| `calibrated-glm` | `calibrated-glm-v1` | `features-2026-01` | active | ProbabilityModel (logistic GLM) | intercept −0.9; xT 1.6, carries 1.1, final-third 0.9, press 0.8, sprints 0.6; ci_half_width 0.15 | log_loss 0.55, coverage 0.90 (seed placeholder, not trained on real data) | `registry://calibrated-glm/calibrated-glm-v1` |
| `rules-scorer` | `role-rules-v0` | `features-2026-01` | active | RulesScorer (deterministic role-fit) | state weights = DEFAULT_GAME_STATE_WEIGHTS | — | `built-in` |

> **Honesty flag**: coefficients and eval snapshot above are **seed placeholders**
> for local pipeline exercising, NOT a trained model. FAZ 079/081/083 replace them
> with real training + calibration. Nothing downstream implies otherwise.

## Rules for promotion (FAZ 082)
1. A model is `candidate` until validated on temporal splits + calibration
   thresholds (SM-01) + golden-record replay.
2. Promotion to `active` requires an approved Model Card (FAZ 085) and an owner.
3. Any change that alters output bytes requires a new version + regression review.
4. `active` is unique per `model_name`; `champion-challenger` at FAZ 089.

## Inference contract (decisions table)
Every decision row stores `model_version` + `training_version`; the Decision
record exposes them to consumers (REQ-ENG-001).
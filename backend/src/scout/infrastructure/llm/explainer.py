"""Guarded LLM explainer.

Explainer implementation that is *incapable* of inventing numbers: it restates
only the verified evidence already in the decision record. When
``enabled`` is False it returns None (the audit contract stands without it).
A remote-LLM adapter implementing the same Protocol may be swapped in behind
``infrastructure/llm/`` — the guardrail (evidence-only grounding) is a
contract, not an implementation detail.
"""

from __future__ import annotations

from scout.domain.decisions.entities import Decision


class GuardedEvidenceExplainer:
    """Template explainer that only ever restates verified outputs."""

    def __init__(self, enabled: bool = False) -> None:
        self._enabled = enabled

    def enabled(self) -> bool:
        return self._enabled

    def explain(self, decision: Decision) -> str | None:
        if not self._enabled:
            return None
        r = decision.result
        if not r.evidence:
            return (
                f"Decision {decision.id}: {r.verdict.value}. "
                "No evidence rows were available; treat as low-information."
            )
        lines = [
            f"Verdict {r.verdict.value} (score {r.score:.2f}, "
            f"model P={r.probability:.2f}, confidence {r.confidence:.2f})."
        ]
        for item in r.evidence:
            lines.append(
                f"- {item.metric_key}: p{item.percentile * 100:.0f} "
                f"percentile ({item.per90:.2f} per 90) vs versioned league "
                f"norms; opponent quality {item.opponent_quality_index:.2f}, "
                f"league strength {item.league_strength_index:.2f}, "
                f"reliability {item.reliability:.2f}, source {item.source}@{item.version}."
            )
        return "\n".join(lines)

"""EVALUATE — grounded current-state evaluation of a business from its reviews ALONE.

Holds for ANY Google-review input because every quantity is derived from the corpus, relative
to itself: prevalence, severity, recency, validity, Infonomics IVI/BVI, loss channels, priority.
No external/client numbers are used and NO euro figure is ever produced here — the € is a
separate, client-gated layer that fails closed. Missing signals (e.g. no parseable dates) fail
closed too: they are flagged, never defaulted.
"""
from .current_state import (
    CurrentStateEvaluation, PainEvaluation, build_evaluation_graph,
    evaluate_current_state, gate_evaluation,
)

__all__ = [
    "CurrentStateEvaluation", "PainEvaluation", "build_evaluation_graph",
    "evaluate_current_state", "gate_evaluation",
]

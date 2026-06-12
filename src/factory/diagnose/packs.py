"""Segment packs — the per-segment CONTENT the invariant DIAGNOSE nodes consume.

`clinic_frontdesk` is pack #1: the dental/medical front-desk taxonomy + refine hints +
thresholds, hand-authored and calibrated to that segment. It is NOT factory code — the
nodes never import it; the factory loads it as data. A different segment = a different
pack (authored, or later derived from the corpus), with the nodes unchanged.
"""

from __future__ import annotations

from ..state import DiagnoseConfig, PainCategory
from .taxonomy import TAXONOMY

# hand-tuned residual lexicon (segment content — was fused into nodes._RESIDUAL_HINTS)
_CLINIC_RESIDUAL_HINTS = {
    "staff_conduct": ["terrible", "horrible", "worst", "avoid", "disappoint", "never again",
                      "not recommend", "do not recommend", "disgrace", "appalling"],
}


def clinic_frontdesk() -> DiagnoseConfig:
    cats = [PainCategory(id=c.id, label=c.label, severity=c.severity, scope=c.scope,
                         keywords=list(c.keywords), finding=c.finding, anchors=list(c.anchors))
            for c in TAXONOMY]
    return DiagnoseConfig(
        categories=cats,
        residual_hints=_CLINIC_RESIDUAL_HINTS,
        min_frequency=3,        # calibrated to the Turó Park corpus size — segment content
        coverage_floor=0.60,
        max_refine=1,
    )

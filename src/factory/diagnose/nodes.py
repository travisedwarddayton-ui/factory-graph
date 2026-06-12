"""DIAGNOSE sub-graph nodes — a genuine generate→evaluate→refine decomposition,
fully deterministic so the same reviews always yield the same clusters.

  ingest → classify → aggregate → evaluate ─pass→ END
                          ▲                  └refine→ refine_residual ┘ (bounded)

Determinism (idempotency): substring lexicon match + stable sorts + content_hash.
The classifier is behind one function; an LLM classifier can later swap in here,
pinned (temperature 0) + cached on content_hash, without changing the graph.
"""

from __future__ import annotations

import hashlib

from ..state import Evidence, PainCluster
from .state import DiagnoseState
from .taxonomy import BY_ID, TAXONOMY

MIN_FREQUENCY = 3
COVERAGE_FLOOR = 0.60
MAX_REFINE = 1

# secondary lexicon used only on residual (unmatched) complaints during refine
_RESIDUAL_HINTS = {
    "staff_conduct": ("terrible", "horrible", "worst", "avoid", "disappoint", "never again",
                      "not recommend", "do not recommend", "disgrace", "appalling"),
}


def _hash(reviews) -> str:
    blob = "\n".join(f"{r.rating}|{r.text.strip()}" for r in sorted(reviews, key=lambda r: r.text))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _match(text: str, keywords) -> bool:
    t = text.lower()
    return any(k in t for k in keywords)


# --------------------------------------------------------------------------- #
def ingest(state: DiagnoseState) -> dict:
    """Corpus already loaded into state.reviews by the caller; stamp the idempotency hash."""
    return {"content_hash": _hash(state.reviews)}


def classify(state: DiagnoseState) -> dict:
    """Per-review labels against the fixed taxonomy (deterministic substring match)."""
    labels: list[list[str]] = []
    for r in state.reviews:
        hits = [c.id for c in TAXONOMY if _match(r.text, c.keywords)]
        labels.append(hits)
    return {"labels": labels}


def aggregate(state: DiagnoseState) -> dict:
    """Labels → PainClusters: frequency, severity, scope, and real evidence quotes.

    Evidence selection is deterministic: lowest rating first, then shortest text, then
    lexicographic — so the same corpus always surfaces the same quotes."""
    clusters: list[PainCluster] = []
    for cat in TAXONOMY:
        idxs = [i for i, ls in enumerate(state.labels) if cat.id in ls]
        if len(idxs) < state.min_frequency:
            continue
        # evidence specificity: pick quotes that exemplify THIS pain — non-clinical for an
        # operational cluster, matching the fewest other categories, then lowest rating, shortest.
        def _spec_key(i: int):
            labs = state.labels[i]
            text = state.reviews[i].text.lower()
            clinical_conflict = 1 if (cat.scope == "operational" and "clinical_quality" in labs) else 0
            strength = sum(1 for k in cat.keywords if k in text)   # how strongly it matches THIS pain
            r = state.reviews[i]
            return (clinical_conflict, -strength, r.rating, len(r.text), r.text)

        ordered = sorted(idxs, key=_spec_key)
        evidence = [Evidence(kind="review",
                             content=(state.reviews[i].text[:160] + "…")
                             if len(state.reviews[i].text) > 160 else state.reviews[i].text)
                    for i in ordered[:3]]
        clusters.append(PainCluster(id=cat.id, label=cat.label, frequency=len(idxs),
                                    severity=cat.severity, scope=cat.scope, evidence=evidence))
    matched = sum(1 for ls in state.labels if ls)
    coverage = matched / len(state.reviews) if state.reviews else 0.0
    return {"clusters": clusters, "coverage": round(coverage, 3)}


def evaluate(state: DiagnoseState) -> dict:
    """Internal gate: at least one operational cluster above floor, and coverage met."""
    issues: list[str] = []
    if not any(c.scope == "operational" for c in state.clusters):
        issues.append("DIAGNOSE: no operational pain cluster above frequency floor")
    if state.coverage < state.coverage_floor:
        issues.append(f"DIAGNOSE: coverage {state.coverage} below floor {state.coverage_floor} "
                      f"(taxonomy may be missing a category for this segment)")
    return {"issues": issues}


def refine_residual(state: DiagnoseState) -> dict:
    """Bounded refine: re-label unmatched complaints with a secondary lexicon, bump counter."""
    labels = [list(ls) for ls in state.labels]
    for i, (r, ls) in enumerate(zip(state.reviews, labels)):
        if ls:
            continue
        for cid, hints in _RESIDUAL_HINTS.items():
            if _match(r.text, hints):
                labels[i].append(cid)
    return {"labels": labels, "refine_count": state.refine_count + 1}


# --------------------------------------------------------------------------- #
def route_after_eval(state: DiagnoseState) -> str:
    if not state.issues:
        return "done"
    if state.refine_count < state.max_refine:
        return "refine"
    return "done"   # coverage still low → emit clusters + the coverage issue, don't loop forever

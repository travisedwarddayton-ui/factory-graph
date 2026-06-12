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


def _hash(reviews) -> str:
    blob = "\n".join(f"{r.rating}|{r.text.strip()}" for r in sorted(reviews, key=lambda r: r.text))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _match(text: str, keywords) -> bool:
    t = text.lower()
    return any(k in t for k in keywords)


def _clean_quote(text: str, limit: int = 120) -> str:
    """Normalize whitespace and cut at a WORD boundary (never mid-word) for on-screen use."""
    t = " ".join(text.split())
    if len(t) <= limit:
        return t
    return t[:limit].rsplit(" ", 1)[0].rstrip(",.;:!") + "…"


# --------------------------------------------------------------------------- #
def ingest(state: DiagnoseState) -> dict:
    """Corpus already loaded into state.reviews by the caller; stamp the idempotency hash."""
    return {"content_hash": _hash(state.reviews)}


def classify(state: DiagnoseState) -> dict:
    """Per-review labels against the loaded segment taxonomy (deterministic substring match)."""
    labels: list[list[str]] = []
    for r in state.reviews:
        hits = [c.id for c in state.config.categories if _match(r.text, c.keywords)]
        labels.append(hits)
    return {"labels": labels}


def aggregate(state: DiagnoseState) -> dict:
    """Labels → PainClusters: frequency, severity, scope, and real evidence quotes.

    Evidence selection is deterministic: lowest rating first, then shortest text, then
    lexicographic — so the same corpus always surfaces the same quotes."""
    clinical_ids = {c.id for c in state.config.categories if c.scope == "clinical"}
    clusters: list[PainCluster] = []
    for cat in state.config.categories:
        idxs = [i for i, ls in enumerate(state.labels) if cat.id in ls]
        if len(idxs) < state.config.min_frequency:
            continue
        # on-screen support quotes: prefer a quote with an ANCHOR phrase for this pain,
        # not dominated by a clinical-scope category, then strongest match, lowest rating, shortest.
        def _spec_key(i: int):
            labs = state.labels[i]
            text = state.reviews[i].text.lower()
            clinical_conflict = 1 if (cat.scope == "operational"
                                      and any(cid in labs for cid in clinical_ids)) else 0
            anchor_miss = 1 if (cat.anchors and not any(a in text for a in cat.anchors)) else 0
            strength = sum(1 for k in cat.keywords if k in text)
            r = state.reviews[i]
            return (clinical_conflict, anchor_miss, -strength, r.rating, len(r.text), r.text)

        ordered = sorted(idxs, key=_spec_key)
        evidence = [Evidence(kind="review", content=_clean_quote(state.reviews[i].text))
                    for i in ordered[:3]]
        clusters.append(PainCluster(id=cat.id, label=cat.label, frequency=len(idxs),
                                    severity=cat.severity, scope=cat.scope,
                                    finding=cat.finding, evidence=evidence))
    matched = sum(1 for ls in state.labels if ls)
    coverage = matched / len(state.reviews) if state.reviews else 0.0
    return {"clusters": clusters, "coverage": round(coverage, 3)}


def evaluate(state: DiagnoseState) -> dict:
    """Internal gate: at least one operational cluster above floor, and coverage met."""
    issues: list[str] = []
    if not any(c.scope == "operational" for c in state.clusters):
        issues.append("DIAGNOSE: no operational pain cluster above frequency floor")
    if state.coverage < state.config.coverage_floor:
        issues.append(f"DIAGNOSE: coverage {state.coverage} below floor {state.config.coverage_floor} "
                      f"(the loaded taxonomy may be missing a category for this segment)")
    return {"issues": issues}


def refine_residual(state: DiagnoseState) -> dict:
    """Bounded refine: re-label unmatched complaints with the segment's residual lexicon."""
    labels = [list(ls) for ls in state.labels]
    for i, (r, ls) in enumerate(zip(state.reviews, labels)):
        if ls:
            continue
        for cid, hints in state.config.residual_hints.items():
            if _match(r.text, hints):
                labels[i].append(cid)
    return {"labels": labels, "refine_count": state.refine_count + 1}


# --------------------------------------------------------------------------- #
def route_after_eval(state: DiagnoseState) -> str:
    if not state.issues:
        return "done"
    if state.refine_count < state.config.max_refine:
        return "refine"
    return "done"   # coverage still low → emit clusters + the coverage issue, don't loop forever

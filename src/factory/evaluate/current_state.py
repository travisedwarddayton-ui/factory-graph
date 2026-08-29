"""Current-state evaluation — a corpus-grounded scoring over a Diagnosis.

Pipeline (LangGraph): classify_channels (LLM, generative) → assemble (deterministic compute)
→ gate (deterministic hard invariants) → retry classify (bounded) on a channel gate-fail.

Every number is grounded in the review corpus, relative to itself. NOTHING is assumed:
- recency/timeliness comes from parseable review dates, or it is None + flagged (never 0.5).
- the € projection is NOT here — `money` is permanently None; € is a separate client-gated layer.
The scoring WEIGHTS (severity 1.5/1.0/0.7, relevance 1.0/0.3, validity target = 3 quotes) are the
declared methodology, reused from the Infonomics layer — not fabricated data.
"""
from __future__ import annotations

from typing import Any, TypedDict

from pydantic import BaseModel, Field
from langgraph.graph import END, START, StateGraph

from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, Review
from ..quantify.infonomics import (
    LOSS_CHANNELS, _SEV_W, _VALIDITY_TARGET, classify_loss_channels, corpus_timeliness,
)


# ── output contract ───────────────────────────────────────────────────────────────────
class PainEvaluation(BaseModel):
    label: str
    finding: str
    scope: str                                  # addressable | out_of_scope
    frequency: int
    prevalence: float                           # freq / Σfreq — share of identified complaint signal (Σ=1)
    severity: str                               # GROUNDED in supporting-review ratings (low/med/high)
    severity_weight: float                      # 1.5 / 1.0 / 0.7 (declared scheme)
    mean_rating: float | None = None            # mean star rating of supporting reviews (None = ungrounded)
    severity_intensity: float | None = None     # (3 − mean_rating)/2 ∈ [0,1] — measured dissatisfaction
    validity: float                             # min(1, #quotes / 3) — grounding strength
    relevance: float                            # 1.0 addressable / 0.3 out-of-scope
    ivi: float | None = None                    # Infonomics intrinsic value index (None if recency ungrounded)
    bvi: float | None = None                    # Infonomics business value index (None if recency ungrounded)
    loss_channels: list[str] = Field(default_factory=list)
    severity_weighted_prevalence: float = 0.0   # prevalence × severity_weight
    priority_score: float = 0.0                 # prevalence × severity_weight × relevance
    priority_rank: int = 0                      # 1 = highest priority


class CurrentStateEvaluation(BaseModel):
    segment: str = ""
    review_total: int = 0                        # 0 if the raw corpus wasn't supplied
    complaint_total: int = 0                     # distinct complaining reviews (or Σfreq signal base)
    complaint_share: float | None = None         # complaints / reviews (None if review_total unknown)
    timeliness: float | None = None              # corpus recency 0–1 (None if no parseable dates — FAIL CLOSED)
    timeliness_note: str = ""
    pains: list[PainEvaluation] = Field(default_factory=list)
    diagnosis_coverage: float = 0.0              # how well the pains explain the corpus (from DIAGNOSE)
    addressable_count: int = 0
    out_of_scope_count: int = 0
    severity_mix_index: float | None = None      # 0–1: prevalence-weighted GROUNDED dissatisfaction intensity
    severity_note: str = ""                       # how severity_mix_index was grounded, or why it failed closed
    money: None = None                           # € is a SEPARATE client-gated layer — never computed here
    flags: list[str] = Field(default_factory=list)


# ── deterministic assembly ────────────────────────────────────────────────────────────
def _assemble(diagnosis: Diagnosis, segment: str, channels: dict[str, list[str]],
              reviews: list[Review] | None, review_total: int, complaint_total: int
              ) -> CurrentStateEvaluation:
    sigma = sum(p.frequency for p in diagnosis.pains) or 1
    # recency: grounded from dates, or FAIL CLOSED (None) — never the 0.5 default
    timeliness: float | None
    note: str
    if reviews:
        t, note = corpus_timeliness(reviews)
        if "default" in note.lower() or "no parseable" in note.lower():
            timeliness, note = None, "timeliness ungrounded — no parseable review dates (fail closed)"
        else:
            timeliness = t
    else:
        timeliness, note = None, "timeliness ungrounded — raw reviews not supplied (fail closed)"

    rows: list[PainEvaluation] = []
    for p in diagnosis.pains:
        prevalence = round(p.frequency / sigma, 4)
        sev_w = _SEV_W.get(p.severity, 1.0)
        validity = round(min(1.0, len(p.quotes) / _VALIDITY_TARGET), 3)
        relevance = 1.0 if p.scope == "addressable" else 0.3
        swp = round(prevalence * sev_w, 4)
        # IVI/BVI depend on recency → only when timeliness is grounded, else None (honest)
        if timeliness is not None:
            ivi = round(validity * 1.0 * prevalence * timeliness, 4)        # scarcity = 1.0 (proprietary VoC)
            bvi = round(relevance * validity * prevalence * timeliness, 4)
        else:
            ivi = bvi = None
        rows.append(PainEvaluation(
            label=p.label, finding=p.finding, scope=p.scope, frequency=p.frequency,
            prevalence=prevalence, severity=p.severity, severity_weight=sev_w,
            mean_rating=p.mean_rating, severity_intensity=p.severity_intensity,
            validity=validity, relevance=relevance, ivi=ivi, bvi=bvi,
            loss_channels=channels.get(p.label, ["reputation"]),
            severity_weighted_prevalence=swp,
            priority_score=round(prevalence * sev_w * relevance, 4)))

    rows.sort(key=lambda r: -r.priority_score)
    for i, r in enumerate(rows, 1):
        r.priority_rank = i

    addr = [r for r in rows if r.scope == "addressable"]
    # severity-mix index: prevalence-weighted mean of GROUNDED dissatisfaction intensity (from ratings).
    # Fails closed to None if any addressable pain lacks a grounded intensity (no rated support).
    intens = [r for r in addr if r.severity_intensity is not None]
    if addr and len(intens) == len(addr):
        wsum = sum(r.prevalence for r in addr) or 1
        smix = round(sum(r.prevalence * r.severity_intensity for r in addr) / wsum, 4)
        smix_note = f"grounded in star ratings of supporting reviews ({len(addr)} addressable pains)"
    else:
        smix = None
        smix_note = ("severity ungrounded — supporting-review ratings unavailable for "
                     f"{len(addr) - len(intens)}/{len(addr)} addressable pains (fail closed)")

    return CurrentStateEvaluation(
        segment=segment, review_total=review_total,
        complaint_total=(complaint_total or sigma),
        complaint_share=(round(complaint_total / review_total, 4)
                         if (review_total and complaint_total) else None),
        timeliness=timeliness, timeliness_note=note, pains=rows,
        diagnosis_coverage=diagnosis.coverage,
        addressable_count=len(addr), out_of_scope_count=len(rows) - len(addr),
        severity_mix_index=smix, severity_note=smix_note)


# ── gate: deterministic hard invariants (truth-value checks) ──────────────────────────
def gate_evaluation(ev: CurrentStateEvaluation, diagnosis: Diagnosis) -> list[str]:
    v: list[str] = []
    if sorted(p.label for p in diagnosis.pains) != sorted(r.label for r in ev.pains):
        v.append("issue set != diagnosis pains (dropped or invented an issue)")
    for r in ev.pains:
        for k, val in (("prevalence", r.prevalence), ("validity", r.validity),
                       ("relevance", r.relevance)):
            if not (0.0 - 1e-9 <= val <= 1.0 + 1e-9):
                v.append(f"[{r.label[:28]}] {k}={val} out of [0,1]")
        for k, val in (("ivi", r.ivi), ("bvi", r.bvi), ("severity_intensity", r.severity_intensity)):
            if val is not None and not (0.0 - 1e-9 <= val <= 1.0 + 1e-9):
                v.append(f"[{r.label[:28]}] {k}={val} out of [0,1]")
        if r.priority_score < -1e-9:                 # a ranking score (unbounded above), not a probability
            v.append(f"[{r.label[:28]}] priority_score={r.priority_score} negative")
        if not r.loss_channels or any(c not in LOSS_CHANNELS for c in r.loss_channels):
            v.append(f"[{r.label[:28]}] invalid/empty loss channels {r.loss_channels}")
    ranks = sorted(r.priority_rank for r in ev.pains)
    if ranks != list(range(1, len(ev.pains) + 1)):
        v.append(f"priority ranks not a clean 1..n permutation: {ranks}")
    s = sum(r.prevalence for r in ev.pains)
    if ev.pains and not (0.98 <= s <= 1.02):
        v.append(f"prevalence shares sum to {s:.3f}, expected ~1.0")
    if ev.money is not None:
        v.append("€ leaked into the current-state evaluation (must stay client-gated)")
    if ev.timeliness is None and "fail closed" not in ev.timeliness_note:
        v.append("timeliness is None but not flagged as fail-closed")
    return v


# ── LangGraph: classify (LLM) → assemble → gate → retry|end ───────────────────────────
class _S(TypedDict, total=False):
    diagnosis: Diagnosis
    reviews: Any
    segment: str
    review_total: int
    complaint_total: int
    channels: dict
    evaluation: Any
    flags: list
    attempt: int


def build_evaluation_graph(llm: LLMClient, max_channel_retries: int = 2):
    def classify(s: _S) -> dict:
        pains = s["diagnosis"].pains
        try:
            ch = classify_loss_channels(pains, llm)
        except Exception:
            ch = {}
        for p in pains:                                   # never leave a pain without a channel
            ch.setdefault(p.label, ["reputation"])
        return {"channels": ch, "attempt": s.get("attempt", 0) + 1}

    def assemble(s: _S) -> dict:
        ev = _assemble(s["diagnosis"], s.get("segment", ""), s["channels"],
                       s.get("reviews"), s.get("review_total", 0), s.get("complaint_total", 0))
        return {"evaluation": ev}

    def gate(s: _S) -> dict:
        flags = gate_evaluation(s["evaluation"], s["diagnosis"])
        ev = s["evaluation"]; ev.flags = flags
        return {"flags": flags, "evaluation": ev}

    def route(s: _S) -> str:
        flags = s.get("flags", [])
        channel_fail = any("loss channels" in f for f in flags)
        if channel_fail and s.get("attempt", 1) <= max_channel_retries:
            return "classify"
        return "end"

    g = StateGraph(_S)
    for n, f in [("classify", classify), ("assemble", assemble), ("gate", gate)]:
        g.add_node(n, f)
    g.add_edge(START, "classify"); g.add_edge("classify", "assemble"); g.add_edge("assemble", "gate")
    g.add_conditional_edges("gate", route, {"classify": "classify", "end": END})
    return g.compile()


def evaluate_current_state(diagnosis: Diagnosis, segment: str, llm: LLMClient,
                           reviews: list[Review] | None = None, review_total: int = 0,
                           complaint_total: int = 0) -> CurrentStateEvaluation:
    graph = build_evaluation_graph(llm)
    out = graph.invoke({"diagnosis": diagnosis, "reviews": reviews, "segment": segment,
                        "review_total": review_total, "complaint_total": complaint_total},
                       {"recursion_limit": 25})
    return out["evaluation"]

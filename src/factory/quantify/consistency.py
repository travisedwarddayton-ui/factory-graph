"""Logical-consistency QA for QUANTIFY — asserts the TRUTH VALUE of the Infonomics calculations.

Two classes of check, handled differently (this distinction is load-bearing):

  HARD invariants  — must hold for ANY correct run; they are deterministic facts about the
                     arithmetic (bounds, formula re-derivation, ordering, sum decomposition).
                     A violation is a CODE BUG → it ESCALATES (raises) immediately. Re-running
                     deterministic math cannot fix it, so looping would be an infinite loop /
                     green theater.

  RETRYABLE checks — depend on the ONE non-deterministic step (LLM channel classification).
                     A failure can be a transient bad generation, so the run is REPEATED
                     (bounded) before escalating.

NOTE: these verify the calculations are self-consistent, NOT that the inputs are good. An
upstream data defect (e.g. DIAGNOSE fragmentation double-counting) produces arithmetically
consistent output and will PASS here — catching that is DIAGNOSE's job, not this gate's.
"""

from __future__ import annotations

import math

from ..diagnose.reviews_diagnostics import Diagnosis
from .infonomics import LOSS_CHANNELS, QuantifyModel, Review, UnitEconomics, quantify

_ITOL = 0.01        # index rounding tolerance (terms 3dp, indices 4dp)


class QuantifyConsistencyError(AssertionError):
    """Raised when a HARD invariant fails — a deterministic bug, not a transient."""

    def __init__(self, violations: list[str]):
        self.violations = violations
        super().__init__("QUANTIFY hard-invariant violation(s):\n  - " + "\n  - ".join(violations))


def _approx(a: float, b: float, abs_tol: float = 0.05, rel_tol: float = 1e-3) -> bool:
    return abs(a - b) <= max(abs_tol, rel_tol * max(abs(a), abs(b)))


def hard_invariants(model: QuantifyModel, diagnosis: Diagnosis,
                    econ: UnitEconomics | None = None) -> list[str]:
    """Deterministic truth-value checks on the calculations. [] == all true."""
    v: list[str] = []

    # (0) coverage: QUANTIFY neither drops nor invents issues
    if sorted(p.label for p in diagnosis.pains) != sorted(i.pain_label for i in model.issues):
        v.append(f"issue set != diagnosis pains ({len(model.issues)} vs {len(diagnosis.pains)})")

    horizon = (econ.horizon_T / econ.horizon_t) if (econ and econ.horizon_t) else 1.0

    for i in model.issues:
        tag = f"[{i.pain_label[:32]}]"
        # term & index bounds
        for k, val in i.terms.items():
            if not (-1e-9 <= val <= 1 + 1e-9):
                v.append(f"{tag} term {k}={val} out of [0,1]")
        if not (0 <= i.ivi <= 1):
            v.append(f"{tag} IVI {i.ivi} out of [0,1]")
        if not (0 <= i.bvi <= 1):
            v.append(f"{tag} BVI {i.bvi} out of [0,1]")
        # formula re-derivation (the actual truth-value of IVI/BVI)
        if i.terms:
            t = i.terms
            ivi_r = t.get("validity", 0) * t.get("scarcity", 0) * t.get("coverage", 0) * t.get("useful_life", 0)
            bvi_r = t.get("relevance", 0) * t.get("validity", 0) * t.get("coverage", 0) * t.get("timeliness", 0)
            if abs(i.ivi - ivi_r) > _ITOL:
                v.append(f"{tag} IVI {i.ivi} != Validity×Scarcity×Coverage×UsefulLife {ivi_r:.4f}")
            if abs(i.bvi - bvi_r) > _ITOL:
                v.append(f"{tag} BVI {i.bvi} != Relevance×Validity×Coverage×Timeliness {bvi_r:.4f}")
        # attribution ordering & bounds
        if not (0 <= i.attribution_low <= i.attribution_high <= 1):
            v.append(f"{tag} attribution [{i.attribution_low}, {i.attribution_high}] not in monotone [0,1]")
        # channels
        if not i.channels:
            v.append(f"{tag} has no loss channel")
        for c in i.channels:
            if c not in LOSS_CHANNELS:
                v.append(f"{tag} channel '{c}' not in taxonomy")
        # EVI presence must agree with confidence/needs (Mode A vs B)
        has_evi = i.evi_low_eur is not None
        if has_evi == (i.confidence == "directional"):
            v.append(f"{tag} EVI-present={has_evi} contradicts confidence='{i.confidence}'")
        if not has_evi and not i.needs:
            v.append(f"{tag} directional but lists no 'needs'")
        # EVI arithmetic
        if has_evi:
            lo, hi, pt = i.evi_low_eur, i.evi_high_eur, i.evi_point_eur
            if lo < -1e-6:
                v.append(f"{tag} EVI_low {lo} is negative (gross recovered revenue ≥ 0)")
            if lo > hi + 1e-6:
                v.append(f"{tag} EVI_low {lo} > EVI_high {hi}")
            if pt is None or not (lo - 0.05 <= pt <= hi + 0.05):
                v.append(f"{tag} EVI_point {pt} outside [low, high]")
            elif not _approx(pt, math.sqrt(max(lo, 0) * max(hi, 0)), abs_tol=1.0):
                v.append(f"{tag} EVI_point {pt} != geomean(low,high) {math.sqrt(max(lo,0)*max(hi,0)):.2f}")
            # upper bound: capped affected (≤ customers) × value × attr × horizon
            if econ and econ.customers_per_year:
                cap = econ.customers_per_year * (econ.customer_ltv_eur or econ.avg_customer_value_eur or 0) \
                    * i.attribution_high * horizon
                if hi > cap + max(1.0, 1e-6 * cap):
                    v.append(f"{tag} EVI_high {hi} exceeds theoretical cap {cap:.2f}")

    # portfolio sum decomposition
    addr = [i for i in model.issues if i.scope == "addressable" and i.evi_point_eur is not None]
    allp = [i for i in model.issues if i.evi_point_eur is not None]
    if model.recoverable_evi_point_eur is not None and not _approx(
            model.recoverable_evi_point_eur, sum(i.evi_point_eur for i in addr)):
        v.append(f"recoverable_point {model.recoverable_evi_point_eur} != Σ addressable "
                 f"{sum(i.evi_point_eur for i in addr):.2f}")
    if model.problem_evi_point_eur is not None and not _approx(
            model.problem_evi_point_eur, sum(i.evi_point_eur for i in allp)):
        v.append(f"problem_point {model.problem_evi_point_eur} != Σ all {sum(i.evi_point_eur for i in allp):.2f}")
    # addressable ⊆ all
    if None not in (model.recoverable_evi_point_eur, model.problem_evi_point_eur) and \
            model.recoverable_evi_point_eur > model.problem_evi_point_eur + 0.05:
        v.append("recoverable_point > problem_point (addressable must be a subset of all)")
    # recoverable bounds ordering
    if None not in (model.recoverable_evi_low_eur, model.recoverable_evi_point_eur, model.recoverable_evi_high_eur) \
            and not (model.recoverable_evi_low_eur - 0.05 <= model.recoverable_evi_point_eur
                     <= model.recoverable_evi_high_eur + 0.05):
        v.append(f"recoverable point {model.recoverable_evi_point_eur} outside its "
                 f"[{model.recoverable_evi_low_eur}, {model.recoverable_evi_high_eur}]")
    # net = recoverable_point − one-time remediation
    if model.net_recoverable_evi_eur is not None and model.recoverable_evi_point_eur is not None:
        cost = model.remediation_cost_eur or 0
        if not _approx(model.net_recoverable_evi_eur, model.recoverable_evi_point_eur - cost):
            v.append(f"net {model.net_recoverable_evi_eur} != recoverable_point − cost "
                     f"{model.recoverable_evi_point_eur - cost:.2f}")
    return v


def retryable_checks(model: QuantifyModel) -> list[str]:
    """Checks tied to the non-deterministic LLM step — failures may clear on a re-run."""
    out: list[str] = []
    n = len(model.issues)
    if n:
        defaulted = sum(1 for i in model.issues if i.channels == ["reputation"])
        if defaulted / n > 0.8:
            out.append(f"{defaulted}/{n} issues fell back to the default ['reputation'] channel — "
                       f"LLM channel classification likely failed")
    return out


def quantify_qa(diagnosis: Diagnosis, reviews: list[Review], segment: str, llm,
                target: UnitEconomics | None = None, research=None,
                max_attempts: int = 3) -> QuantifyModel:
    """Run QUANTIFY under QA. Hard-invariant violation → raise (deterministic bug, no loop).
    Retryable failure → repeat up to max_attempts, then escalate via a flag (never silently pass)."""
    last: tuple[QuantifyModel, list[str]] | None = None
    for attempt in range(1, max_attempts + 1):
        model = quantify(diagnosis, reviews, segment, llm, target, research)
        hard = hard_invariants(model, diagnosis, target)
        if hard:
            raise QuantifyConsistencyError(hard)          # cannot be fixed by repeating
        soft = retryable_checks(model)
        if not soft:
            model.flags.append(f"QUANTIFY QA: passed all consistency checks (attempt {attempt})")
            return model
        last = (model, soft)
    model, soft = last                                    # type: ignore[misc]
    model.flags.append(f"QUANTIFY QA: ESCALATE — retryable checks still failing after "
                       f"{max_attempts} attempts: {soft}")
    return model

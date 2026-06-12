"""QUANTIFY via Infonomics — GENERAL, segment-agnostic. (Doug Laney's information value models.)

We treat the review-derived diagnosis as an INFORMATION ASSET and value it with Laney's
models. Faithful formulas (source: Laney, *Infonomics*):

    IVI = Validity × Scarcity × Coverage × UsefulLife          (intrinsic, 0–1)
    BVI = Relevance(p) × Validity × Coverage × Timeliness       (business, 0–1)
    EVI = [Revenue(with) − Revenue(without) − CostOfData] × T/t (economic, €)
    PVI = [KPI(with) − KPI(control)] × T/t                      (performance — post-deploy proof, not here)

Laney's terms describe a *dataset*; we apply them to a *review/VoC asset*, so every term
mapping is an explicit adaptation, surfaced in `method` (no hidden assumptions):

    Validity   ← independent corroboration: # distinct grounded quotes for the pain
    Coverage   ← complaint share: freq / total complaints
    Relevance  ← addressable (in our lane) vs out_of_scope
    Timeliness ← recency of the complaint corpus (per-corpus; per-pain dates not tracked yet)
    Scarcity   ← constant 1.0 (a business's own VoC is proprietary; doesn't discriminate pains)
    UsefulLife ← same recency proxy as Timeliness (we don't have a separate decay signal)

Foundational (IVI/BVI) need ONLY review data → always computable, even with no client numbers.
Financial (EVI) needs client unit-economics → else directional € + an explicit escalation.
This is the no-overfit guarantee: nothing segment-specific is in the code; the per-run
numbers come from the diagnosis + the client (or an injected ResearchClient), never baked in.
"""

from __future__ import annotations

import json
import re
from typing import Protocol

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, Pain, Review


# ── injected dependencies ─────────────────────────────────────────────────────────────
class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class ResearchClient(Protocol):
    def lookup(self, query: str) -> list["EvidenceSource"]: ...


LOSS_CHANNELS = ("acquisition", "retention", "wallet_share", "operational", "reputation")
_VALIDITY_TARGET = 3          # this many independent grounded quotes ⇒ validity 1.0
_ATTR_FLOOR = {"high": 0.15, "medium": 0.10, "low": 0.05}
_ATTR_HIGH = 0.40


# ── output contract ───────────────────────────────────────────────────────────────────
class EvidenceSource(BaseModel):
    claim: str
    value: float
    unit: str
    url: str = ""
    independent: bool = False
    geography: str = ""
    confidence: str = "low"


class UnitEconomics(BaseModel):
    provided: bool = False
    customers_per_year: float | None = None
    avg_customer_value_eur: float | None = None
    customer_ltv_eur: float | None = None
    silent_multiplier_low: float | None = None
    silent_multiplier_high: float | None = None
    remediation_cost_eur: float | None = None       # EVI's "Cost of Data" (cost of the fix)
    horizon_T: float = 1.0                           # useful-life periods
    horizon_t: float = 1.0                           # measurement period


class IssueValue(BaseModel):
    pain_label: str
    scope: str
    channels: list[str] = Field(default_factory=list)
    # foundational (0–1) — always computed
    ivi: float = 0.0
    bvi: float = 0.0
    terms: dict[str, float] = Field(default_factory=dict)   # validity/coverage/relevance/timeliness/scarcity/useful_life
    # financial (€) — client-data dependent
    evi_low_eur: float | None = None
    evi_high_eur: float | None = None
    evi_point_eur: float | None = None
    attribution_low: float = 0.0
    attribution_high: float = 0.0
    confidence: str = "low"
    drivers: list[str] = Field(default_factory=list)
    needs: list[str] = Field(default_factory=list)


class QuantifyModel(BaseModel):
    currency: str = "EUR"
    method: list[str] = Field(default_factory=list)        # surfaced adaptations / assumptions
    issues: list[IssueValue] = Field(default_factory=list)
    recoverable_evi_point_eur: float | None = None        # Σ expected EVI over addressable (gross)
    recoverable_evi_low_eur: float | None = None          # Σ EVI bounds over addressable (gross)
    recoverable_evi_high_eur: float | None = None
    remediation_cost_eur: float | None = None             # one-time, solution-wide
    net_recoverable_evi_eur: float | None = None          # recoverable expected − remediation (the headline)
    problem_evi_point_eur: float | None = None            # Σ expected EVI over all issues (gross)
    sources: list[EvidenceSource] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


# ── corpus timeliness (Timeliness / UsefulLife proxy), deterministic ──────────────────
_REL = re.compile(r"(\d+|a|an)\s+(day|week|month|year)s?\s+ago", re.I)


def _recency(date: str) -> float | None:
    """Map a relative review date to a 0–1 recency score (1 = now, decays ~over 3 years)."""
    m = _REL.search(date or "")
    if not m:
        return None
    n = 1 if m.group(1).lower() in ("a", "an") else int(m.group(1))
    months = {"day": n / 30, "week": n / 4.3, "month": n, "year": n * 12}[m.group(2).lower()]
    return max(0.0, 1.0 - months / 36.0)      # linear decay to 0 at 3 years


def corpus_timeliness(reviews: list[Review]) -> tuple[float, str]:
    scores = [r for r in (_recency(rv.date) for rv in reviews) if r is not None]
    if not scores:
        return 0.5, "timeliness defaulted to 0.5 — no parseable review dates"
    return round(sum(scores) / len(scores), 3), f"timeliness from {len(scores)} dated reviews"


# ── foundational indices (IVI/BVI) — review data only, no client numbers needed ───────
def foundational_indices(pain: Pain, total_complaints: int, timeliness: float) -> IssueValue:
    validity = min(1.0, len(pain.quotes) / _VALIDITY_TARGET)
    coverage = (pain.frequency / total_complaints) if total_complaints else 0.0
    relevance = 1.0 if pain.scope == "addressable" else 0.3
    scarcity = 1.0                      # proprietary VoC; constant (see module docstring)
    useful_life = timeliness           # no separate decay signal
    iv = IssueValue(pain_label=pain.label, scope=pain.scope,
                    ivi=round(validity * scarcity * coverage * useful_life, 4),
                    bvi=round(relevance * validity * coverage * timeliness, 4),
                    terms={"validity": round(validity, 3), "coverage": round(coverage, 4),
                           "relevance": relevance, "timeliness": round(timeliness, 3),
                           "scarcity": scarcity, "useful_life": round(useful_life, 3)})
    return iv


# ── loss-channel classification (GENERATIVE) — sets EVI's value basis ─────────────────
_CHANNEL_SYSTEM = (
    "Map each business problem to how it loses money. Allowed channels ONLY: acquisition, "
    "retention, wallet_share, operational, reputation. Return STRICT JSON list of "
    "{label, channels:[..]}. No prose outside JSON."
)


def _parse(raw: str):
    s = raw.strip()
    if s.startswith("```"):
        s = s.strip("`"); s = s[s.find("\n") + 1:] if "\n" in s else s
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        i, j = s.find("["), s.rfind("]")
        return json.loads(s[i:j + 1]) if i != -1 and j > i else []


def classify_loss_channels(pains: list[Pain], llm: LLMClient) -> dict[str, list[str]]:
    items = _parse(llm.complete(_CHANNEL_SYSTEM, "\n".join(f"- {p.label}: {p.finding}" for p in pains)))
    labels = {p.label for p in pains}
    out: dict[str, list[str]] = {}
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and str(it.get("label", "")).strip() in labels:
            chans = [c for c in (str(x).strip().lower() for x in it.get("channels", [])) if c in LOSS_CHANNELS]
            if chans:
                out[str(it["label"]).strip()] = list(dict.fromkeys(chans))
    for p in pains:
        out.setdefault(p.label, ["reputation"])     # a review is itself a reputation signal
    return out


# ── unit economics (client → research → honest unknown) ───────────────────────────────
def resolve_unit_economics(segment: str, target: UnitEconomics | None,
                           research: ResearchClient | None) -> tuple[UnitEconomics, list[EvidenceSource]]:
    if target is not None and target.provided:
        return target, []
    econ = target.model_copy() if target else UnitEconomics()
    sources: list[EvidenceSource] = []
    if research is not None:
        sources = research.lookup(f"customer value and complaint-to-silent ratio for {segment}")
        for s in sources:
            if "ltv" in s.claim.lower() and econ.customer_ltv_eur is None:
                econ.customer_ltv_eur = s.value
            elif "value" in s.claim.lower() and econ.avg_customer_value_eur is None:
                econ.avg_customer_value_eur = s.value
    return econ, sources


# ── EVI (€) per issue ─────────────────────────────────────────────────────────────────
def economic_value(iv: IssueValue, pain: Pain, channels: list[str], econ: UnitEconomics) -> IssueValue:
    iv.channels = channels
    iv.attribution_low = _ATTR_FLOOR.get(pain.severity, 0.10)
    iv.attribution_high = _ATTR_HIGH
    iv.drivers = ["diagnosis.frequency", "bvi", "evi"]

    customer_facing = any(c in ("acquisition", "retention", "reputation", "wallet_share") for c in channels)
    val_low = econ.avg_customer_value_eur if customer_facing else None
    val_high = (econ.customer_ltv_eur or econ.avg_customer_value_eur) if customer_facing else val_low
    sm_lo, sm_hi = econ.silent_multiplier_low, econ.silent_multiplier_high

    if None in (econ.customers_per_year, val_low, val_high, sm_lo, sm_hi):
        for name, v in (("customers_per_year", econ.customers_per_year),
                        ("avg_customer_value_eur", val_low), ("customer_ltv_eur", val_high),
                        ("silent_multiplier", sm_lo)):
            if v is None:
                iv.needs.append(name)
        iv.confidence = "directional"
        return iv

    horizon = (econ.horizon_T / econ.horizon_t) if econ.horizon_t else 1.0
    affected_lo = min(pain.frequency * sm_lo, econ.customers_per_year)
    affected_hi = min(pain.frequency * sm_hi, econ.customers_per_year)
    rev_lo = affected_lo * val_low * iv.attribution_low      # Revenue(with) − Revenue(without)
    rev_hi = affected_hi * val_high * iv.attribution_high
    # GROSS recovered revenue over the horizon. Remediation cost (EVI's "Cost of Data") is a
    # one-time, solution-wide outlay → subtracted ONCE at the portfolio level, NOT per issue.
    iv.evi_low_eur = round(rev_lo * horizon, 2)
    iv.evi_high_eur = round(rev_hi * horizon, 2)
    iv.evi_point_eur = round((rev_lo * rev_hi) ** 0.5 * horizon, 2)   # expected = geomean of bounds
    iv.confidence = "grounded" if econ.provided else "estimated"
    return iv


# ── gate ──────────────────────────────────────────────────────────────────────────────
def gate(model: QuantifyModel, econ: UnitEconomics) -> list[str]:
    flags: list[str] = []
    # EVI point is the geomean of the bounds (an expected value), so it's not an "assertion";
    # the per-issue `confidence` field (grounded|estimated|directional) carries the caveat.
    if not econ.provided and not model.sources:
        flags.append("QUANTIFY: EVI directional only — no client/cited unit-economics; foundational "
                     "IVI/BVI ranking still valid. Provide customer volume + value to compute €.")
    # attribution is never sourced here → always disclose it (no silent assumption)
    flags.append("QUANTIFY: attribution is a conservative model default, not sourced — "
                 "wire a ResearchClient or supply measured PVI to harden it.")
    return flags


# ── orchestrator ──────────────────────────────────────────────────────────────────────
def quantify(diagnosis: Diagnosis, reviews: list[Review], segment: str, llm: LLMClient,
             target: UnitEconomics | None = None, research: ResearchClient | None = None) -> QuantifyModel:
    total = sum(p.frequency for p in diagnosis.pains)
    timeliness, t_note = corpus_timeliness(reviews)
    channels = classify_loss_channels(diagnosis.pains, llm)
    econ, sources = resolve_unit_economics(segment, target, research)

    issues: list[IssueValue] = []
    for p in diagnosis.pains:
        iv = foundational_indices(p, total, timeliness)
        iv = economic_value(iv, p, channels.get(p.label, ["reputation"]), econ)
        issues.append(iv)
    # rank by business value of the information (BVI) — the foundational priority signal
    issues.sort(key=lambda i: (-(i.evi_high_eur or 0), -i.bvi))

    def _sum(attr, pred):
        vals = [getattr(i, attr) for i in issues if pred(i) and getattr(i, attr) is not None]
        return round(sum(vals), 2) if vals else None
    addr = lambda i: i.scope == "addressable"

    rec_point = _sum("evi_point_eur", addr)
    cost = econ.remediation_cost_eur if (econ.remediation_cost_eur and rec_point is not None) else None
    model = QuantifyModel(
        issues=issues, sources=sources,
        method=[f"Infonomics (Laney): IVI/BVI foundational + EVI financial; T/t={econ.horizon_T}/{econ.horizon_t}",
                t_note,
                "Scarcity set constant 1.0 (proprietary VoC); UsefulLife≈Timeliness (no separate decay signal)",
                "Remediation cost subtracted ONCE at portfolio level (one-time, solution-wide), not per issue"],
        recoverable_evi_point_eur=rec_point,
        recoverable_evi_low_eur=_sum("evi_low_eur", addr),
        recoverable_evi_high_eur=_sum("evi_high_eur", addr),
        remediation_cost_eur=cost,
        net_recoverable_evi_eur=(round(rec_point - cost, 2) if (rec_point is not None and cost) else rec_point),
        problem_evi_point_eur=_sum("evi_point_eur", lambda i: True),
    )
    model.flags = gate(model, econ)
    return model

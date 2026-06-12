"""Economic-impact quantification — GENERAL. No segment, no clinic levers.

Measures the € cost of each diagnosed issue for ANY business, and never overfits to a
run because it separates two things cleanly:

  • INVARIANT (this file)  — the value-loss-channel taxonomy + one impact equation.
  • PER-RUN PARAMETERS      — the segment's unit economics + which channel each pain hits +
                              the attribution. These are DERIVED / SOURCED each run, never
                              hardcoded: client-provided numbers first, else an injected
                              ResearchClient (cited, independent), else an honest directional
                              RANGE + an escalation asking for the missing numbers.

The only "intelligence" is channel classification (injected LLM) — same pattern as DIAGNOSE
deriving pains. Everything else is deterministic arithmetic + a grounding/honesty gate.

The equation, per issue:
    affected_customers = min(freq × silent_multiplier, customers_per_year)
    impact            = affected_customers × value_at_risk_per_customer × attribution
Both `silent_multiplier` (how many silently-unhappy customers each review represents) and
`attribution` (how much of the loss the issue actually causes — never 100%) are uncertain,
so the node emits a low/high RANGE and a point estimate ONLY when real client numbers exist.
"""

from __future__ import annotations

import json
from typing import Protocol

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, Pain


# ── injected dependencies ─────────────────────────────────────────────────────────────
class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class ResearchClient(Protocol):
    """Optional. Returns CITED benchmark figures for a segment (real sources, not the LLM
    recalling numbers). If not injected, the node will not invent citations — it stays
    directional and escalates for the client's own numbers."""
    def lookup(self, query: str) -> list["EvidenceSource"]: ...


# ── the INVARIANT taxonomy: how any business loses money ──────────────────────────────
LOSS_CHANNELS = ("acquisition", "retention", "wallet_share", "operational", "reputation")
# value-at-risk basis per channel (which unit-economics figure the loss is measured against)
_CHANNEL_BASIS = {
    "acquisition": "customer",      # a prospect who never converts
    "retention":   "customer",      # an existing customer who leaves
    "reputation":  "customer",      # future acquisition lost to word-of-mouth
    "wallet_share": "spend",        # customer stays but spends less
    "operational": "operational",   # staff time / rework / refunds / penalties
}


# ── output contract ───────────────────────────────────────────────────────────────────
class EvidenceSource(BaseModel):
    claim: str
    value: float
    unit: str
    url: str = ""
    independent: bool = False       # NOT a party that profits from the problem being big
    geography: str = ""
    confidence: str = "low"         # low | medium | high


class UnitEconomics(BaseModel):
    """Per-run, per-segment numbers. `provided=True` ⇒ real client data (gold path)."""
    provided: bool = False
    customers_per_year: float | None = None
    avg_customer_value_eur: float | None = None     # near-term value of one customer
    customer_ltv_eur: float | None = None           # lifetime value
    wallet_loss_fraction: float | None = None       # for wallet_share channel
    operational_cost_per_incident_eur: float | None = None
    silent_multiplier_low: float | None = None      # customers each review represents (range)
    silent_multiplier_high: float | None = None


class IssueImpact(BaseModel):
    pain_label: str
    scope: str                      # addressable | out_of_scope (from the diagnosis)
    channels: list[str] = Field(default_factory=list)
    complaint_share: float = 0.0    # prevalence weight, from the diagnosis (free, per-run)
    low_eur: float | None = None
    high_eur: float | None = None
    point_eur: float | None = None  # only when client numbers are provided
    attribution_low: float = 0.0
    attribution_high: float = 0.0
    drivers: list[str] = Field(default_factory=list)   # provenance: inputs it derives from
    confidence: str = "low"
    needs: list[str] = Field(default_factory=list)      # client data that would harden it


class ImpactModel(BaseModel):
    currency: str = "EUR"
    issues: list[IssueImpact] = Field(default_factory=list)
    recoverable_low_eur: float | None = None    # sum over ADDRESSABLE issues
    recoverable_high_eur: float | None = None
    problem_cost_low_eur: float | None = None   # sum over ALL issues
    problem_cost_high_eur: float | None = None
    sources: list[EvidenceSource] = Field(default_factory=list)
    sensitivity: str = ""
    issues_flags: list[str] = Field(default_factory=list)   # gate output


# conservative model defaults used ONLY when nothing better is available (flagged low-confidence)
_ATTR_LOW, _ATTR_HIGH = 0.10, 0.40


# ── part 1: prevalence from the diagnosis (deterministic, free, per-run) ───────────────
def normalize_prevalence(diagnosis: Diagnosis) -> dict[str, float]:
    total = sum(p.frequency for p in diagnosis.pains) or 1
    return {p.label: p.frequency / total for p in diagnosis.pains}


# ── part 2: map each pain to loss channel(s) (GENERATIVE — no segment assumptions) ─────
_CHANNEL_SYSTEM = (
    "You map a business problem to the ways a business loses money. Allowed channels ONLY: "
    "acquisition (a prospect never becomes a customer), retention (an existing customer leaves), "
    "wallet_share (customer stays but spends less), operational (staff time, rework, refunds, "
    "penalties), reputation (future customers lost to word-of-mouth). "
    "Return STRICT JSON: a list of {label, channels:[..]} — channels a subset of the five above. "
    "No prose outside the JSON."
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
    user = "\n".join(f"- {p.label}: {p.finding}" for p in pains)
    items = _parse(llm.complete(_CHANNEL_SYSTEM, user))
    out: dict[str, list[str]] = {}
    by_label = {p.label: p for p in pains}
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        label = str(it.get("label", "")).strip()
        if label not in by_label:
            continue
        chans = [c for c in (str(x).strip().lower() for x in it.get("channels", []))
                 if c in LOSS_CHANNELS]
        if chans:
            out[label] = list(dict.fromkeys(chans))
    # any pain the model skipped defaults to reputation (a review IS a reputation signal)
    for p in pains:
        out.setdefault(p.label, ["reputation"])
    return out


# ── part 3: resolve unit economics (client data → research → honest unknown) ───────────
def resolve_unit_economics(segment: str, target: UnitEconomics | None,
                           research: ResearchClient | None = None
                           ) -> tuple[UnitEconomics, list[EvidenceSource]]:
    if target is not None and target.provided:
        return target, []                       # gold path: the client's real numbers
    sources: list[EvidenceSource] = []
    econ = target.model_copy() if target else UnitEconomics()
    if research is not None:                     # cited benchmarks, never the LLM inventing
        sources = research.lookup(f"unit economics customer value and complaint rate for {segment}")
        for s in sources:
            if "ltv" in s.claim.lower() and econ.customer_ltv_eur is None:
                econ.customer_ltv_eur = s.value
            elif "value" in s.claim.lower() and econ.avg_customer_value_eur is None:
                econ.avg_customer_value_eur = s.value
            elif "complaint" in s.claim.lower() and econ.silent_multiplier_high is None:
                econ.silent_multiplier_low = econ.silent_multiplier_low or 1.0
                econ.silent_multiplier_high = s.value
    return econ, sources


# ── part 4: attribution (conservative; refined only by evidence) ──────────────────────
def attribution_range(pain: Pain, sources: list[EvidenceSource]) -> tuple[float, float, str]:
    cited = [s for s in sources if "attribution" in s.claim.lower() and s.independent]
    if cited:
        lo = min(s.value for s in cited); hi = max(s.value for s in cited)
        return lo, hi, "medium"
    sev_floor = {"high": 0.15, "medium": 0.10, "low": 0.05}.get(pain.severity, 0.10)
    return sev_floor, _ATTR_HIGH, "low"          # low confidence: model default, not sourced


# ── part 5: the impact equation per issue (deterministic) ─────────────────────────────
def compute_impact(pain: Pain, share: float, channels: list[str],
                   econ: UnitEconomics, attr_lo: float, attr_hi: float,
                   attr_conf: str) -> IssueImpact:
    drivers = ["diagnosis.frequency"]
    needs: list[str] = []
    imp = IssueImpact(pain_label=pain.label, scope=pain.scope, channels=channels,
                      complaint_share=round(share, 4),
                      attribution_low=attr_lo, attribution_high=attr_hi, confidence=attr_conf)

    # value-at-risk per affected customer (near-term low, lifetime high)
    customer_facing = any(_CHANNEL_BASIS[c] == "customer" for c in channels)
    wallet = "wallet_share" in channels
    val_low = econ.avg_customer_value_eur if (customer_facing or wallet) else None
    val_high = econ.customer_ltv_eur or econ.avg_customer_value_eur if customer_facing else val_low
    if wallet and val_low is not None and econ.wallet_loss_fraction is not None:
        val_low = val_low * econ.wallet_loss_fraction

    # how many customers each review represents (the silent majority) — a range
    sm_lo, sm_hi = econ.silent_multiplier_low, econ.silent_multiplier_high

    if None in (econ.customers_per_year, val_low, val_high, sm_lo, sm_hi):
        # cannot compute € honestly — say exactly what's missing, rank by prevalence instead
        for name, v in (("customers_per_year", econ.customers_per_year),
                        ("avg_customer_value_eur", val_low),
                        ("customer_ltv_eur", val_high),
                        ("silent_multiplier (reviews→affected customers)", sm_lo)):
            if v is None:
                needs.append(name)
        imp.needs = needs
        imp.confidence = "directional"
        return imp

    affected_lo = min(pain.frequency * sm_lo, econ.customers_per_year)
    affected_hi = min(pain.frequency * sm_hi, econ.customers_per_year)
    imp.low_eur = round(affected_lo * val_low * attr_lo, 2)
    imp.high_eur = round(affected_hi * val_high * attr_hi, 2)
    drivers += ["unit_economics.customers_per_year", "unit_economics.customer_value",
                "silent_multiplier", "attribution"]
    imp.drivers = drivers
    if econ.provided:                            # a single figure only when grounded in client data
        imp.point_eur = round((imp.low_eur * imp.high_eur) ** 0.5, 2)
    return imp


# ── part 6: aggregate + sensitivity ───────────────────────────────────────────────────
def aggregate(issues: list[IssueImpact]) -> dict:
    def _sum(attr, pred):
        vals = [getattr(i, attr) for i in issues if pred(i) and getattr(i, attr) is not None]
        return round(sum(vals), 2) if vals else None
    addr = lambda i: i.scope == "addressable"
    out = {
        "recoverable_low_eur": _sum("low_eur", addr),
        "recoverable_high_eur": _sum("high_eur", addr),
        "problem_cost_low_eur": _sum("low_eur", lambda i: True),
        "problem_cost_high_eur": _sum("high_eur", lambda i: True),
    }
    # sensitivity: the band is widest on the two unbounded knobs
    out["sensitivity"] = ("attribution and silent_multiplier dominate the low→high spread; "
                          "client incidence data collapses the range to a point")
    return out


# ── part 7: gate ──────────────────────────────────────────────────────────────────────
def gate(model: ImpactModel, econ: UnitEconomics) -> list[str]:
    flags: list[str] = []
    for i in model.issues:
        for c in i.channels:
            if c not in LOSS_CHANNELS:
                flags.append(f"QUANTIFY: issue '{i.pain_label}' has non-taxonomy channel '{c}'")
        if i.point_eur is not None and not econ.provided:
            flags.append(f"QUANTIFY: issue '{i.pain_label}' asserts a point estimate without client data")
    if not econ.provided and not model.sources:
        flags.append("QUANTIFY: directional only — no client or cited unit economics; "
                     "provide customer volume + value (or wire a ResearchClient) to harden to €")
    return flags


# ── orchestrator ──────────────────────────────────────────────────────────────────────
def quantify_impact(diagnosis: Diagnosis, segment: str, llm: LLMClient,
                    target: UnitEconomics | None = None,
                    research: ResearchClient | None = None) -> ImpactModel:
    prevalence = normalize_prevalence(diagnosis)
    channels = classify_loss_channels(diagnosis.pains, llm)
    econ, sources = resolve_unit_economics(segment, target, research)

    issues: list[IssueImpact] = []
    for p in diagnosis.pains:
        lo, hi, conf = attribution_range(p, sources)
        issues.append(compute_impact(p, prevalence.get(p.label, 0.0),
                                      channels.get(p.label, ["reputation"]), econ, lo, hi, conf))
    issues.sort(key=lambda i: -(i.high_eur or i.complaint_share))   # biggest exposure first

    model = ImpactModel(issues=issues, sources=sources)
    agg = aggregate(issues)
    model.recoverable_low_eur = agg["recoverable_low_eur"]
    model.recoverable_high_eur = agg["recoverable_high_eur"]
    model.problem_cost_low_eur = agg["problem_cost_low_eur"]
    model.problem_cost_high_eur = agg["problem_cost_high_eur"]
    model.sensitivity = agg["sensitivity"]
    model.issues_flags = gate(model, econ)
    return model

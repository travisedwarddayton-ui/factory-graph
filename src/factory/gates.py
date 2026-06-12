"""The gates — pure functions over state that encode the quality bar.

Amended after the Turó Park dry run (three new checks the dry run proved we needed):
  1. QUANTIFY — source INDEPENDENCE per lever (≥1 source not selling the cure) + GEOGRAPHY fit.
  2. QUANTIFY — the headline must be a COMPUTED output with provenance, never asserted.
  3. COMPOSE — the title must TRACE: a numeric/multiplier claim needs a backing computed impact.
"""

from __future__ import annotations

import re

from .constants import GEOGRAPHY_FIT, INTERESTED_DOMAINS, INVARIANT_LINES
from .state import GraphSpec, MoneyModel, PainCluster, ValueStory, VideoSpec

_TOO_HIGH = ["synergy", "leverage ai", "optimize operations", "streamline",
             "cutting-edge", "revolutionize", "seamless", "next-gen", "best-in-class"]
_TOO_LOW = ["redis", "setnx", "mutex", "checkpointer", "pydantic", "langgraph",
            "postgres", "webhook", "ttl", "json schema", "api endpoint", "vector index"]
MIN_FREQUENCY = 3
# claims a title must back with a computed impact: multipliers, %, money, and
# quantified time/volume ("10 hours a week", "5 calls a day", "30 minutes per visit").
_CLAIM_RE = re.compile(
    r"\b(double|triple|2x|3x|x2|x3"
    r"|\d+\s*%"
    r"|\d[\d,.]*\s*(?:k|€|eur|euros?)"
    r"|\d+\s*(?:hours?|hrs?|minutes?|mins?|calls?|appointments?|bookings?|patients?|no[- ]?shows?))"
    r"\b", re.I)


def _source_independent(sources: list[str]) -> bool:
    return any(not any(d in s.lower() for d in INTERESTED_DOMAINS) for s in sources)


def gate_diagnosis(clusters: list[PainCluster]) -> list[str]:
    issues: list[str] = []
    if not clusters:
        return ["DIAGNOSE: no pain clusters found"]
    for c in clusters:
        if not c.evidence:
            issues.append(f"DIAGNOSE: cluster '{c.id}' has no evidence (ungrounded)")
        if c.frequency < MIN_FREQUENCY:
            issues.append(f"DIAGNOSE: cluster '{c.id}' below frequency floor")
    return issues


def gate_design(spec: GraphSpec | None, clusters: list[PainCluster]) -> list[str]:
    if spec is None:
        return ["DESIGN: no GraphSpec produced"]
    addressed = {n.addresses for n in spec.nodes if n.addresses}
    return [f"DESIGN: pain '{c.id}' not addressed by any node" for c in clusters
            if c.id not in addressed]


def gate_economics(model: MoneyModel | None, target_market: str = "EU") -> list[str]:
    """Cited + INDEPENDENT + geography-fit levers; headline COMPUTED with provenance."""
    if model is None:
        return ["QUANTIFY: no MoneyModel produced"]
    issues: list[str] = []
    if not model.levers:
        issues.append("QUANTIFY: MoneyModel has no levers")
    fit = GEOGRAPHY_FIT.get(target_market, frozenset())
    for lev in model.levers:
        if not lev.sources:
            issues.append(f"QUANTIFY: lever '{lev.name}' uncited")
            continue
        # Both signals must agree: the research node's explicit judgment AND the
        # blocklist each get a veto (the blocklist is non-exhaustive, so it alone
        # can't be trusted; the flag alone can't be either).
        if not (lev.independent and _source_independent(lev.sources)):
            issues.append(f"QUANTIFY: lever '{lev.name}' not independent "
                          f"(needs research-node independent=True AND a non-interested source)")
        if lev.geography not in fit:
            issues.append(f"QUANTIFY: lever '{lev.name}' geography '{lev.geography}' "
                          f"does not fit target market {target_market}")
    # headline must be derived, not asserted
    if model.annual_value_eur is not None or model.headline:
        if not model.computed:
            issues.append("QUANTIFY: headline asserted, not computed (set computed=True with a formula)")
        if not model.headline_provenance:
            issues.append("QUANTIFY: headline has no provenance (which levers it derives from)")
    return issues


def gate_coherency(story: ValueStory | None) -> list[str]:
    if story is None:
        return ["COMPOSE: no ValueStory produced"]
    issues: list[str] = []
    pids = {p.id for p in story.problems}
    sids = {x.id for x in story.solutions}
    iids = {i.id for i in story.impacts}

    for p in story.problems:
        if not p.evidence:
            issues.append(f"COMPOSE: problem '{p.id}' ungrounded")
    answered = {x.addresses for x in story.solutions}
    for p in story.problems:
        if p.id not in answered:
            issues.append(f"COMPOSE: problem '{p.id}' has no solution (orphan)")
    for x in story.solutions:
        if x.addresses not in pids:
            issues.append(f"COMPOSE: solution '{x.id}' addresses unknown problem")
    produced = {i.from_solution for i in story.impacts}
    for x in story.solutions:
        if x.id not in produced:
            issues.append(f"COMPOSE: solution '{x.id}' has no impact")
    for i in story.impacts:
        if i.from_solution not in sids:
            issues.append(f"COMPOSE: impact '{i.id}' from unknown solution")
        if i.money_model.annual_value_eur is None and i.money_model.headline == "":
            issues.append(f"COMPOSE: impact '{i.id}' not qualified by economics")

    # NEW: the title must trace. A numeric/multiplier claim needs a backing computed impact.
    if _CLAIM_RE.search(story.title):
        if not story.title_claims_impact:
            issues.append("COMPOSE: title makes a numeric/multiplier claim but traces to nothing "
                          "(set title_claims_impact, or make the title qualitative)")
        elif story.title_claims_impact not in iids:
            issues.append(f"COMPOSE: title claims unknown impact '{story.title_claims_impact}'")
        else:
            mm = next(i.money_model for i in story.impacts if i.id == story.title_claims_impact)
            if not mm.computed:
                issues.append("COMPOSE: title's claim rests on an uncomputed headline")

    # altitude
    psi = " ".join([p.pain for p in story.problems]
                   + [x.capability for x in story.solutions]).lower()
    issues += [f"ALTITUDE too high: '{w}'" for w in _TOO_HIGH if w in psi]
    caps = " ".join(x.capability for x in story.solutions).lower()
    issues += [f"ALTITUDE too low: '{w}' in a capability" for w in _TOO_LOW if w in caps]
    return issues


def gate_produce(videos: list[VideoSpec], client_name: str = "") -> list[str]:
    """PRODUCE must emit a private/public PAIR (never a hybrid) and carry the invariant
    lines. The PUBLIC cut must NOT name the client — that's the named-public hybrid we
    forbid; anonymization belongs only in the public cut."""
    issues: list[str] = []
    cuts = {v.cut for v in videos}
    if cuts != {"private", "public"}:
        issues.append(f"PRODUCE: expected a private+public pair, got {sorted(cuts) or 'none'}")
    for v in videos:
        for line in INVARIANT_LINES:
            if line.lower() not in v.narration.lower():
                issues.append(f"PRODUCE: {v.cut} cut missing invariant line: \"{line}\"")
        if v.cut == "public" and client_name and client_name.lower() in v.narration.lower():
            issues.append(f"PRODUCE: public cut names the client ('{client_name}') — "
                          f"named-public hybrid is forbidden")
        # altitude: the education walk must not drift into implementation jargon
        nl = v.narration.lower()
        for w in _TOO_LOW:
            if w in nl:
                issues.append(f"PRODUCE: {v.cut} narration too low — jargon '{w}' (keep it at "
                              f"capability+mechanism altitude)")
    return issues

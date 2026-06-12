"""The gates — pure functions over state that encode the quality bar.

These are what replace the human reviewer: every gate returns a list of issues
(empty == pass). The graph routes pass→next, fail→refine (bounded)→escalate.
"""

from __future__ import annotations

from .state import GraphSpec, MoneyModel, PainCluster, ValueStory

# Altitude heuristics (shared contract with the PSI framework).
_TOO_HIGH = ["synergy", "leverage ai", "optimize operations", "streamline",
             "cutting-edge", "revolutionize", "seamless", "next-gen", "best-in-class"]
_TOO_LOW = ["redis", "setnx", "mutex", "checkpointer", "pydantic", "langgraph",
            "postgres", "webhook", "ttl", "json schema", "api endpoint", "vector index"]

MIN_FREQUENCY = 3       # a pain must recur to count


def gate_diagnosis(clusters: list[PainCluster]) -> list[str]:
    issues: list[str] = []
    if not clusters:
        return ["DIAGNOSE: no pain clusters found"]
    for c in clusters:
        if not c.evidence:
            issues.append(f"DIAGNOSE: cluster '{c.id}' has no evidence (ungrounded)")
        if c.frequency < MIN_FREQUENCY:
            issues.append(f"DIAGNOSE: cluster '{c.id}' below frequency floor "
                          f"({c.frequency}<{MIN_FREQUENCY})")
    return issues


def gate_design(spec: GraphSpec | None, clusters: list[PainCluster]) -> list[str]:
    if spec is None:
        return ["DESIGN: no GraphSpec produced"]
    addressed = {n.addresses for n in spec.nodes if n.addresses}
    return [f"DESIGN: pain '{c.id}' not addressed by any node (coverage gap)"
            for c in clusters if c.id not in addressed]


def gate_economics(model: MoneyModel | None) -> list[str]:
    """Every lever must be cited. No invented numbers."""
    if model is None:
        return ["QUANTIFY: no MoneyModel produced"]
    issues: list[str] = []
    if not model.levers:
        issues.append("QUANTIFY: MoneyModel has no levers")
    for lev in model.levers:
        if not lev.source.strip():
            issues.append(f"QUANTIFY: lever '{lev.name}' has no source (uncited — forbidden)")
    if model.annual_value_eur is None:
        issues.append("QUANTIFY: annual_value_eur not computed")
    return issues


def gate_coherency(story: ValueStory | None) -> list[str]:
    """PSI coherency (1:1 traceability + grounding) + altitude band."""
    if story is None:
        return ["COMPOSE: no ValueStory produced"]
    issues: list[str] = []
    pids = {p.id for p in story.problems}
    sids = {x.id for x in story.solutions}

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
    # impact economics must be real (gate_economics already ran, but enforce linkage)
    for i in story.impacts:
        if i.from_solution not in sids:
            issues.append(f"COMPOSE: impact '{i.id}' from unknown solution")
        if i.money_model.annual_value_eur is None:
            issues.append(f"COMPOSE: impact '{i.id}' not qualified by real economics")

    # altitude
    psi = " ".join([p.pain for p in story.problems]
                   + [x.capability for x in story.solutions]).lower()
    for w in _TOO_HIGH:
        if w in psi:
            issues.append(f"ALTITUDE too high: '{w}'")
    caps = " ".join(x.capability for x in story.solutions).lower()
    for w in _TOO_LOW:
        if w in caps:
            issues.append(f"ALTITUDE too low: '{w}' in a capability")
    return issues

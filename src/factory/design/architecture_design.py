"""Solution architecture design — GENERAL. No segment, no blueprint, no node lists.

Turns a Diagnosis into a solution architecture by making the SEI design decisions
(ADD / ATAM / Quality-Attribute Scenarios / Views & Beyond). The judgment steps are an
injected LLMClient (the factory depends on the abstraction, not a hand-authored
blueprint); the structural steps + the grounding guard + the gate are deterministic.

Each of the 14 approved decisions is one single-purpose function; `design()` wires them.
Status: implemented + imports clean; deterministic guards/gate exercised. The generative
path needs a live LLMClient to run — NOT yet run against a model (no green theater).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, _parse_json


# ── output contract (the architecture) ───────────────────────────────────────────────
class QAScenario(BaseModel):
    driver: str                # pain label this scenario refines
    quality: str               # availability | performance | security | modifiability | usability …
    source: str = ""
    stimulus: str = ""
    artifact: str = ""
    environment: str = ""
    response: str = ""
    response_measure: str = ""


class Driver(BaseModel):
    pain: str
    business_value: str = "med"     # hi | med | lo
    arch_impact: str = "med"
    rank: int = 0


class Tactic(BaseModel):
    quality: str
    name: str
    rationale: str = ""


class Element(BaseModel):
    name: str
    responsibility: str
    addresses: list[str] = Field(default_factory=list)   # pain labels
    escalation: bool = False                              # out-of-scope handoff, not a "fix"
    solution_type: str = "software"                       # software|process|people|facility|pricing


class Interface(BaseModel):
    element: str
    provides: str = ""
    requires: list[str] = Field(default_factory=list)    # injected adapters / deps


class Tradeoff(BaseModel):
    between: list[str]
    kind: str = "tradeoff"     # tradeoff | sensitivity | risk | non_risk
    note: str = ""


class Constraint(BaseModel):
    kind: str                  # tech | business | regulatory
    text: str


class Measure(BaseModel):
    quality: str
    fitness: str               # the measurable bar


class View(BaseModel):
    kind: str                  # module | c&c | allocation
    content: str


class Architecture(BaseModel):
    asrs: list[str] = Field(default_factory=list)
    scenarios: list[QAScenario] = Field(default_factory=list)
    drivers: list[Driver] = Field(default_factory=list)
    primary_qas: list[str] = Field(default_factory=list)
    tactics: list[Tactic] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    elements: list[Element] = Field(default_factory=list)
    interfaces: list[Interface] = Field(default_factory=list)
    build_buy: dict[str, str] = Field(default_factory=dict)
    tradeoffs: list[Tradeoff] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    measures: list[Measure] = Field(default_factory=list)
    views: list[View] = Field(default_factory=list)
    rationale: dict[str, str] = Field(default_factory=dict)
    issues: list[str] = Field(default_factory=list)


def _ask(llm: LLMClient, system: str, user: str):
    return _parse_json(llm.complete(system, user))


def _s(x) -> str:
    """Coerce loose model output to a string (lists → joined)."""
    if isinstance(x, list):
        return ", ".join(str(i) for i in x)
    return "" if x is None else str(x)


def _l(x) -> list[str]:
    if isinstance(x, list):
        return [str(i) for i in x]
    return [] if x in (None, "") else [str(x)]


def _pains_block(diagnosis: Diagnosis) -> str:
    return "\n".join(f"- {p.label} [{p.scope}, sev={p.severity}, freq={p.frequency}]: {p.finding}"
                     for p in diagnosis.pains)


# ── 1: architecturally significant requirements (generative) ──────────────────────────
def identify_asrs(diagnosis: Diagnosis, llm: LLMClient) -> list[str]:
    sys = ("Given diagnosed problems, return STRICT JSON list of the pain labels that are "
           "ARCHITECTURALLY SIGNIFICANT (drive structure), not every pain. Use exact labels.")
    data = _parse_json(llm.complete(sys, _pains_block(diagnosis)))
    labels = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    valid = {p.label for p in diagnosis.pains}
    return [str(x) for x in labels if str(x) in valid]      # grounding: only real pains


# ── 2: quality-attribute scenarios (generative) ───────────────────────────────────────
def quality_attribute_scenarios(diagnosis: Diagnosis, asrs: list[str], llm: LLMClient) -> list[QAScenario]:
    sys = ("For each driver, return STRICT JSON list of 6-part quality-attribute scenarios "
           "(keys: driver, quality, source, stimulus, artifact, environment, response, response_measure).")
    items = _as_objs(_ask(llm, sys, "drivers: " + ", ".join(asrs) + "\n" + _pains_block(diagnosis)))
    return [QAScenario(**{k: _s(it.get(k, "")) for k in QAScenario.model_fields}) for it in items
            if it.get("driver") in set(asrs)]


# ── 3: prioritize drivers (generative — ATAM utility tree) ─────────────────────────────
def prioritize_drivers(scenarios: list[QAScenario], llm: LLMClient) -> list[Driver]:
    drivers = sorted({s.driver for s in scenarios})
    sys = ("Rank these drivers by (business_value × arch_impact), each hi|med|lo. STRICT JSON list "
           "of {pain, business_value, arch_impact}. Order by importance.")
    items = _as_objs(_ask(llm, sys, ", ".join(drivers)))
    out, rank = [], 0
    for it in items:
        if it.get("pain") in set(drivers):
            rank += 1
            out.append(Driver(pain=it["pain"], business_value=it.get("business_value", "med"),
                              arch_impact=it.get("arch_impact", "med"), rank=rank))
    return out


# ── 4: primary quality attributes (deterministic — from top-ranked drivers' scenarios) ─
def select_primary_qas(drivers: list[Driver], scenarios: list[QAScenario], top: int = 3) -> list[str]:
    top_pains = {d.pain for d in sorted(drivers, key=lambda d: d.rank)[:top]}
    seen, out = set(), []
    for s in scenarios:
        if s.driver in top_pains and s.quality not in seen:
            seen.add(s.quality)
            out.append(s.quality)
    return out


# ── 5: tactics per quality attribute (generative) ──────────────────────────────────────
def select_tactics(primary_qas: list[str], llm: LLMClient) -> list[Tactic]:
    sys = ("For each quality attribute, choose SEI architectural tactics. STRICT JSON list of "
           "{quality, name, rationale}.")
    items = _as_objs(_ask(llm, sys, ", ".join(primary_qas)))
    return [Tactic(quality=_s(it.get("quality")), name=_s(it.get("name")),
                   rationale=_s(it.get("rationale"))) for it in items if it.get("quality") in set(primary_qas)]


# ── 6: decomposition FROM THE PAINS (generative) ───────────────────────────────────────
# Components are derived from the problems they solve — NOT from abstract tactics. (The old
# tactics→generic-element→retrofit flow is what produced "rude staff → Redundant Processing
# Units".) Tactics/QAs inform the quality bar; the pains drive the components.
_DECOMPOSE_SYSTEM = (
    "Design a solution architecture as CONCRETE components that SOLVE specific diagnosed problems. "
    "For EVERY addressable problem, some component's responsibility must state the MECHANISM that "
    "resolves THAT problem — what it does AND how — grounded in the problem itself. Group problems "
    "into one component ONLY when a single mechanism genuinely solves them together; do not lump "
    "unrelated problems. "
    "MATCH THE SOLUTION TO THE PROBLEM'S TYPE (tagged [type]): people/process/facility/pricing problems "
    "get an operational/training/policy/process fix (light tooling only if it genuinely helps) — for a "
    "non-software problem do NOT propose distributed systems, replication, message queues, failover, "
    "sharding or infrastructure. A rude-staff problem is training+accountability, not a server cluster; "
    "opaque billing is itemized pricing+policy, not a data schema. "
    "Altitude: a business owner nods AND an engineer believes it is real — capability + mechanism, "
    "no implementation jargon. "
    "FORBIDDEN: vague verbs as the responsibility (oversee, manage, handle, coordinate, support, "
    "facilitate, maintain) and generic names with no specifics. Name the concrete capability. "
    "Return STRICT JSON {patterns:[..], elements:[{name, responsibility, addresses:[exact problem labels]}]}."
)


_PTYPES = ("software", "process", "people", "facility", "pricing")
_INFRA = ("replicat", "distributed", "failover", "shard", "message queue", "kafka", "load balanc",
          "fault-toler", "fault toler", "geo-distrib", "server cluster", "microservice")
_TYPE_SYS = (
    "Classify each business problem by the KIND of solution it needs (not by topic): "
    "software (a system/app/integration genuinely fixes it), process (a workflow/SLA/scheduling change), "
    "people (training, conduct, staffing, accountability), facility (physical/hygiene/maintenance/access), "
    "pricing (cost transparency, itemization, policy). Return STRICT JSON list of {label, type}. "
    "Most front-desk/staff/hygiene/billing problems are NOT software — be honest."
)


def classify_problem_type(diagnosis: Diagnosis, llm: LLMClient) -> dict[str, str]:
    addressable = [p for p in diagnosis.pains if p.scope == "addressable"]
    items = _as_objs(_ask(llm, _TYPE_SYS, "\n".join(f"- {p.label}: {p.finding}" for p in addressable)))
    valid = {p.label for p in addressable}
    out: dict[str, str] = {}
    for it in items:
        lbl, ty = _s(it.get("label")), _s(it.get("type")).lower().strip()
        if lbl in valid and ty in _PTYPES:
            out[lbl] = ty
    for p in addressable:
        out.setdefault(p.label, "process")               # default to process, NOT software
    return out


def decompose_from_pains(diagnosis: Diagnosis, primary_qas: list[str], tactics: list[Tactic],
                         llm: LLMClient, ptypes: dict[str, str] | None = None) -> tuple[list[str], list[Element]]:
    addressable = [p for p in diagnosis.pains if p.scope == "addressable"]
    ptypes = ptypes or {}
    user = ("Quality attributes the design must satisfy: " + ", ".join(primary_qas) + "\n"
            "Tactics available (apply where relevant): "
            + "; ".join(f"{t.quality}:{t.name}" for t in tactics) + "\n\n"
            "Problems to solve (use these EXACT labels in `addresses`). Each is tagged [solution-type] "
            "— design a solution OF THAT KIND:\n"
            + "\n".join(f"- [{ptypes.get(p.label, 'process')}] {p.label}: {p.finding}" for p in addressable))
    data = _ask(llm, _DECOMPOSE_SYSTEM, user)
    data = data if isinstance(data, dict) else {}
    valid = {p.label for p in diagnosis.pains}
    patterns = [_s(p) for p in data.get("patterns", [])]
    elements: list[Element] = []
    for e in data.get("elements", []):
        if not isinstance(e, dict):
            continue
        addr = [a for a in _l(e.get("addresses")) if a in valid]       # grounding: only real pains
        if _s(e.get("responsibility")):
            types = [ptypes.get(a, "process") for a in addr] or ["process"]
            stype = max(set(types), key=types.count)                   # majority type of its pains
            elements.append(Element(name=_s(e.get("name")), responsibility=_s(e.get("responsibility")),
                                    addresses=addr, escalation=False, solution_type=stype))
    return patterns, elements


# ── 7: escalation boundary for out-of-scope pains (deterministic) ─────────────────────
# Components from step 6 already carry their `addresses` (derived from the pains). Here we
# only add the escalation boundary for out-of-scope pains — no retro-fit allocation.
def add_escalation(diagnosis: Diagnosis, elements: list[Element]) -> list[Element]:
    oos = [p.label for p in diagnosis.pains if p.scope == "out_of_scope"]
    if not oos:
        return elements
    return elements + [Element(
        name="Human Escalation Boundary",
        responsibility=("Detect problems outside the system's remit and route them to the responsible "
                        "human team with full context, instead of attempting to resolve them."),
        addresses=oos, escalation=True)]


# ── 8: interfaces & dependencies (generative) ──────────────────────────────────────────
def define_interfaces(elements: list[Element], llm: LLMClient) -> list[Interface]:
    sys = ("Define each element's interface and required injected adapters/deps. STRICT JSON list "
           "of {element, provides, requires:[..]}.")
    items = _as_objs(_ask(llm, sys, ", ".join(e.name for e in elements)))
    names = {e.name for e in elements}
    return [Interface(element=_s(it.get("element")), provides=_s(it.get("provides")),
                       requires=_l(it.get("requires")))
            for it in items if it.get("element") in names]


# ── 9: build / buy / reuse (generative) ────────────────────────────────────────────────
def build_buy_reuse(elements: list[Element], llm: LLMClient) -> dict[str, str]:
    sys = ("For each element decide build|buy|reuse with a reason. STRICT JSON object {element: 'build|buy|reuse — reason'}.")
    data = _ask(llm, sys, ", ".join(e.name for e in elements))
    return {str(k): _s(v) for k, v in data.items()} if isinstance(data, dict) else {}


# ── 10: tradeoffs / sensitivity / risks (generative — ATAM) ────────────────────────────
def analyze_tradeoffs(primary_qas: list[str], tactics: list[Tactic], llm: LLMClient) -> list[Tradeoff]:
    sys = ("Identify ATAM tradeoff points, sensitivity points, and risks among these qualities. "
           "STRICT JSON list of {between:[qa,qa], kind:'tradeoff|sensitivity|risk|non_risk', note}.")
    items = _as_objs(_ask(llm, sys, ", ".join(primary_qas)))
    return [Tradeoff(between=_l(it.get("between")),
                     kind=_s(it.get("kind")) or "tradeoff", note=_s(it.get("note"))) for it in items]


# ── 11: constraints & assumptions (generative) ─────────────────────────────────────────
def capture_constraints(diagnosis: Diagnosis, llm: LLMClient) -> list[Constraint]:
    sys = ("List technical/business/regulatory constraints implied by these problems and their "
           "domain. STRICT JSON list of {kind:'tech|business|regulatory', text}.")
    items = _as_objs(_ask(llm, sys, _pains_block(diagnosis)))
    return [Constraint(kind=_s(it.get("kind")) or "tech", text=_s(it.get("text")))
            for it in items if it.get("text")]


# ── 12: response measures / fitness functions (deterministic — from scenarios) ─────────
def response_measures(scenarios: list[QAScenario]) -> list[Measure]:
    seen, out = set(), []
    for s in scenarios:
        if s.response_measure and (s.quality, s.response_measure) not in seen:
            seen.add((s.quality, s.response_measure))
            out.append(Measure(quality=s.quality, fitness=s.response_measure))
    return out


# ── 13: views (deterministic — assemble from elements/interfaces) ──────────────────────
def build_views(elements: list[Element], interfaces: list[Interface]) -> list[View]:
    module = "; ".join(f"{e.name}: {e.responsibility}" for e in elements)
    cnc = "; ".join(f"{i.element} → {', '.join(i.requires) or '∅'}" for i in interfaces)
    alloc = "; ".join(f"{e.name} ({'escalation' if e.escalation else 'service'})" for e in elements)
    return [View(kind="module", content=module), View(kind="c&c", content=cnc),
            View(kind="allocation", content=alloc)]


# ── 14: traceability & rationale (deterministic) ───────────────────────────────────────
def trace_rationale(arch: Architecture) -> dict[str, str]:
    r = {}
    for e in arch.elements:
        for pain in e.addresses:
            r[f"element:{e.name}"] = f"addresses driver '{pain}'"
    for t in arch.tactics:
        r[f"tactic:{t.name}"] = f"serves quality '{t.quality}'"
    return r


# ── gate ───────────────────────────────────────────────────────────────────────────────
# responsibility openings that signal hand-wave instead of a concrete mechanism
_VAGUE_OPENERS = ("oversee", "manage", "handle", "coordinate", "support", "facilitate",
                  "maintain", "ensure quality", "improve", "enhance", "streamline")


def evaluate(arch: Architecture, diagnosis: Diagnosis) -> list[str]:
    issues = []
    allocated = {a for e in arch.elements for a in e.addresses}
    for p in diagnosis.pains:
        if p.scope == "addressable" and p.frequency >= 3 and p.label not in allocated:
            issues.append(f"DESIGN: addressable pain '{p.label}' not allocated to any element")
    # concreteness/altitude: a fix component's responsibility must state a mechanism, not hand-wave
    for e in arch.elements:
        if e.escalation:
            continue
        r = e.responsibility.strip().lower()
        if not r:
            issues.append(f"DESIGN: element '{e.name}' has no responsibility")
        elif r.split()[0] in _VAGUE_OPENERS or any(r.startswith(v) for v in _VAGUE_OPENERS):
            issues.append(f"DESIGN: element '{e.name}' responsibility is vague "
                          f"(opens with hand-wave '{r.split()[0]}', no concrete mechanism)")
        if e.solution_type != "software" and any(k in r for k in _INFRA):
            issues.append(f"DESIGN: element '{e.name}' uses infrastructure language for a "
                          f"{e.solution_type} problem (type mismatch — propose the operational fix)")
    if any(p.scope == "out_of_scope" for p in diagnosis.pains) and \
            not any(e.escalation for e in arch.elements):
        issues.append("DESIGN: out-of-scope pains exist but no escalation element")
    for qa in arch.primary_qas:
        if not any(t.quality == qa for t in arch.tactics):
            issues.append(f"DESIGN: primary QA '{qa}' has no tactic")
        if not any(m.quality == qa for m in arch.measures):
            issues.append(f"DESIGN: primary QA '{qa}' has no fitness measure")
    if not arch.tradeoffs:
        issues.append("DESIGN: no tradeoffs/risks identified (ATAM)")
    return issues


def _as_objs(data) -> list[dict]:
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return [it for it in data if isinstance(it, dict)]


# ── orchestrator ───────────────────────────────────────────────────────────────────────
def design(diagnosis: Diagnosis, llm: LLMClient) -> Architecture:
    asrs = identify_asrs(diagnosis, llm)
    scenarios = quality_attribute_scenarios(diagnosis, asrs, llm)
    drivers = prioritize_drivers(scenarios, llm)
    primary = select_primary_qas(drivers, scenarios)
    tactics = select_tactics(primary, llm)
    patterns, elements = decompose_from_pains(diagnosis, primary, tactics, llm,
                                              classify_problem_type(diagnosis, llm))
    elements = add_escalation(diagnosis, elements)
    interfaces = define_interfaces(elements, llm)
    arch = Architecture(
        asrs=asrs, scenarios=scenarios, drivers=drivers, primary_qas=primary,
        tactics=tactics, patterns=patterns, elements=elements, interfaces=interfaces,
        build_buy=build_buy_reuse(elements, llm),
        tradeoffs=analyze_tradeoffs(primary, tactics, llm),
        constraints=capture_constraints(diagnosis, llm),
        measures=response_measures(scenarios),
        views=build_views(elements, interfaces),
    )
    arch.rationale = trace_rationale(arch)
    arch.issues = evaluate(arch, diagnosis)
    return arch


# ── QA loop: retry the (generative) decomposition until it's concrete + covers the pains ──
def _concreteness_issues(elements: list[Element], diagnosis: Diagnosis) -> list[str]:
    probs: list[str] = []
    allocated = {a for e in elements for a in e.addresses}
    for p in diagnosis.pains:
        if p.scope == "addressable" and p.frequency >= 3 and p.label not in allocated:
            probs.append(f"uncovered addressable pain '{p.label}'")
    for e in elements:
        if e.escalation:
            continue
        r = e.responsibility.strip().lower()
        if not r or r.split()[0] in _VAGUE_OPENERS:
            probs.append(f"vague element '{e.name}'")
        if e.solution_type != "software" and any(k in r for k in _INFRA):
            probs.append(f"type-mismatch element '{e.name}' ({e.solution_type})")
    return probs


def design_qa(diagnosis: Diagnosis, llm: LLMClient, max_attempts: int = 3) -> Architecture:
    """Like design(), but the decomposition (the substance step) is retried bounded if it comes
    back vague or leaves addressable pains uncovered — keeping the best attempt. Upstream SEI
    steps run once; only the cheap generative decomposition repeats."""
    asrs = identify_asrs(diagnosis, llm)
    scenarios = quality_attribute_scenarios(diagnosis, asrs, llm)
    drivers = prioritize_drivers(scenarios, llm)
    primary = select_primary_qas(drivers, scenarios)
    tactics = select_tactics(primary, llm)
    ptypes = classify_problem_type(diagnosis, llm)

    best_patterns, best_elements, best_probs = [], [], None
    for _ in range(max_attempts):
        patterns, elements = decompose_from_pains(diagnosis, primary, tactics, llm, ptypes)
        elements = add_escalation(diagnosis, elements)
        probs = _concreteness_issues(elements, diagnosis)
        if best_probs is None or len(probs) < len(best_probs):
            best_patterns, best_elements, best_probs = patterns, elements, probs
        if not probs:
            break

    elements, interfaces = best_elements, define_interfaces(best_elements, llm)
    arch = Architecture(
        asrs=asrs, scenarios=scenarios, drivers=drivers, primary_qas=primary,
        tactics=tactics, patterns=best_patterns, elements=elements, interfaces=interfaces,
        build_buy=build_buy_reuse(elements, llm),
        tradeoffs=analyze_tradeoffs(primary, tactics, llm),
        constraints=capture_constraints(diagnosis, llm),
        measures=response_measures(scenarios),
        views=build_views(elements, interfaces),
    )
    arch.rationale = trace_rationale(arch)
    arch.issues = evaluate(arch, diagnosis)
    return arch

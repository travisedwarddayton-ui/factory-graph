"""TECHNICAL DESIGN node — the engineering layer beneath DESIGN's capability prose.

For each solution component it emits a Technical Design Record (TDR) that runs the chain
the buyer's engineer actually needs:  PAINPOINT (grounded) → SOLUTION (deep, tactical) → VALUE (EVI €).

Altitude is INVERTED vs the video layer: here implementation specifics are REQUIRED (data
models, algorithms, API contracts, named tech, budgets with numbers). The guards are not a
jargon ban but (1) a completeness gate and (2) an ADVERSARIAL verification pass — because
depth multiplies hallucination risk: a plausible-but-wrong algorithm reads as authoritative.

Generation is header-delimited plain text (not JSON) — TDR fields contain quotes, SQL-ish
constraints and code that break JSON escaping. Pain is grounded (real quotes), value is
grounded (QUANTIFY EVI); the solution is engineering judgment, so it's VERIFIED not "grounded".
This node most benefits from the strongest available model (it's reasoning-bound).
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from .. import voice
from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, Pain
from ..quantify.infonomics import QuantifyModel
from .architecture_design import Architecture, Element


# ── output contract ───────────────────────────────────────────────────────────────────
class FailureMode(BaseModel):
    failure: str
    detection: str
    recovery: str


class Budget(BaseModel):
    metric: str          # latency p95 / throughput / availability / invariant
    target: str          # MUST carry a number+unit


class BuildBuy(BaseModel):
    part: str
    decision: str        # build | buy | reuse
    tech: str            # named technology
    rationale: str


class TDR(BaseModel):
    component: str
    # PAINPOINT (grounded)
    painpoints: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)       # verbatim customer quotes
    frequency: int = 0
    # SOLUTION (technical)
    data_model: str = ""
    mechanism: str = ""
    spoken_mechanism: str = ""        # plain-language restatement for the video layer (jargon-free, gated)
    interface: str = ""
    integrations: list[str] = Field(default_factory=list)
    sequence: str = ""
    failure_modes: list[FailureMode] = Field(default_factory=list)
    budgets: list[Budget] = Field(default_factory=list)
    build_buy: list[BuildBuy] = Field(default_factory=list)
    derived_requirements: list[str] = Field(default_factory=list)
    # VALUE (grounded in EVI)
    value_eur_point: float | None = None
    value_eur_low: float | None = None
    value_eur_high: float | None = None
    value_basis: str = ""
    # QA
    verification: str = ""
    issues: list[str] = Field(default_factory=list)


class TechnicalDesign(BaseModel):
    segment: str = ""
    tdrs: list[TDR] = Field(default_factory=list)
    total_value_point_eur: float | None = None
    flags: list[str] = Field(default_factory=list)


# ── header-delimited parsing (robust to quotes / code in fields) ──────────────────────
_HEADS = {"DATA MODEL", "MECHANISM", "INTERFACE", "INTEGRATIONS", "SEQUENCE",
          "FAILURE MODES", "BUDGETS", "BUILD/BUY", "DERIVED REQUIREMENTS"}


def _sections(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    cur, buf = None, []
    for line in text.splitlines():
        m = re.match(r"^\s*#{1,4}\s*([A-Za-z /]+?)\s*$", line)
        if m and m.group(1).strip().upper() in _HEADS:
            if cur:
                out[cur] = "\n".join(buf).strip()
            cur, buf = m.group(1).strip().upper(), []
        elif cur is not None:
            buf.append(line)
    if cur:
        out[cur] = "\n".join(buf).strip()
    return out


def _bullets(block: str) -> list[str]:
    return [re.sub(r"^[-*]\s*", "", ln).strip() for ln in block.splitlines()
            if ln.strip().startswith(("-", "*"))]


def _pipe(block: str, n: int) -> list[list[str]]:
    rows = []
    for b in _bullets(block):
        parts = [p.strip() for p in b.split("|")]
        if len(parts) >= n and any(parts):
            rows.append(parts[:n] + [""] * (n - len(parts)))
    return rows


# ── generation (one header-delimited call per component) ──────────────────────────────
_GEN_SYS = (
    "You are a senior software architect writing the Technical Design Record (TDR) for ONE "
    "component of a system that solves SPECIFIC customer painpoints. Be deeply technical and "
    "TACTICAL — name real data structures, constraints, algorithms, API shapes, protocols and "
    "named technologies. Every design decision must trace to the stated painpoint. Do NOT invent "
    "customer statistics. Output EXACTLY these sections, each under its '## HEADING', no preamble:\n"
    "## DATA MODEL\n<entities, keys, constraints, the invariant that makes the pain impossible>\n"
    "## MECHANISM\n<the core algorithm/logic, step by step, concrete>\n"
    "## INTERFACE\n<endpoints/events: method path -> request -> response, idempotency>\n"
    "## INTEGRATIONS\n- <external system> | <protocol/API>\n"
    "## SEQUENCE\n<the request->...->done flow and state transitions>\n"
    "## FAILURE MODES\n- <failure> | <detection> | <recovery>\n"
    "## BUDGETS\n- <metric> | <target with a number and unit>\n"
    "## BUILD/BUY\n- <subpart> | <build|buy|reuse> | <named tech> | <why>\n"
    "## DERIVED REQUIREMENTS\n- <requirement implied by the above>\n"
)


def _vocab_line(vocab: list[str] | None) -> str:
    if not vocab:
        return ""
    return ("\n\nPrefer these REAL, named technologies/standards where they genuinely apply; do NOT "
            "invent standards or cite ones that do not exist:\n- " + "\n- ".join(vocab))


def _ctx(component: Element, pains: list[Pain], segment: str, vocab: list[str] | None = None) -> str:
    lines = [f"Segment: {segment}", f"Component: {component.name}",
             f"Its job: {component.responsibility}", "", "Customer painpoints it MUST solve:"]
    for p in pains:
        q = (p.quotes or [""])[0]
        lines.append(f"- {p.finding} (raised {p.frequency}x). Verbatim: \"{q[:160]}\"")
    return "\n".join(lines) + _vocab_line(vocab)


def generate_tdr(component: Element, pains: list[Pain], segment: str, llm: LLMClient,
                 vocab: list[str] | None = None) -> TDR:
    raw = llm.complete(_GEN_SYS, _ctx(component, pains, segment, vocab))
    s = _sections(raw)
    return TDR(
        component=component.name,
        painpoints=[p.label for p in pains],
        evidence=[(p.quotes or [""])[0] for p in pains if p.quotes][:3],
        frequency=sum(p.frequency for p in pains),
        data_model=s.get("DATA MODEL", ""),
        mechanism=s.get("MECHANISM", ""),
        interface=s.get("INTERFACE", ""),
        integrations=[" | ".join(r) for r in _pipe(s.get("INTEGRATIONS", ""), 2)],
        sequence=s.get("SEQUENCE", ""),
        failure_modes=[FailureMode(failure=r[0], detection=r[1], recovery=r[2])
                       for r in _pipe(s.get("FAILURE MODES", ""), 3)],
        budgets=[Budget(metric=r[0], target=r[1]) for r in _pipe(s.get("BUDGETS", ""), 2)],
        build_buy=[BuildBuy(part=r[0], decision=r[1], tech=r[2], rationale=r[3])
                   for r in _pipe(s.get("BUILD/BUY", ""), 4)],
        derived_requirements=_bullets(s.get("DERIVED REQUIREMENTS", "")),
    )


# ── adversarial verification (depth ≠ correctness) ────────────────────────────────────
_VERIFY_SYS = (
    "You are a skeptical staff engineer reviewing a component design against the painpoint it "
    "claims to solve. Answer in 3 terse lines:\n"
    "SOLVES: yes/partly/no — does the mechanism actually resolve the painpoint?\n"
    "GAP: the single strongest race condition, edge case, or failure the design does NOT cover.\n"
    "HARDEN: one concrete change you would add.\n"
    "Be specific and technical; no praise."
)


def verify_tdr(tdr: TDR, llm: LLMClient) -> tuple[str, list[str]]:
    user = (f"Painpoint(s): {'; '.join(tdr.painpoints)}\n\nMECHANISM:\n{tdr.mechanism}\n\n"
            f"DATA MODEL:\n{tdr.data_model}\n\nFAILURE MODES:\n"
            + "\n".join(f"- {f.failure} -> {f.detection} -> {f.recovery}" for f in tdr.failure_modes))
    verdict = llm.complete(_VERIFY_SYS, user).strip()
    issues: list[str] = []
    m = re.search(r"SOLVES:\s*(\w+)", verdict, re.I)
    if m and m.group(1).lower() in ("no", "partly"):
        issues.append(f"verification: mechanism only '{m.group(1).lower()}' solves the painpoint")
    return verdict, issues


# ── completeness gate (the inverted-altitude guard: depth must be present) ─────────────
def gate_tdr(tdr: TDR) -> list[str]:
    iss: list[str] = []
    if not tdr.painpoints:
        iss.append("TDR has no painpoint")
    for field in ("data_model", "mechanism", "interface", "sequence"):
        if len(getattr(tdr, field).split()) < 8:
            iss.append(f"TDR.{field} too thin (not technical enough)")
    if not tdr.failure_modes:
        iss.append("TDR has no failure modes (FMEA)")
    for f in tdr.failure_modes:
        if not (f.detection and f.recovery):
            iss.append(f"failure mode '{f.failure[:30]}' missing detection or recovery")
    if not any(re.search(r"\d", b.target) for b in tdr.budgets):
        iss.append("TDR has no budget with a number")
    if not any(b.tech for b in tdr.build_buy):
        iss.append("TDR build/buy names no concrete technology")
    if not tdr.derived_requirements:
        iss.append("TDR derives no requirements")
    if tdr.value_eur_point is None:
        iss.append("TDR not connected to value (no EVI)")
    return iss


# ── refine loop: close the completeness gate per component (generate→evaluate→refine) ──
_HEAD_SPEC = {
    "DATA MODEL": "## DATA MODEL\n<entities, keys, constraints, the invariant that makes the pain impossible>",
    "MECHANISM": "## MECHANISM\n<the core algorithm/logic, step by step, concrete>",
    "INTERFACE": "## INTERFACE\n<endpoints/events: method path -> request -> response, idempotency>",
    "SEQUENCE": "## SEQUENCE\n<the request->...->done flow and state transitions>",
    "FAILURE MODES": "## FAILURE MODES\n- <failure> | <detection> | <recovery>   (give at least two)",
    "BUDGETS": "## BUDGETS\n- <metric> | <target with a NUMBER and unit, e.g. p95 < 800 ms>   (give at least two)",
    "BUILD/BUY": "## BUILD/BUY\n- <subpart> | <build|buy|reuse> | <named real technology> | <why>",
    "DERIVED REQUIREMENTS": "## DERIVED REQUIREMENTS\n- <requirement implied by the above>",
}

_FIELD_HEAD = {"data_model": "DATA MODEL", "mechanism": "MECHANISM", "interface": "INTERFACE",
               "sequence": "SEQUENCE"}

_REFINE_SYS = (
    "You are completing a Technical Design Record that is missing required engineering detail. "
    "Output ONLY the requested sections, each under its exact '## HEADING', no preamble. Be concrete "
    "and tactical: name real technologies, put a NUMBER and unit in every budget, give every failure "
    "mode a detection AND a recovery. Do NOT invent customer statistics."
)


def _missing_heads(tdr: TDR) -> list[str]:
    """Which '## HEADING's are absent or too thin — drives the targeted re-prompt."""
    need: list[str] = []
    for f, h in _FIELD_HEAD.items():
        if len(getattr(tdr, f).split()) < 8:
            need.append(h)
    if len(tdr.failure_modes) < 1:
        need.append("FAILURE MODES")
    if not any(re.search(r"\d", b.target) for b in tdr.budgets):
        need.append("BUDGETS")
    if not any(b.tech for b in tdr.build_buy):
        need.append("BUILD/BUY")
    if not tdr.derived_requirements:
        need.append("DERIVED REQUIREMENTS")
    return need


def _apply_sections(tdr: TDR, s: dict[str, str]) -> None:
    """Fill only fields the refine pass actually returned (never blank an existing one)."""
    if s.get("DATA MODEL"): tdr.data_model = s["DATA MODEL"]
    if s.get("MECHANISM"): tdr.mechanism = s["MECHANISM"]
    if s.get("INTERFACE"): tdr.interface = s["INTERFACE"]
    if s.get("SEQUENCE"): tdr.sequence = s["SEQUENCE"]
    if s.get("INTEGRATIONS"):
        tdr.integrations = [" | ".join(r) for r in _pipe(s["INTEGRATIONS"], 2)] or tdr.integrations
    if s.get("FAILURE MODES"):
        fm = [FailureMode(failure=r[0], detection=r[1], recovery=r[2]) for r in _pipe(s["FAILURE MODES"], 3)]
        if fm: tdr.failure_modes = fm
    if s.get("BUDGETS"):
        bg = [Budget(metric=r[0], target=r[1]) for r in _pipe(s["BUDGETS"], 2)]
        if bg: tdr.budgets = bg
    if s.get("BUILD/BUY"):
        bb = [BuildBuy(part=r[0], decision=r[1], tech=r[2], rationale=r[3]) for r in _pipe(s["BUILD/BUY"], 4)]
        if bb: tdr.build_buy = bb
    if s.get("DERIVED REQUIREMENTS"):
        dr = _bullets(s["DERIVED REQUIREMENTS"])
        if dr: tdr.derived_requirements = dr


def refine_tdr(tdr: TDR, component: Element, pains: list[Pain], segment: str,
               llm: LLMClient, vocab: list[str] | None = None, rounds: int = 2) -> TDR:
    for _ in range(rounds):
        need = _missing_heads(tdr)
        if not need:
            break
        ask = "\n".join(_HEAD_SPEC[h] for h in need)
        user = (_ctx(component, pains, segment, vocab) +
                "\n\nThese sections are MISSING or too thin. Provide ONLY them, fully concrete:\n" + ask)
        _apply_sections(tdr, _sections(llm.complete(_REFINE_SYS, user)))
    return tdr


# ── speakable distillation: TDR depth → video-layer (plain mechanism + 1 number + 1 safeguard) ──
_TIMEUNIT = re.compile(r"\b\d[\d.,]*\s*(ms|millisecond|sec|second|s|min|minute|hour|hr|h|day|week)s?\b", re.I)


def _pick_metric(budgets: list[Budget]) -> str:
    """Pick ONE speakable design parameter: prefer a time/latency target (speakable, gate-safe);
    NEVER an error-rate '%' (the prose hype-guard rejects '%', and a % error budget reads as in-the-
    weeds in a spoken script)."""
    cands = [b.target.strip() for b in budgets if re.search(r"\d", b.target) and "%" not in b.target]
    timed = [c for c in cands if _TIMEUNIT.search(c)]
    return (timed or cands or [""])[0]


_SPOKEN_SYS = (
    "Restate this software mechanism in plain spoken language for a NON-TECHNICAL audience, in 1-2 "
    "sentences. Say WHAT IT DOES and WHY it helps — never HOW it is built. FORBIDDEN: product names, "
    "protocol or standard codes (HL7/FHIR/SNOMED/ORU^R01), code identifiers, back-ticks, version "
    "numbers, acronyms. Plain English anyone would understand. Output ONLY the sentence(s)."
)


def spokenize_tdr(tdr: TDR, llm: LLMClient, rounds: int = 2) -> TDR:
    """Generate the jargon-free spoken_mechanism AT THE SOURCE — the model restates its OWN mechanism
    (grounded restatement, not fabrication), GATED by the shared spoken-safe definition; fail-closed
    to voice.clean() if the model won't comply. This is why the composer never needs an output scrub."""
    out = ""
    for _ in range(rounds):
        out = llm.complete(_SPOKEN_SYS, f"Component: {tdr.component}\nMechanism: {tdr.mechanism}").strip()
        if out and not voice.violations(out):
            tdr.spoken_mechanism = out
            return tdr
    tdr.spoken_mechanism = voice.clean(out or tdr.mechanism)        # fail-closed
    return tdr


def spokenize_design(tech: "TechnicalDesign", llm: LLMClient) -> "TechnicalDesign":
    """Fill any missing spoken_mechanism. Idempotent: skips TDRs already done (e.g. cached ones)."""
    for t in tech.tdrs:
        if not t.spoken_mechanism:
            spokenize_tdr(t, llm)
    return tech


def speakable(tdr: TDR) -> dict:
    """Distill a TDR into the video layer: a jargon-free mechanism, ONE numeric design parameter, and
    ONE failure→recovery. Prefers the gated spoken_mechanism (clean at source); falls back to
    voice.clean() of the engineer mechanism for legacy TDRs without one."""
    if tdr.spoken_mechanism:
        mech = tdr.spoken_mechanism
    else:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", tdr.mechanism) if s.strip()][:2]
        mech = voice.clean(" ".join(sents))
    metric = _pick_metric(tdr.budgets)
    fm = tdr.failure_modes[0] if tdr.failure_modes else None
    safeguard = voice.clean(f"{fm.failure} → {fm.recovery}") if fm and fm.recovery else ""
    return {"mechanism": mech, "metric": metric, "safeguard": safeguard}


# ── orchestrator: painpoint → solution → value, per component ─────────────────────────
def design_technical(diag: Diagnosis, arch: Architecture, quant: QuantifyModel,
                     segment: str, llm: LLMClient, reference_vocab: list[str] | None = None) -> TechnicalDesign:
    by_label = {p.label: p for p in diag.pains}
    evi = {i.pain_label: i for i in quant.issues}
    tdrs: list[TDR] = []
    assigned: set[str] = set()                  # avoid double-counting a pain's EVI across components

    for e in arch.elements:
        if e.escalation:
            continue
        pains = [by_label[l] for l in e.addresses if l in by_label and by_label[l].scope == "addressable"]
        if not pains:
            continue
        tdr = generate_tdr(e, pains, segment, llm, reference_vocab)

        vp = vl = vh = 0.0
        basis: list[str] = []
        for p in pains:
            iv = evi.get(p.label)
            if iv and iv.evi_point_eur is not None and p.label not in assigned:
                vp += iv.evi_point_eur
                vl += iv.evi_low_eur or 0.0
                vh += iv.evi_high_eur or 0.0
                assigned.add(p.label)
                basis.append(p.label)
        if basis:
            tdr.value_eur_point, tdr.value_eur_low, tdr.value_eur_high = round(vp, 2), round(vl, 2), round(vh, 2)
            tdr.value_basis = ("recovers the EVI attributed to: " + ", ".join(basis)
                               + " (directional; hardens with the clinic's real volume + pricing)")

        refine_tdr(tdr, e, pains, segment, llm, reference_vocab)   # close completeness gaps
        spokenize_tdr(tdr, llm)                                    # jargon-free spoken restatement (gated)
        tdr.verification, vissues = verify_tdr(tdr, llm)
        tdr.issues = gate_tdr(tdr) + vissues
        tdrs.append(tdr)

    total = round(sum(t.value_eur_point or 0 for t in tdrs), 2) or None
    flags = [f"{t.component}: {'; '.join(t.issues)}" for t in tdrs if t.issues]
    return TechnicalDesign(segment=segment, tdrs=tdrs, total_value_point_eur=total, flags=flags)

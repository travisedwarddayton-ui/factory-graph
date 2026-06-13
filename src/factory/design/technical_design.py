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


def _ctx(component: Element, pains: list[Pain], segment: str) -> str:
    lines = [f"Segment: {segment}", f"Component: {component.name}",
             f"Its job: {component.responsibility}", "", "Customer painpoints it MUST solve:"]
    for p in pains:
        q = (p.quotes or [""])[0]
        lines.append(f"- {p.finding} (raised {p.frequency}x). Verbatim: \"{q[:160]}\"")
    return "\n".join(lines)


def generate_tdr(component: Element, pains: list[Pain], segment: str, llm: LLMClient) -> TDR:
    raw = llm.complete(_GEN_SYS, _ctx(component, pains, segment))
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


# ── orchestrator: painpoint → solution → value, per component ─────────────────────────
def design_technical(diag: Diagnosis, arch: Architecture, quant: QuantifyModel,
                     segment: str, llm: LLMClient) -> TechnicalDesign:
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
        tdr = generate_tdr(e, pains, segment, llm)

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

        tdr.verification, vissues = verify_tdr(tdr, llm)
        tdr.issues = gate_tdr(tdr) + vissues
        tdrs.append(tdr)

    total = round(sum(t.value_eur_point or 0 for t in tdrs), 2) or None
    flags = [f"{t.component}: {'; '.join(t.issues)}" for t in tdrs if t.issues]
    return TechnicalDesign(segment=segment, tdrs=tdrs, total_value_point_eur=total, flags=flags)

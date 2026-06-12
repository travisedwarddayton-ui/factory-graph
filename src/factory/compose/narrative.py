"""COMPOSE — the narrative node. GENERAL, segment-agnostic.

Takes the three upstream node outputs and composes the video narrative:
    DIAGNOSE  (Diagnosis: pains + verbatim quotes + findings)  → the PROBLEM beats
    DESIGN    (Architecture: elements that address each pain)   → the SOLUTION beats
    QUANTIFY  (QuantifyModel: EVI per issue + net recoverable)  → the IMPACT

Design rule that fixes the old node's green-theater gate: FACTS ARE PINNED FROM SOURCE,
not generated. Each beat's quote is the verbatim review quote, its € is QUANTIFY's EVI,
its solution is the DESIGN element's responsibility. The LLM only writes connective prose
(title/hook/per-beat sentence/CTA) and is forbidden from inventing numbers — the gate then
verifies the prose introduced no figure that isn't in the pinned facts. So the narrative
can't drift from the data, and it can't be hardcoded to one segment.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, _norm, _parse_json
from ..design.architecture_design import Architecture
from ..quantify.infonomics import QuantifyModel


# ── output contract ───────────────────────────────────────────────────────────────────
class Beat(BaseModel):
    pain_label: str
    problem: str                       # the distilled finding (grounded diagnostic)
    evidence: str                      # ONE verbatim customer quote (pinned from diagnosis)
    solution: str                      # design element responsibility addressing this pain
    solution_element: str = ""         # element name (provenance)
    impact_point_eur: float | None = None
    impact_low_eur: float | None = None
    impact_high_eur: float | None = None
    channels: list[str] = Field(default_factory=list)
    narration: str = ""                # LLM connective prose (grounded; gate-checked)


class Narrative(BaseModel):
    segment: str = ""
    client_name: str = ""
    title: str = ""
    hook: str = ""
    beats: list[Beat] = Field(default_factory=list)
    escalated: list[str] = Field(default_factory=list)   # out_of_scope pains: human-handled, NOT "fixed"
    net_recoverable_eur: float | None = None
    recoverable_low_eur: float | None = None
    recoverable_high_eur: float | None = None
    cta: str = ""
    invariant: str = "the AI knows exactly where its job ends and the human's begins"
    flags: list[str] = Field(default_factory=list)       # warnings (e.g. featured pain w/o design solution)


class ComposeGroundingError(AssertionError):
    """Raised when a HARD grounding invariant fails — a code bug, not a transient."""

    def __init__(self, violations: list[str]):
        self.violations = violations
        super().__init__("COMPOSE hard-grounding violation(s):\n  - " + "\n  - ".join(violations))


# ── deterministic assembly (facts pinned from source) ─────────────────────────────────
def _solution_for(pain_label: str, arch: Architecture) -> tuple[str, str]:
    for e in arch.elements:
        if not e.escalation and pain_label in e.addresses:
            return e.name, e.responsibility
    return "", ""


def select_featured(quant: QuantifyModel, diagnosis: Diagnosis, arch: Architecture,
                    top_n: int = 3) -> tuple[list[Beat], list[str]]:
    """Top-N addressable issues by QUANTIFY's ranking → grounded Beats. Facts pinned, no prose yet."""
    finding = {p.label: p.finding for p in diagnosis.pains}
    quotes = {p.label: p.quotes for p in diagnosis.pains}
    beats: list[Beat] = []
    warnings: list[str] = []
    for iv in (i for i in quant.issues if i.scope == "addressable"):
        if len(beats) >= top_n:
            break
        elem, resp = _solution_for(iv.pain_label, arch)
        if not resp:
            warnings.append(f"featured pain '{iv.pain_label}' has no DESIGN solution element")
        beats.append(Beat(
            pain_label=iv.pain_label,
            problem=finding.get(iv.pain_label, iv.pain_label),
            evidence=(quotes.get(iv.pain_label) or [""])[0],
            solution=resp, solution_element=elem,
            impact_point_eur=iv.evi_point_eur, impact_low_eur=iv.evi_low_eur,
            impact_high_eur=iv.evi_high_eur, channels=iv.channels,
        ))
    escalated = [i.pain_label for i in quant.issues if i.scope == "out_of_scope"]
    return beats, escalated


# ── generative connective prose (grounded; numbers forbidden) ─────────────────────────
_COPY_SYSTEM = (
    "You write a short, honest LinkedIn case-study video narrative for an AI consultant. "
    "You are given PINNED FACTS per beat (the problem, a customer quote shown separately on screen, "
    "and the fix) plus one recoverable figure. RULES: "
    "(1) Each `narration` is ONE sentence that states the problem and how the fix resolves it — do "
    "NOT merely repeat the customer quote (it is shown separately on screen). "
    "(2) Use ONLY the given facts. NEVER invent statistics, percentages, or multipliers "
    "(no 'double', no '%'). "
    "(3) The ONLY number you may state anywhere is `recoverable_phrase`, written exactly as given. "
    "(4) `title`: punchy and specific; you may name the client and/or the recoverable figure; avoid "
    "filler verbs like 'Transforming' or 'Revolutionizing'. "
    "Return STRICT JSON: {title, hook, beats:[{pain_label, narration}], cta}. No prose outside JSON."
)


def compose_copy(nar: Narrative, llm: LLMClient) -> Narrative:
    phrase = (f"€{round(nar.net_recoverable_eur / 1000):,}K"
              if nar.net_recoverable_eur is not None else "an unquantified amount")
    facts = {
        "segment": nar.segment, "client": nar.client_name or f"a {nar.segment}",
        "recoverable_phrase": phrase,        # the ONLY number the model may state, pre-formatted
        "beats": [{"pain_label": b.pain_label, "problem": b.problem,
                   "customer_quote": b.evidence, "fix": b.solution} for b in nar.beats],
    }
    import json as _json
    data = _parse_json(llm.complete(_COPY_SYSTEM, _json.dumps(facts, ensure_ascii=False)))
    data = data if isinstance(data, dict) else {}
    nar.title = str(data.get("title", "")).strip()
    nar.hook = str(data.get("hook", "")).strip()
    nar.cta = str(data.get("cta", "")).strip()
    by_label = {str(b.get("pain_label", "")).strip(): str(b.get("narration", "")).strip()
                for b in data.get("beats", []) if isinstance(b, dict)}
    for b in nar.beats:
        b.narration = by_label.get(b.pain_label, "")
    return nar


# ── grounding gate ────────────────────────────────────────────────────────────────────
_MONEY = re.compile(r"€\s?\d[\d.,]*\s*[kKmM]?|\b\d[\d.,]*\s*[kKmM]\b|\b\d{1,3}(?:,\d{3})+\b")
# multiplier/percentage hype — but NOT "double-booking" (a legitimate domain term, not a claim)
_HYPE = re.compile(r"\b(?:doubl|tripl|quadrupl)(?:e|ed|ing)(?![\s-]?book)|\b\d+\s*x\b|\bx\s*\d+\b"
                   r"|\b\d+\s*%|\b\d+\s*percent\b", re.I)


def _to_number(tok: str) -> float:
    t = tok.replace("€", "").replace(",", "").strip()
    mult = 1.0
    if t and t[-1] in "kK":
        mult, t = 1_000, t[:-1]
    elif t and t[-1] in "mM":
        mult, t = 1_000_000, t[:-1]
    try:
        return float(t) * mult
    except ValueError:
        return float("nan")


def hard_grounding(nar: Narrative, diagnosis: Diagnosis, quant: QuantifyModel) -> list[str]:
    """Deterministic truth: the narrative's pinned facts must equal the source. Bug → raise."""
    v: list[str] = []
    labels = {p.label for p in diagnosis.pains}
    addressable = {p.label for p in diagnosis.pains if p.scope == "addressable"}
    qbyl = {p.label: p.quotes for p in diagnosis.pains}
    for b in nar.beats:
        if b.pain_label not in labels:
            v.append(f"beat '{b.pain_label}' is not a diagnosed pain")
        elif b.pain_label not in addressable:
            v.append(f"beat '{b.pain_label}' is not addressable (can't be a solution beat)")
        if b.evidence and _norm(b.evidence) not in {_norm(q) for q in qbyl.get(b.pain_label, [])}:
            v.append(f"beat '{b.pain_label}' quote is not verbatim from the diagnosis")
        if b.pain_label in nar.escalated:
            v.append(f"beat '{b.pain_label}' is out_of_scope but presented as fixed")
    # the recoverable figure must equal QUANTIFY's, exactly (pinned)
    if nar.net_recoverable_eur != quant.net_recoverable_evi_eur:
        v.append(f"net_recoverable {nar.net_recoverable_eur} != QUANTIFY {quant.net_recoverable_evi_eur}")
    return v


def prose_checks(nar: Narrative) -> list[str]:
    """Retryable: the LLM prose must not introduce hype or numbers absent from the pinned facts."""
    out: list[str] = []
    allowed = [x for x in ([nar.net_recoverable_eur, nar.recoverable_low_eur, nar.recoverable_high_eur]
                           + [b.impact_point_eur for b in nar.beats]
                           + [b.impact_low_eur for b in nar.beats]
                           + [b.impact_high_eur for b in nar.beats]) if x is not None]
    blobs = [nar.title, nar.hook, nar.cta] + [b.narration for b in nar.beats]
    for text in blobs:
        if not text:
            continue
        if _HYPE.search(text):
            out.append(f"prose introduces an unsupported multiplier/percentage: '{_HYPE.search(text).group()}'")
        for tok in _MONEY.findall(text):
            n = _to_number(tok)
            if n == n and not any(abs(n - a) <= max(1.0, 0.05 * a) for a in allowed):
                out.append(f"prose states a € figure '{tok}' not in the pinned facts")
    if not nar.beats or any(not b.narration for b in nar.beats):
        out.append("one or more beats have no narration")
    if nar.invariant.lower() not in (" ".join(blobs)).lower():
        out.append("brand invariant line missing from the narrative")
    return out


# ── orchestrator + QA loop ────────────────────────────────────────────────────────────
def compose_narrative(diagnosis: Diagnosis, architecture: Architecture, quant: QuantifyModel,
                      segment: str, llm: LLMClient, client_name: str = "", top_n: int = 3) -> Narrative:
    beats, escalated = select_featured(quant, diagnosis, architecture, top_n)
    nar = Narrative(segment=segment, client_name=client_name, beats=beats, escalated=escalated,
                    net_recoverable_eur=quant.net_recoverable_evi_eur,
                    recoverable_low_eur=quant.recoverable_evi_low_eur,
                    recoverable_high_eur=quant.recoverable_evi_high_eur)
    nar.flags = [f"warning: featured pain '{b.pain_label}' has no DESIGN solution"
                 for b in beats if not b.solution]
    nar = compose_copy(nar, llm)
    # carry the invariant into the closing prose if the model dropped it (it's a brand constant)
    if nar.invariant.lower() not in (nar.cta + nar.hook).lower():
        nar.cta = (nar.cta + " — " + nar.invariant).strip(" —")
    return nar


def compose_qa(diagnosis: Diagnosis, architecture: Architecture, quant: QuantifyModel,
               segment: str, llm: LLMClient, client_name: str = "", top_n: int = 3,
               max_attempts: int = 3) -> Narrative:
    """Hard-grounding violation → raise (code bug). Prose issue → repeat bounded, then escalate."""
    last: tuple[Narrative, list[str]] | None = None
    for attempt in range(1, max_attempts + 1):
        nar = compose_narrative(diagnosis, architecture, quant, segment, llm, client_name, top_n)
        hard = hard_grounding(nar, diagnosis, quant)
        if hard:
            raise ComposeGroundingError(hard)
        soft = prose_checks(nar)
        if not soft:
            nar.flags.append(f"COMPOSE QA: passed all grounding checks (attempt {attempt})")
            return nar
        last = (nar, soft)
    nar, soft = last                                      # type: ignore[misc]
    nar.flags.append(f"COMPOSE QA: ESCALATE — prose checks still failing after {max_attempts}: {soft}")
    return nar

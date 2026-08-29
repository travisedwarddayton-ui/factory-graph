"""Factory metagraph state + the schemas each stage produces.

One FactoryState flows through five stages. Each stage writes its typed artifact;
each gate reads it. PSI ValueStory is the COMPOSE contract; its Impact is qualified
by a researched MoneyModel whose headline is a COMPUTED output with provenance.

Amended after the Turó Park dry run:
- EconomicLever carries multiple sources + independence + geography + confidence.
- MoneyModel.headline is computed (not asserted) and records its provenance.
- ValueStory.title declares the impact it claims, so COMPOSE can check the title traces.
- PRODUCE emits a private/public PAIR of VideoSpecs, never a hybrid.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Shared
# --------------------------------------------------------------------------- #
class Evidence(BaseModel):
    kind: str            # "review" | "metric" | "benchmark"
    content: str
    ref: str = ""


class Mode(str, Enum):
    can = "CAN"
    did = "DID"


# --------------------------------------------------------------------------- #
# Stage 1 — DIAGNOSE
# --------------------------------------------------------------------------- #
class PainCluster(BaseModel):
    id: str
    label: str
    frequency: int
    severity: str
    evidence: list[Evidence]
    scope: str = "operational"   # operational (front-desk, our lane) | clinical (escalate)
    finding: str = ""            # the distilled diagnostic a consultant SAYS (not a read-aloud)


# --------------------------------------------------------------------------- #
# Stage 2 — DESIGN
# --------------------------------------------------------------------------- #
class NodeSpec(BaseModel):
    name: str
    role: str
    addresses: str | None = None
    gate: str | None = None


class AdapterSpec(BaseModel):
    name: str
    protocol: str


class GraphSpec(BaseModel):
    name: str
    state_fields: list[str] = Field(default_factory=list)
    nodes: list[NodeSpec] = Field(default_factory=list)
    adapters: list[AdapterSpec] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Stage 3 — QUANTIFY  (researched, cited, INDEPENDENT, geography-fit)
# --------------------------------------------------------------------------- #
class EconomicLever(BaseModel):
    name: str
    value: float
    unit: str
    basis: str
    sources: list[str] = Field(default_factory=list)   # ≥1 required
    independent: bool = False        # ≥1 source NOT selling the cure
    geography: str = ""              # must fit the target market
    confidence: str = "low"          # low | medium | high


class MoneyModel(BaseModel):
    formula: str
    assumptions: list[str] = Field(default_factory=list)
    levers: list[EconomicLever] = Field(default_factory=list)
    annual_value_eur: float | None = None
    uplift_pct: float | None = None     # computed onboarding uplift (fraction), for spoken copy
    # headline must be COMPUTED from the levers/formula, never asserted:
    headline: str = ""
    headline_provenance: list[str] = Field(default_factory=list)   # lever names it derives from
    computed: bool = False


class TargetProfile(BaseModel):
    """The clinic-specific projection inputs. `provided=True` means real numbers from
    the clinic (high confidence); otherwise these are segment estimates (directional)."""
    provided: bool = False
    new_patient_inquiries_per_week: float = 25.0
    unanswered_inquiry_pct: float = 0.23        # directional (vendor) until provided
    recover_pct: float = 0.60                   # share of missed inquiries we recover
    no_show_baseline_pct: float = 0.15          # EU range
    appts_per_week: float = 60.0
    visit_value_eur: float = 150.0
    new_patient_value_eur: float = 300.0        # near-term
    new_patient_ltv_eur: float = 4500.0         # directional (US benchmark) until provided


class PainCategory(BaseModel):
    """One pain category — SEGMENT CONTENT, not factory code."""
    id: str
    label: str
    severity: str
    scope: str = "operational"      # operational | clinical
    keywords: list[str] = Field(default_factory=list)
    finding: str = ""
    anchors: list[str] = Field(default_factory=list)


class DiagnoseConfig(BaseModel):
    """Per-segment DIAGNOSE content — the 'material' the invariant nodes run on.
    Taxonomy + refine hints + thresholds all live here. Swap it for a new segment;
    the DIAGNOSE nodes do not change. Empty default = no content (caller must load a pack)."""
    categories: list[PainCategory] = Field(default_factory=list)
    residual_hints: dict[str, list[str]] = Field(default_factory=dict)
    min_frequency: int = 3
    coverage_floor: float = 0.60
    max_refine: int = 1


class ComposeTemplate(BaseModel):
    """COMPOSE template — authored copy stored on the graph. This is where altitude is
    controlled: the capability is written once, clean (no jargon, no buzzwords), and
    reused. Swap the template for a different brand/segment; the code stays put."""
    title: str = "Could {clinic} double its onboarding? I read the reviews and ran the numbers"
    title_claims_impact: str = "onboarding"     # title's claim traces to this computed impact
    pain: str = "lose patients before the first visit because the front desk is unreliable"
    cost_of_inaction: str = ("every ignored inquiry is a first visit — and the lifetime of care "
                             "behind it — gone")
    capability: str = ("answers every patient in seconds in their language, books real, held "
                       "slots, and reminds them so they show up")
    proof_beat: str = ("real slot reservation with locking; runs under EU health-data rules, "
                       "nothing leaves Europe")
    impact_metric: str = "onboarding rate (inquiry → booked → shown)"
    impact_baseline: str = "leaking at every step"


class ProduceTemplate(BaseModel):
    """PRODUCE render scaffold — narration beats stored on the graph. {placeholders}
    are filled from the ValueStory + the design graph. {invariant} is forced to the
    brand invariant line, so every cut carries it (gate-safe)."""
    cold_open: str = ("Could {clinic} double its onboarding with AI? I read its reviews and ran "
                      "the numbers. Honest answer up front: no — not double. But what's real is better.")
    problem: str = ("The doctors are loved. The front desk is where they lose patients — and the "
                    "reviews show exactly how.")
    # EDUCATION — the graph-as-storyboard. Walks the top pains as teach beats
    # (their complaint → why it happens → the mechanism → the outcome). One per fixed pain.
    education_intro: str = "Here's the fix on paper — one node per problem."
    education_depth: int = 3        # walk the top-N pains by frequency (param, not code)
    # Each beat = {finding} (the distilled diagnostic, spoken) + the mechanism. No read-aloud.
    education_beats: dict[str, str] = Field(default_factory=lambda: {
        "booking": ("{finding}. That happens when a shared calendar lets two bookings grab one time. "
                    "This holds the slot the moment it's offered — a real reservation — so a second "
                    "patient can't take it."),
        "communication": ("{finding}. No human watches every channel in three languages at once. "
                          "This answers in seconds, in their language, on every channel."),
        "waiting_noshow": ("{finding}. Reminders are the one change the trials show cuts no-shows by "
                          "about a third; this sends them automatically."),
        "billing_refunds": ("{finding}. Every price is quoted up front, and refund status is answered "
                           "the moment they ask — no black hole."),
        "staff_conduct": ("{finding}. Every patient gets the same calm, instant handling, and real "
                         "friction routes straight to a manager."),
    })
    education_fallback: str = "{finding}. This node handles it directly."
    closing: str = ("It all runs under EU health-data rules — nothing leaves Europe — and anything "
                    "clinical goes straight to your team: {invariant}.")
    impact: str = ("Same doctors, same demand — but the patients who used to leak away get caught: "
                   "{impact_phrase}.")
    cta_public: str = ("Built once, it runs in any clinic. If those reviews sound familiar, "
                       "the link's below.")
    cta_private: str = ("This one's built for you, {clinic} — your reviews, your languages. "
                        "If you want it, it's yours; here's my direct line.")
    anonymized_clinic: str = "a private clinic in Barcelona"   # public cut NEVER names the target


class FactoryParams(BaseModel):
    """All stage parameters, stored ON the factory graph so a new target = new data,
    not new code. This is the scale seam: swap params, rerun, get a new product."""
    diagnose: DiagnoseConfig | None = None    # per-segment pack loaded by the factory (None → caller loads)
    target: TargetProfile = Field(default_factory=TargetProfile)
    compose: ComposeTemplate = Field(default_factory=ComposeTemplate)
    produce: ProduceTemplate = Field(default_factory=ProduceTemplate)


# --------------------------------------------------------------------------- #
# Stage 4 — COMPOSE  (PSI value story)
# --------------------------------------------------------------------------- #
class Problem(BaseModel):
    id: str
    segment: str
    pain: str
    evidence: list[Evidence]
    cost_of_inaction: str


class Solution(BaseModel):
    id: str
    addresses: str
    capability: str
    proof_beat: str


class Impact(BaseModel):
    id: str
    from_solution: str
    metric: str
    baseline: str
    target: str
    money_model: MoneyModel
    mode: Mode = Mode.can


class ValueStory(BaseModel):
    title: str
    title_claims_impact: str = ""    # Impact.id the title's claim must trace to ("" == qualitative)
    problems: list[Problem] = Field(default_factory=list)
    solutions: list[Solution] = Field(default_factory=list)
    impacts: list[Impact] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Stage 5 — PRODUCE  (private/public pair)
# --------------------------------------------------------------------------- #
class VideoSpec(BaseModel):
    cut: str = "public"              # "private" (named, direct CTA) | "public" (anon, segment CTA)
    narration: str = ""
    underlord_prompt: str = ""
    composition: dict[str, Any] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# The flowing state
# --------------------------------------------------------------------------- #
class FactoryState(BaseModel):
    segment: str
    region: str = ""
    client_name: str = ""            # the specific target (e.g. "Turó Park"); "" → anonymized
    target_market: str = "EU"        # drives the geography-fit gate
    source_ref: str = ""

    params: "FactoryParams" = Field(default_factory=lambda: FactoryParams())  # stage params on the graph
    diagnosis: list[PainCluster] = Field(default_factory=list)
    current_state: Any = None                # grounded current-state EVALUATION (corpus-only, € fail-closed)
    solution_spec: GraphSpec | None = None
    economics: MoneyModel | None = None      # QUANTIFY output, consumed by COMPOSE
    value_story: ValueStory | None = None
    videos: list[VideoSpec] = Field(default_factory=list)   # private + public
    one_pager: str = ""

    refine_count: dict[str, int] = Field(default_factory=dict)
    issues: list[str] = Field(default_factory=list)
    status: str = "running"
    escalation_reason: str = ""
    audit: list[str] = Field(default_factory=list)

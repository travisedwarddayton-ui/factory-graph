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


class DiagnoseParams(BaseModel):
    """DIAGNOSE sub-graph parameters — carried on the factory graph, not hardcoded."""
    min_frequency: int = 3
    coverage_floor: float = 0.60
    max_refine: int = 1


class FactoryParams(BaseModel):
    """All stage parameters, stored ON the factory graph so a new target = new data,
    not new code. This is the scale seam: swap params, rerun, get a new product."""
    diagnose: DiagnoseParams = Field(default_factory=DiagnoseParams)
    target: TargetProfile = Field(default_factory=TargetProfile)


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
    target_market: str = "EU"        # drives the geography-fit gate
    source_ref: str = ""

    params: "FactoryParams" = Field(default_factory=lambda: FactoryParams())  # stage params on the graph
    diagnosis: list[PainCluster] = Field(default_factory=list)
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

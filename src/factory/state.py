"""Factory metagraph state + the schemas each stage produces.

One FactoryState flows through five stages. Each stage writes its typed artifact;
each gate reads it. PSI ValueStory is the COMPOSE contract (shared with the
video-creation framework); its Impact is qualified by a researched MoneyModel.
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
    frequency: int                  # how many reviews hit this cluster
    severity: str                   # low | medium | high
    evidence: list[Evidence]        # REQUIRED — grounded, never asserted


# --------------------------------------------------------------------------- #
# Stage 2 — DESIGN  (the emitted LangGraph)
# --------------------------------------------------------------------------- #
class NodeSpec(BaseModel):
    name: str
    role: str                       # what it does (capability-level)
    addresses: str | None = None    # PainCluster.id it solves (coverage)
    gate: str | None = None         # name of the gate guarding it, if any


class AdapterSpec(BaseModel):
    name: str
    protocol: str                   # e.g. "CalendarAdapter"


class GraphSpec(BaseModel):
    name: str
    state_fields: list[str] = Field(default_factory=list)
    nodes: list[NodeSpec] = Field(default_factory=list)
    adapters: list[AdapterSpec] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Stage 3 — QUANTIFY  (researched, cited economics)
# --------------------------------------------------------------------------- #
class EconomicLever(BaseModel):
    name: str                       # e.g. "patient lifetime value"
    value: float
    unit: str                       # "EUR" | "EUR/yr" | "%"
    basis: str                      # how it enters the model
    source: str                     # CITATION — required by the gate
    confidence: str = "medium"      # low | medium | high


class MoneyModel(BaseModel):
    formula: str                    # human-readable calc
    assumptions: list[str] = Field(default_factory=list)
    levers: list[EconomicLever] = Field(default_factory=list)
    annual_value_eur: float | None = None


# --------------------------------------------------------------------------- #
# Stage 4 — COMPOSE  (PSI value story; impact qualified by MoneyModel)
# --------------------------------------------------------------------------- #
class Problem(BaseModel):
    id: str
    segment: str
    pain: str
    evidence: list[Evidence]
    cost_of_inaction: str


class Solution(BaseModel):
    id: str
    addresses: str                  # Problem.id
    capability: str                 # altitude line
    proof_beat: str                 # one technical layer, capped


class Impact(BaseModel):
    id: str
    from_solution: str              # Solution.id
    metric: str
    baseline: str
    target: str
    money_model: MoneyModel         # real economics, not a hand-wave
    mode: Mode = Mode.can


class ValueStory(BaseModel):
    title: str
    problems: list[Problem] = Field(default_factory=list)
    solutions: list[Solution] = Field(default_factory=list)
    impacts: list[Impact] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Stage 5 — PRODUCE
# --------------------------------------------------------------------------- #
class VideoSpec(BaseModel):
    narration: str = ""
    underlord_prompt: str = ""
    composition: dict[str, Any] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# The flowing state
# --------------------------------------------------------------------------- #
class FactoryState(BaseModel):
    # inputs
    segment: str
    region: str = ""
    source_ref: str = ""            # reviews path / config

    # stage outputs
    diagnosis: list[PainCluster] = Field(default_factory=list)
    solution_spec: GraphSpec | None = None
    value_story: ValueStory | None = None
    video: VideoSpec | None = None
    one_pager: str = ""

    # control
    refine_count: dict[str, int] = Field(default_factory=dict)
    issues: list[str] = Field(default_factory=list)
    status: str = "running"         # running | done | escalated
    escalation_reason: str = ""
    audit: list[str] = Field(default_factory=list)

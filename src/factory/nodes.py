"""The five stages + the routers that wire gate → refine/escalate.

Generative bodies (LLM, web research, codegen, rendering) raise NotImplementedError
by design — the stage contracts, the gates, and the control flow are the deliverable.
Gate evaluation and routing are real (pure logic over state).
"""

from __future__ import annotations

from . import gates
from .state import FactoryState

MAX_REFINE = 2          # bounded refine before escalation


# --------------------------------------------------------------------------- #
# Stages (generate)
# --------------------------------------------------------------------------- #
def diagnose(state: FactoryState) -> dict:
    """Reviews → grounded PainClusters. Binds: review ingest + clustering (local model)."""
    raise NotImplementedError("bind review-intelligence diagnosis (ingest → cluster → ground)")


def design_solution(state: FactoryState) -> dict:
    """PainClusters → GraphSpec (the emitted LangGraph). Then codegen scaffolds the repo."""
    raise NotImplementedError("bind solution-graph designer (pains → GraphSpec) + codegen")


def research_economics(state: FactoryState) -> dict:
    """Research most-probable real economics via the web; produce a CITED MoneyModel.

    Binds web search/fetch + a money-model builder. Every EconomicLever must carry a
    source — the economics gate rejects uncited levers (never invent numbers)."""
    raise NotImplementedError("bind economics research (web, cited) → MoneyModel")


def compose_story(state: FactoryState) -> dict:
    """Fill the PSI ValueStory; Impact qualified by the researched MoneyModel."""
    raise NotImplementedError("bind value-story composer (pains+spec+economics → ValueStory)")


def refine_story(state: FactoryState) -> dict:
    """Rewrite the statements the coherency gate flagged. Bumps refine_count['compose']."""
    rc = dict(state.refine_count)
    rc["compose"] = rc.get("compose", 0) + 1
    raise NotImplementedError("bind targeted rewrite over state.issues (then re-gate)")


def produce_artifacts(state: FactoryState) -> dict:
    """Gate-passed ValueStory → a PRIVATE + PUBLIC pair of VideoSpecs + one-pager.

    Private cut: keeps the clinic name, swaps CTA to a direct proposal.
    Public cut: strips the name from title/screen, keeps the segment CTA.
    Both must carry the INVARIANT_LINES (enforced by gate_produce)."""
    raise NotImplementedError("bind renderer (ValueStory → [private, public] VideoSpecs + one_pager)")


def escalate(state: FactoryState) -> dict:
    """Terminal: a gate could not be cleared. Surface the exact failure for a human."""
    return {"status": "escalated",
            "escalation_reason": "; ".join(state.issues) or "unspecified gate failure"}


# --------------------------------------------------------------------------- #
# Gate-evaluation nodes (write issues onto state)
# --------------------------------------------------------------------------- #
def eval_diagnosis(state: FactoryState) -> dict:
    return {"issues": gates.gate_diagnosis(state.diagnosis)}


def eval_design(state: FactoryState) -> dict:
    return {"issues": gates.gate_design(state.solution_spec, state.diagnosis)}


def eval_economics(state: FactoryState) -> dict:
    model = state.value_story.impacts[0].money_model if (
        state.value_story and state.value_story.impacts) else None
    return {"issues": gates.gate_economics(model, state.target_market)}


def eval_coherency(state: FactoryState) -> dict:
    return {"issues": gates.gate_coherency(state.value_story)}


def eval_produce(state: FactoryState) -> dict:
    return {"issues": gates.gate_produce(state.videos)}


# --------------------------------------------------------------------------- #
# Routers
# --------------------------------------------------------------------------- #
def _pass(state: FactoryState) -> bool:
    return not state.issues


def route_after_diagnosis(state: FactoryState) -> str:
    return "design_solution" if _pass(state) else "escalate"


def route_after_design(state: FactoryState) -> str:
    return "research_economics" if _pass(state) else "escalate"


def route_after_compose(state: FactoryState) -> str:
    """Coherency gate: pass → produce; fail → bounded refine → escalate."""
    if _pass(state):
        return "produce_artifacts"
    if state.refine_count.get("compose", 0) < MAX_REFINE:
        return "refine_story"
    return "escalate"


def route_after_produce(state: FactoryState) -> str:
    """Produce gate: the pair + invariant lines must be present."""
    return "done" if _pass(state) else "escalate"

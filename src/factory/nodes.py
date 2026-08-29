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
    """Reviews → grounded PainClusters, via the DIAGNOSE sub-graph (step 1).

    Loads the complaint corpus from state.source_ref and runs the sub-graph with this
    run's diagnose params (carried on the graph). Idempotent (deterministic + hashed)."""
    from .diagnose import build_diagnose_graph, load_complaints, clinic_frontdesk
    config = state.params.diagnose or clinic_frontdesk()   # per-segment pack loaded here, not in the nodes
    out = build_diagnose_graph().invoke({
        "source_ref": state.source_ref,
        "reviews": load_complaints(state.source_ref),
        "config": config,
    })
    return {"diagnosis": out["clusters"]}


def evaluate_state(state: FactoryState) -> dict:
    """Grounded CURRENT-STATE EVALUATION wired into the factory (corpus-only, € fail-closed).

    Adapts the diagnosis PainClusters to the evaluation's Pain shape, re-grounds SEVERITY in the
    star ratings of the supporting reviews (the cluster's own evidence quotes), and scores
    prevalence / recency / validity / priority. NO euro figure is produced — that's client-gated."""
    import json
    import pathlib

    from .diagnose.reviews_diagnostics import Diagnosis, Pain, filter_signal, ingest, quantify
    from .evaluate import evaluate_current_state
    from .llm import OpenAICompatLLM

    pains = [Pain(label=c.label, finding=c.finding, severity=c.severity,
                  scope=("addressable" if c.scope in ("operational", "addressable") else "out_of_scope"),
                  quotes=[e.content for e in c.evidence])
             for c in state.diagnosis]

    raw = json.loads(pathlib.Path(state.source_ref).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", raw.get("data", []))
    all_reviews = ingest(raw)
    complaints = filter_signal(all_reviews)

    grounded = quantify(pains, complaints)                       # grounds severity/intensity from ratings
    freq_by_label = {c.label: c.frequency for c in state.diagnosis}   # preserve the subgraph's full count
    grounded = [p.model_copy(update={"frequency": freq_by_label.get(p.label, p.frequency)})
                for p in grounded]

    ev = evaluate_current_state(Diagnosis(pains=grounded), state.segment, OpenAICompatLLM(),
                                reviews=complaints, review_total=len(all_reviews),
                                complaint_total=len(complaints))
    return {"current_state": ev}


def design_solution(state: FactoryState) -> dict:
    """PainClusters → GraphSpec (the emitted LangGraph), including EVERY diagnostic.

    Deterministic mapping (see factory.design.build_spec): operational cluster →
    capability node, clinical cluster → escalation node, unknown → fallback; a final
    pass guarantees no cluster is left uncovered. Codegen (later) scaffolds the repo."""
    from .design import build_spec
    return {"solution_spec": build_spec(state.diagnosis, state.segment)}


def research_economics(state: FactoryState) -> dict:
    """QUANTIFY = f(diagnosis, design, target projection).

    Uses both prior graphs (which pains exist; which the design fixes) and projects the
    pinned INDEPENDENT/EU evidence levers onto this run's TARGET parameters
    (state.params.target) — real numbers → high-confidence €; estimates → directional €.
    Levers stay independent (gate-clean); directional inputs live in assumptions."""
    from .quantify import build_money_model
    mm = build_money_model(state.diagnosis, state.solution_spec, state.params.target)
    return {"economics": mm}


def compose_story(state: FactoryState) -> dict:
    """COMPOSE = convergence of the three prior graphs into one PSI ValueStory.

    diagnosis → Problem (grounded quotes), design → Solution, economics → Impact.
    Copy/altitude come from the template on the graph (state.params.compose)."""
    from .compose import build_value_story
    return {"value_story": build_value_story(state)}


def bump_refine(state: FactoryState) -> dict:
    """Deterministic: own the refine counter so the generative rewrite CAN'T forget it.

    Splitting the increment from rewrite_story means route_after_compose always sees
    the bump, even if a future binding of rewrite_story returns only the new story.
    Without this, refine_count stays 0 and the loop runs to the recursion limit instead
    of escalating cleanly — silent until a bad story hits it in an unattended batch."""
    rc = dict(state.refine_count)
    rc["compose"] = rc.get("compose", 0) + 1
    return {"refine_count": rc}


def rewrite_story(state: FactoryState) -> dict:
    """Rewrite the statements stage-4 flagged (state.issues), then re-gate. Counter is
    owned by bump_refine, so a binding that returns only the story is still safe."""
    raise NotImplementedError("bind targeted rewrite over state.issues")


def produce_artifacts(state: FactoryState) -> dict:
    """Gate-passed ValueStory → a PRIVATE + PUBLIC pair of VideoSpecs + one-pager.

    Private cut: keeps the clinic name, swaps CTA to a direct proposal.
    Public cut: strips the name from title/screen, keeps the segment CTA.
    Both must carry the INVARIANT_LINES (enforced by gate_produce)."""
    from .produce import build_videos
    return {"videos": build_videos(state), "status": "done"}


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


def eval_compose_stage(state: FactoryState) -> dict:
    """Stage-4 gate as ONE node, so neither verdict can overwrite the other.

    `FactoryState.issues` has no reducer (last-write-wins), so two separate eval
    nodes meant eval_coherency silently clobbered eval_economics' issues — defeating
    the economics gate entirely. Here both gates run and their issues are concatenated.
    Economics is checked over EVERY impact's money model, not just impacts[0]."""
    story = state.value_story
    issues: list[str] = []
    if story and story.impacts:
        for imp in story.impacts:
            issues += gates.gate_economics(imp.money_model, state.target_market)
    else:
        issues += gates.gate_economics(None, state.target_market)
    issues += gates.gate_coherency(story)
    return {"issues": issues}


def eval_produce(state: FactoryState) -> dict:
    return {"issues": gates.gate_produce(state.videos, state.client_name)}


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
        return "bump_refine"
    return "escalate"


def route_after_produce(state: FactoryState) -> str:
    """Produce gate: the pair + invariant lines must be present."""
    return "done" if _pass(state) else "escalate"

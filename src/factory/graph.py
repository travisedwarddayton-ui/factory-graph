"""Factory metagraph wiring: five stages, each guarded by a gate that routes
pass→next, fail→refine(bounded)→escalate. Compile with a checkpointer so runs are
resumable and the factory can batch over many segments unattended.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import FactoryState


def build_factory_graph(checkpointer=None):
    g = StateGraph(FactoryState)

    # stages
    g.add_node("diagnose", nodes.diagnose)
    g.add_node("evaluate_state", nodes.evaluate_state)   # grounded current-state evaluation (corpus-only)
    g.add_node("design_solution", nodes.design_solution)
    g.add_node("research_economics", nodes.research_economics)
    g.add_node("compose_story", nodes.compose_story)
    g.add_node("bump_refine", nodes.bump_refine)        # deterministic counter
    g.add_node("rewrite_story", nodes.rewrite_story)    # generative rewrite
    g.add_node("produce_artifacts", nodes.produce_artifacts)
    g.add_node("escalate", nodes.escalate)

    # gate-evaluation nodes
    g.add_node("eval_diagnosis", nodes.eval_diagnosis)
    g.add_node("eval_design", nodes.eval_design)
    g.add_node("eval_compose_stage", nodes.eval_compose_stage)   # economics + coherency, one node
    g.add_node("eval_produce", nodes.eval_produce)

    g.add_edge(START, "diagnose")

    # 1. DIAGNOSE → gate → (current-state EVALUATION) → DESIGN
    g.add_edge("diagnose", "eval_diagnosis")
    g.add_conditional_edges("eval_diagnosis", nodes.route_after_diagnosis,
                            {"design_solution": "evaluate_state", "escalate": "escalate"})
    g.add_edge("evaluate_state", "design_solution")     # evaluation is a graph NODE, then design proceeds

    # 2. DESIGN → gate
    g.add_edge("design_solution", "eval_design")
    g.add_conditional_edges("eval_design", nodes.route_after_design,
                            {"research_economics": "research_economics", "escalate": "escalate"})

    # 3. QUANTIFY → compose
    g.add_edge("research_economics", "compose_story")

    # 4. COMPOSE → single stage-4 gate (economics+coherency) → produce | refine(bounded) | escalate
    g.add_edge("compose_story", "eval_compose_stage")
    g.add_conditional_edges("eval_compose_stage", nodes.route_after_compose, {
        "produce_artifacts": "produce_artifacts",
        "bump_refine": "bump_refine",
        "escalate": "escalate",
    })
    g.add_edge("bump_refine", "rewrite_story")     # increment, then rewrite
    g.add_edge("rewrite_story", "eval_compose_stage")   # re-gate (counter already bumped)

    # 5. PRODUCE → gate (pair + invariant lines) → done | escalate
    g.add_edge("produce_artifacts", "eval_produce")
    g.add_conditional_edges("eval_produce", nodes.route_after_produce,
                            {"done": END, "escalate": "escalate"})
    g.add_edge("escalate", END)

    return g.compile(checkpointer=checkpointer)

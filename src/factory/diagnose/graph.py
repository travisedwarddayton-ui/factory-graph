"""DIAGNOSE sub-graph wiring. Step 1 of the factory, as its own LangGraph.

  ingest → classify → aggregate → evaluate ─pass→ END
                          ▲                  └refine→ refine_residual ┘ (bounded)
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import DiagnoseState


def build_diagnose_graph(checkpointer=None):
    g = StateGraph(DiagnoseState)

    g.add_node("ingest", nodes.ingest)
    g.add_node("classify", nodes.classify)
    g.add_node("aggregate", nodes.aggregate)
    g.add_node("evaluate", nodes.evaluate)
    g.add_node("refine_residual", nodes.refine_residual)

    g.add_edge(START, "ingest")
    g.add_edge("ingest", "classify")
    g.add_edge("classify", "aggregate")
    g.add_edge("aggregate", "evaluate")
    g.add_conditional_edges("evaluate", nodes.route_after_eval,
                            {"done": END, "refine": "refine_residual"})
    g.add_edge("refine_residual", "aggregate")   # re-aggregate after refine, then re-evaluate

    return g.compile(checkpointer=checkpointer)

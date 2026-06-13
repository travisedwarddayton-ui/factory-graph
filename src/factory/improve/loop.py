"""Self-improvement loop (scorecard mode) — drives an artifact up the 3 scored axes on its
own Δ, escalates only what it can't fix. run → score → Δ → improve → re-score ↺.
Converges when no deficiencies; escalates on stall (no composite gain for `patience`) or max iters."""
from __future__ import annotations
from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph


class LoopState(TypedDict, total=False):
    artifact: Any
    iteration: int
    composites: list
    stalls: int
    log: list
    flags: list
    scorecard: Any
    residual: Any
    status: str
    blockers: Any


def build_improvement_loop(run_fn, score_fn, improve_fn, max_iters: int = 4, patience: int = 2):
    def run(s: LoopState) -> dict:
        return {"artifact": run_fn(), "iteration": 1, "composites": [], "stalls": 0, "log": []}

    def evaluate(s: LoopState) -> dict:
        sc = score_fn(s["artifact"])
        comps = s.get("composites", [])
        improved = (not comps) or sc.composite > comps[-1] + 0.5
        log = s.get("log", []) + [f"iter {s.get('iteration', 1)}: {sc.line()} | deficiencies: "
                                  + ("; ".join(sc.deficiencies) or "none")]
        return {"flags": sc.deficiencies, "scorecard": sc, "composites": comps + [sc.composite],
                "stalls": 0 if improved else s.get("stalls", 0) + 1, "log": log}

    def route(s: LoopState) -> str:
        if not s.get("flags"):
            return "converged"
        if s.get("iteration", 1) >= max_iters or s.get("stalls", 0) >= patience:
            return "escalate"
        return "improve"

    def improve(s: LoopState) -> dict:
        art, residual = improve_fn(s["artifact"])
        return {"artifact": art, "residual": residual, "iteration": s.get("iteration", 1) + 1}

    def converged(s: LoopState) -> dict:
        return {"status": "converged"}

    def escalate(s: LoopState) -> dict:
        return {"status": "escalated", "blockers": s.get("residual") or s.get("flags")}

    g = StateGraph(LoopState)
    for n, f in [("run", run), ("evaluate", evaluate), ("improve", improve),
                 ("converged", converged), ("escalate", escalate)]:
        g.add_node(n, f)
    g.add_edge(START, "run"); g.add_edge("run", "evaluate")
    g.add_conditional_edges("evaluate", route,
                            {"converged": "converged", "escalate": "escalate", "improve": "improve"})
    g.add_edge("improve", "evaluate"); g.add_edge("converged", END); g.add_edge("escalate", END)
    return g.compile()

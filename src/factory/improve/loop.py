"""Self-improvement loop (scorecard mode) — drives an artifact up the 3 scored axes on its
own Δ, escalates only what it can't fix. run → score → Δ → improve → re-score ↺.
Converges when no deficiencies; escalates on stall (no composite gain for `patience`) or max iters.

REGRESSION GUARD: the loop keeps the BEST artifact seen (fewest hard flags, then highest
composite) and emits THAT — never the last one. The local model's repairs can fix one gate
while breaking another; without this, a good iteration silently degrades into a worse one."""
from __future__ import annotations
import copy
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
    best_art: Any
    best_sc: Any
    best_key: Any


def _clone(a):
    try:
        return a.model_copy(deep=True)          # pydantic v2 (Transcript)
    except AttributeError:
        return copy.deepcopy(a)


def _key(sc):
    """Lower is better: fewest HARD flags first, then highest composite."""
    return (len(getattr(sc, "hard_flags", []) or []), -sc.composite)


def build_improvement_loop(run_fn, score_fn, improve_fn, max_iters: int = 4, patience: int = 2):
    def run(s: LoopState) -> dict:
        return {"artifact": run_fn(), "iteration": 1, "composites": [], "stalls": 0, "log": []}

    def evaluate(s: LoopState) -> dict:
        sc = score_fn(s["artifact"])
        comps = s.get("composites", [])
        improved = (not comps) or sc.composite > comps[-1] + 0.5
        log = s.get("log", []) + [f"iter {s.get('iteration', 1)}: {sc.line()} | deficiencies: "
                                  + ("; ".join(sc.deficiencies) or "none")]
        out = {"flags": sc.deficiencies, "scorecard": sc, "composites": comps + [sc.composite],
               "stalls": 0 if improved else s.get("stalls", 0) + 1, "log": log}
        k = _key(sc)                              # regression guard: retain the best artifact seen
        if s.get("best_key") is None or k < s["best_key"]:
            out.update(best_art=_clone(s["artifact"]), best_sc=sc, best_key=k)
        return out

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
        return {"status": "converged", "artifact": s.get("best_art", s["artifact"]),
                "scorecard": s.get("best_sc", s.get("scorecard"))}

    def escalate(s: LoopState) -> dict:
        # emit the BEST artifact, and report the blockers that remained on THAT best one
        best_sc = s.get("best_sc", s.get("scorecard"))
        blockers = getattr(best_sc, "hard_flags", None) or best_sc.deficiencies if best_sc else s.get("flags")
        return {"status": "escalated", "artifact": s.get("best_art", s["artifact"]),
                "scorecard": best_sc, "blockers": blockers}

    g = StateGraph(LoopState)
    for n, f in [("run", run), ("evaluate", evaluate), ("improve", improve),
                 ("converged", converged), ("escalate", escalate)]:
        g.add_node(n, f)
    g.add_edge(START, "run"); g.add_edge("run", "evaluate")
    g.add_conditional_edges("evaluate", route,
                            {"converged": "converged", "escalate": "escalate", "improve": "improve"})
    g.add_edge("improve", "evaluate"); g.add_edge("converged", END); g.add_edge("escalate", END)
    return g.compile()

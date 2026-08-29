"""UNIFIED end-to-end pipeline — ONE LangGraph from reviews → grounded, coherent transcript.

This is the single machine the project lacked: it wires the DEEP components (rich diagnose,
current-state evaluation, architecture+technical design, platform coherence, deep transcript +
improve gates) into one compiled graph, with ONE grounded economics engine and fail-closed money.

  diagnose → evaluate → design → quantify → economics → technical → platform → compose → produce

Idempotent/resumable: every node reads a cache file if present, else computes and writes it — so a
run reuses prior stages and only the changed work re-executes. Economics = the chosen grounded
engine (build_money_model via grounded_money_model); € is withheld unless real client numbers exist.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .compose import transcript as TR
from .design import architecture_design as AD
from .design import platform as PF
from .design import technical_design as TD
from .diagnose import reviews_diagnostics as D
from .evaluate import evaluate_current_state
from .improve import build_improvement_loop
from .improve.agent import make_improve_fn, make_score_fn
from .llm import OpenAICompatLLM
from .quantify import infonomics as Q
from .quantify import project as PROJ
from .state import TargetProfile

_VOCAB = ["HL7 v2 / FHIR R4 for clinical/admin interchange",
          "a message queue with idempotent consumers + dead-letter",
          "RBAC + immutable audit log; PHI encrypted (GDPR Art.9)",
          "triage acuity standards (ESI / Manchester)",
          "an append-only event log as the single source of truth"]


class PipelineState(TypedDict, total=False):
    source_ref: str
    segment: str
    client_name: str
    cache_dir: str
    reviews: Any
    review_total: int
    diagnosis: Any
    evaluation: Any
    architecture: Any
    quant: Any
    economics: Any
    technical: Any
    platform: Any
    transcript: Any
    output_path: str
    status: str
    issues: list


def _cache(s: PipelineState, name: str, cls):
    d = s.get("cache_dir")
    if not d:
        return None
    f = pathlib.Path(d) / f"{name}.json"
    return cls.model_validate_json(f.read_text()) if f.exists() else None


def _save(s: PipelineState, name: str, obj):
    d = s.get("cache_dir")
    if d:
        p = pathlib.Path(d); p.mkdir(parents=True, exist_ok=True)
        (p / f"{name}.json").write_text(obj.model_dump_json(indent=2))


def build_pipeline():
    def diagnose(s: PipelineState) -> dict:
        raw = json.loads(pathlib.Path(s["source_ref"]).read_text())
        raw = raw if isinstance(raw, list) else raw.get("reviews", raw.get("data", []))
        reviews = D.filter_signal(D.ingest(raw))
        diag = _cache(s, "diagnosis", D.Diagnosis) or D.diagnose(raw, OpenAICompatLLM(),
                                                                 min_support=3, coverage_floor=0.4)
        diag = diag.model_copy(update={"pains": D.quantify(diag.pains, reviews)})  # ground severity (idempotent)
        _save(s, "diagnosis", diag)
        return {"reviews": reviews, "review_total": len(raw), "diagnosis": diag}

    def evaluate(s: PipelineState) -> dict:
        ev = evaluate_current_state(s["diagnosis"], s["segment"], OpenAICompatLLM(),
                                    reviews=s["reviews"], review_total=s["review_total"],
                                    complaint_total=len(s["reviews"]))
        _save(s, "evaluation", ev)
        return {"evaluation": ev}

    def design(s: PipelineState) -> dict:
        arch = _cache(s, "architecture", AD.Architecture) or AD.design_qa(s["diagnosis"], OpenAICompatLLM())
        _save(s, "architecture", arch)
        return {"architecture": arch}

    def quantify(s: PipelineState) -> dict:                 # per-issue ranking layer (IVI/BVI), € fail-closed
        quant = _cache(s, "quant", Q.QuantifyModel) or Q.quantify(
            s["diagnosis"], s["reviews"], s["segment"], OpenAICompatLLM(), target=None)
        _save(s, "quant", quant)
        return {"quant": quant}

    def economics(s: PipelineState) -> dict:                # ONE grounded engine; € withheld w/o real target
        econ = PROJ.grounded_money_model(s["architecture"], TargetProfile())
        _save(s, "economics", econ)
        return {"economics": econ}

    def technical(s: PipelineState) -> dict:
        tech = _cache(s, "technical_design", TD.TechnicalDesign) or TD.design_technical(
            s["diagnosis"], s["architecture"], s["quant"], s["segment"], OpenAICompatLLM(),
            reference_vocab=_VOCAB)
        if any(not t.spoken_mechanism for t in tech.tdrs):    # one-time spokenize pass (idempotent) for legacy caches
            TD.spokenize_design(tech, OpenAICompatLLM())
            _save(s, "technical_design", tech)
        else:
            _save(s, "technical_design", tech)
        return {"technical": tech}

    def platform(s: PipelineState) -> dict:
        plat = _cache(s, "platform", PF.Platform) or PF.synthesize_platform(
            s["diagnosis"], s["architecture"], s["technical"], s["quant"], s["segment"],
            OpenAICompatLLM(), price=PF.Price(amount_eur=None))
        plat.price = PF.Price(amount_eur=None)              # fail-closed price (no fabrication)
        _save(s, "platform", plat)
        return {"platform": plat}

    def compose(s: PipelineState) -> dict:
        llm = OpenAICompatLLM()
        run_fn = lambda: TR.compose_transcript(
            s["diagnosis"], s["architecture"], s["quant"], s["segment"], llm,
            client_name=s.get("client_name", ""), review_total=s["review_total"],
            tech=s["technical"], platform=s["platform"], economics=s["economics"])
        score_fn = make_score_fn(s["diagnosis"], s["architecture"], s["quant"],
                                 s["technical"], s["platform"], s["economics"])
        improve_fn = make_improve_fn(s["diagnosis"], s["architecture"], s["quant"], llm,
                                     s["technical"], s["platform"], s["economics"])
        loop = build_improvement_loop(run_fn, score_fn, improve_fn, max_iters=4, patience=2)
        final = loop.invoke({}, {"recursion_limit": 50})
        return {"transcript": final["artifact"], "status": final.get("status", "done"),
                "issues": final.get("blockers") or []}

    def produce(s: PipelineState) -> dict:
        out = pathlib.Path(s.get("cache_dir", ".")) / "unified_transcript.md"
        out.write_text(s["transcript"].full_text)
        return {"output_path": str(out)}

    g = StateGraph(PipelineState)
    for n, f in [("diagnose", diagnose), ("evaluate", evaluate), ("design", design),
                 ("quantify", quantify), ("economics", economics), ("technical", technical),
                 ("platform", platform), ("compose", compose), ("produce", produce)]:
        g.add_node(n, f)
    order = ["diagnose", "evaluate", "design", "quantify", "economics", "technical",
             "platform", "compose", "produce"]
    g.add_edge(START, order[0])
    for a, b in zip(order, order[1:]):
        g.add_edge(a, b)
    g.add_edge(order[-1], END)
    return g.compile()

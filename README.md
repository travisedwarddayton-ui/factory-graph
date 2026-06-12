# factory-graph

**The metagraph — a LangGraph that manufactures LangGraphs.**

One run takes a *segment + its reviews* and produces a complete, sellable product:
a **solution graph spec**, an **economics-grounded PSI value story**, and a **video spec**.
`clinic-frontdesk` is the reference *output shape* of this factory, not a hand-built one-off.

**Why it exists:** to scale — produce high-quality client videos *consistently, unattended.*
Quality is enforced by **gates, not by a human reviewer**. Every run passes every gate or
**escalates with the exact failure** — never ships incoherent, ungrounded, or off-altitude
output. Idempotent + checkpointed → batchable over many segments.

## Read first
- **`ENGINEERING_PLAN.md`** — the five stages, the gates/refine/escalate control flow, the
  graph-that-emits-graphs mechanism, and the economics-research stage.

## Layout
```
src/factory/
  state.py    # FactoryState + every stage's typed artifact (PainCluster, GraphSpec,
              #   MoneyModel, ValueStory, VideoSpec)
  gates.py    # the quality bar as pure functions (grounding, coverage, citation, coherency, altitude)
  nodes.py    # the 5 stages + gate-eval nodes + routers (pass→next / fail→refine→escalate)
  graph.py    # metagraph wiring + checkpointer
```

## The five stages
1. **DIAGNOSE** reviews → grounded pains · *gate: grounding + frequency*
2. **DESIGN** pains → `GraphSpec` → codegen scaffolds the product repo · *gate: every pain covered*
3. **QUANTIFY** research real economics (web, **cited**) → `MoneyModel` · *gate: no uncited lever*
4. **COMPOSE** fill PSI `ValueStory` (impact qualified by real €) · *gate: coherency + altitude*
5. **PRODUCE** `VideoSpec` + one-pager → video-creation → Descript

## Status
Stages, gates, and control flow scaffolded and compiling. Generative bodies (diagnosis,
graph design + codegen, economics research, story compose, render) raise
`NotImplementedError` by design — the contracts and gates are the deliverable; model/web
bindings come next.

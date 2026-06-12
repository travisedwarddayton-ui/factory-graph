# Factory Graph — the metagraph that manufactures product LangGraphs

A LangGraph that **builds LangGraphs.** One run takes a *segment + its reviews* and outputs a
complete, sellable product: a **solution graph spec**, an **economics-grounded PSI value
story**, and a **video spec**. `clinic-frontdesk` is the reference *output shape* of this
factory — not a hand-built one-off.

**Purpose: scale.** Produce high-quality client videos *consistently, unattended.*

---

## Why a metagraph (the "without hand-holding" requirement)

Quality is enforced by **gates, not by a human reviewer**. Every stage is
`generate → evaluate → (refine ↺ bounded) → pass | escalate`. A run either clears every gate
or **escalates with the precise failing gate** — it never ships incoherent, ungrounded, or
off-altitude output. That property is what lets it run as a batch over many
segments/clinics without a babysitter. Idempotent per `(segment, source)` + checkpointed →
resumable.

---

## The five stages

```
segment + reviews
   │
1. DIAGNOSE ─────────────►[grounding+coverage gate]──fail──► escalate
   │ pains (evidence-backed clusters)
   ▼
2. DESIGN ───────────────►[coverage gate: every pain → a node]──fail──► escalate
   │ emits a GraphSpec  ──► codegen ──► scaffolded product repo (clinic-frontdesk shape)
   ▼
3. QUANTIFY ─────────────►[citation gate: every lever sourced]──fail──► research↺ / escalate
   │ researched real economics → MoneyModel (cited)        ← the impact-in-real-money rule
   ▼
4. COMPOSE ──────────────►[PSI gate: coherency + altitude]──fail──► refine↺ / escalate
   │ ValueStory (impact qualified by MoneyModel)
   ▼
5. PRODUCE
     VideoSpec (narration + Underlord prompt + composition) + offer one-pager
            └──► video-creation pipeline → Descript
```

---

## Stage specs (genuine decomposition — generate→evaluate, not single calls)

**1. DIAGNOSE** — reviews → grounded `PainCluster`s (label, frequency, severity, evidence
quotes). *Gate:* ≥1 cluster, each with evidence, above a frequency floor. Ungrounded pain is
dropped, not asserted.

**2. DESIGN** — pains → a **`GraphSpec`**: the nodes, gates, adapters, and state of the
*solution* LangGraph. This is the graph-that-emits-graphs core. *Gate:* every pain cluster is
addressed by ≥1 node (coverage). A **codegen** step turns the `GraphSpec` into a scaffolded
repo — the exact `state.py / nodes.py / graph.py / interfaces.py` shape of `clinic-frontdesk`.
New products are *generated*, not coded.

**3. QUANTIFY** — *the correction made first-class.* Researches the **most probable real
economics** of the impact via the web (patient lifetime value, no-show cost benchmarks,
value of a recovered booking, …). Produces a `MoneyModel`: a formula over `EconomicLever`s,
each carrying a **citation**, → an annual € value with explicit assumptions and a confidence.
*Gate:* every lever has a source — **no invented numbers** (ground-or-research-never-invent).
Uncited → re-research or escalate.

**4. COMPOSE** — fills the **PSI `ValueStory`**; the Impact is qualified by the `MoneyModel`
from stage 3 (real €, not "up to 2×"). *Gate:* `validate_coherency` — 1:1 traceability +
altitude band. Fails → bounded **refine loop** (rewrite the offending statement) → re-gate →
escalate if still failing.

**5. PRODUCE** — renders the gate-passed `ValueStory` into a `VideoSpec` (narration +
Underlord prompt + composition JSON) and the offer one-pager. Hands off to the
video-creation → Descript pipeline.

---

## The graph-that-emits-graphs mechanism

`DESIGN` outputs a **structured `GraphSpec`**, not prose. A deterministic codegen pass maps:
`NodeSpec → node stub`, `AdapterSpec → Protocol`, `state_fields → Pydantic state`. Result: a
compiling scaffold identical in shape to `clinic-frontdesk`. The bodies (model/adapter
bindings) are filled per pilot. So the factory's product output is a real, reviewable
engineering plan-as-code every time.

---

## Autonomy & ops (how it scales unattended)

- **Gates + bounded refine + escalation = the autopilot.** Pass everything or escalate the
  exact gate. No silent degradation (downgrade-never-commit).
- **Idempotent + resumable** — checkpointer keyed on `(segment, source)`; re-runs reuse
  cleared stages.
- **Batchable** — run the factory across a list of segments/clinics; each is an isolated run.
- **Per-stage metrics** — diagnosis coverage, economics confidence, refine counts,
  escalation rate. Rising escalation rate = the factory telling you where it needs a human.

---

## Output of one run

| Artifact | Consumed by |
|----------|-------------|
| `GraphSpec` (+ scaffolded product repo) | the deployable product (e.g. clinic-frontdesk) |
| `MoneyModel` (cited) | the Impact economics, defensible in the room |
| `ValueStory` (gate-passed) | single source of truth |
| `VideoSpec` + one-pager | video-creation → Descript → LinkedIn |

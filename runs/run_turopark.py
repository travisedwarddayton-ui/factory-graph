"""Reproducible dry run — pushes the corrected Turó Park state through every amended gate.

Architect-in-the-loop: the generative bodies are stubbed, so this constructs the v2
stage artifacts by hand and runs the real gate functions in sequence. All gates must
return [] for the run to be valid. `python runs/run_turopark.py`.
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.state import (  # noqa: E402
    PainCluster, Evidence, GraphSpec, NodeSpec, MoneyModel, EconomicLever,
    ValueStory, Problem, Solution, Impact, Mode, VideoSpec,
)
from factory import gates  # noqa: E402
from factory.constants import INVARIANT_LINES  # noqa: E402

INV = INVARIANT_LINES[0]

# 1. DIAGNOSE — 5 grounded clusters (from 78 negatives / 414 total)
clusters = [
    PainCluster(id="booking", label="phantom/triple-booked slots", frequency=12, severity="high",
                evidence=[Evidence(kind="review", content="booked the same time with 3 people")]),
    PainCluster(id="comms", label="messages ignored", frequency=6, severity="high",
                evidence=[Evidence(kind="review", content="they'd see my WhatsApp and never reply")]),
    PainCluster(id="reminders", label="no-shows / wait confusion", frequency=9, severity="medium",
                evidence=[Evidence(kind="review", content="waited 30 mins, never an apology")]),
    PainCluster(id="refunds", label="refund black hole", frequency=7, severity="high",
                evidence=[Evidence(kind="review", content="12 emails, the refund never came")]),
    PainCluster(id="billing", label="surprise billing", frequency=6, severity="medium",
                evidence=[Evidence(kind="review", content="EUR30 I never consented to")]),
]

# 2. DESIGN — GraphSpec covering every cluster
spec = GraphSpec(name="clinic-frontdesk", nodes=[
    NodeSpec(name="book_appointment", role="real held slots", addresses="booking", gate="booking_conflict_gate"),
    NodeSpec(name="answer_messages", role="instant multilingual reply", addresses="comms"),
    NodeSpec(name="reminders", role="confirmations + reminders", addresses="reminders"),
    NodeSpec(name="refund_status", role="instant refund status", addresses="refunds"),
    NodeSpec(name="billing_quote", role="price up front", addresses="billing"),
])

# 3. QUANTIFY — only independent, EU-fit levers; directional inputs live in assumptions
mm = MoneyModel(
    formula="per-100-inquiry funnel: 23% unanswered, recover 60%, halve a no-show share -> 62->82 shown",
    assumptions=[
        "unanswered-inquiry rate ~23% — DIRECTIONAL (US vendor data), confirm with clinic",
        "new-patient value EUR300 near-term / EUR4500 LTV — DIRECTIONAL (US benchmark), confirm with clinic",
        "inquiry volume ~25/week — clinic-specific, confirm",
        "recover 60% of missed inquiries — model assumption",
    ],
    levers=[
        EconomicLever(name="reminder effect on no-shows", value=34, unit="% relative reduction",
                      basis="reminders cut no-show share",
                      sources=["jhmhp.amegroups.org meta-analysis", "pmc.ncbi.nlm.nih.gov systematic review"],
                      independent=True, geography="EU", confidence="high"),
        EconomicLever(name="no-show baseline", value=15, unit="% of appointments",
                      basis="non-attendance baseline",
                      sources=["pmc.ncbi.nlm.nih.gov Catalan/Barcelona non-attendance study"],
                      independent=True, geography="ES", confidence="medium"),
    ],
    annual_value_eur=None,  # not asserted — directional pending real volume
    headline="+~32% onboarding (computed, not 'double'); ~EUR60k/yr near-term is DIRECTIONAL pending clinic volume",
    headline_provenance=["reminder effect on no-shows", "no-show baseline", "directional assumptions"],
    computed=True,
)

# 4. COMPOSE — PSI value story; title ("double?") traces to the computed impact
story = ValueStory(
    title="Could Turo Park double its onboarding? I read 414 reviews and ran the numbers",
    title_claims_impact="onboarding",
    problems=[Problem(id="frontdesk", segment="small/mid private clinics",
                      pain="lose patients before the first visit because the front desk is unreliable",
                      evidence=[e for c in clusters for e in c.evidence],
                      cost_of_inaction="lost first visits and the lifetime of care behind them")],
    solutions=[Solution(id="frontdesk_ai", addresses="frontdesk",
                        capability="answers every patient in seconds in their language and books real, "
                                   "held slots, with reminders that cut no-shows",
                        proof_beat="real slot reservation with locking; runs under EU health-data rules")],
    impacts=[Impact(id="onboarding", from_solution="frontdesk_ai",
                    metric="onboarding rate (inquiry -> booked -> shown)",
                    baseline="leaking at every step", target="+~32% (not double)",
                    money_model=mm, mode=Mode.can)],
)

# 5. PRODUCE — private + public pair, both carrying the invariant line
shared = ("Could a Barcelona clinic double its onboarding? 414 reviews, 81% positive... "
          "It runs under EU health-data rules, nothing leaves Europe. And anything clinical goes "
          f"straight to your team. {INV}.")
videos = [
    VideoSpec(cut="public", narration=shared + " If you run a practice, the link's below."),
    VideoSpec(cut="private", narration=shared + " This is yours, Turo Park. Here's my direct line."),
]

ledger = [
    ("DIAGNOSE", gates.gate_diagnosis(clusters)),
    ("DESIGN", gates.gate_design(spec, clusters)),
    ("QUANTIFY", gates.gate_economics(mm, "EU")),
    ("COMPOSE", gates.gate_coherency(story)),
    ("PRODUCE", gates.gate_produce(videos)),
]

print("=== Turo Park factory run — gate ledger ===")
ok = True
for stage, issues in ledger:
    print(f"  {stage:9} : {'PASS' if not issues else 'FAIL'}")
    for i in issues:
        ok = False
        print(f"             - {i}")
print("=== RESULT:", "ALL GATES PASS — render valid" if ok else "BLOCKED", "===")
sys.exit(0 if ok else 1)

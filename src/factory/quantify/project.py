"""The economic projection — diagnosis + design + target → MoneyModel.

Uses BOTH prior graphs:
  - diagnosis: which pains exist (frequencies available for weighting)
  - design:    which pains are FIXED (operational nodes) vs escalated (clinical excluded)
…then projects the independent evidence levers onto the TARGET's numbers.

The onboarding UPLIFT % is computed from rates alone, so it's always available. The €
figure needs the target's absolute volume + pricing, so it is computed only when the
target is `provided` (real clinic numbers); otherwise the € is DIRECTIONAL and the
annual value is left None — the stage's honest "escalate for the clinic's numbers".
"""

from __future__ import annotations

from ..state import GraphSpec, MoneyModel, NodeSpec, PainCluster, TargetProfile
from .evidence import base_levers


def grounded_money_model(architecture, target: TargetProfile | None = None) -> MoneyModel:
    """Adapter so the unified pipeline (which carries an Architecture, not PainClusters/GraphSpec)
    uses the SAME chosen economics engine. build_money_model's math depends only on the cited
    levers + target; clusters/spec only feed the 'fixed pains' assumption text — so we synthesize
    them from the addressable Architecture elements. target=None → fail-closed € (directional)."""
    addr = [e for e in architecture.elements if not getattr(e, "escalation", False)]
    clusters = [PainCluster(id=e.name, label=e.name, frequency=0, severity="medium",
                            evidence=[], scope="operational") for e in addr]
    spec = GraphSpec(name="unified",
                     nodes=[NodeSpec(name=e.name, role="fix", addresses=e.name) for e in addr])
    return build_money_model(clusters, spec, target or TargetProfile())


def _fixed_operational_pains(clusters: list[PainCluster], spec: GraphSpec) -> list[str]:
    escalated = {n.addresses for n in spec.nodes if n.name.startswith("escalate_")}
    return [c.id for c in clusters if c.scope == "operational" and c.id not in escalated]


def build_money_model(clusters: list[PainCluster], spec: GraphSpec,
                      target: TargetProfile) -> MoneyModel:
    fixed = _fixed_operational_pains(clusters, spec)
    levers = base_levers()
    reminder = next(l for l in levers if l.name.startswith("reminder")).value     # 0.34
    baseline = next(l for l in levers if l.name.startswith("no-show")).value       # 0.15
    t = target

    # --- onboarding uplift from RATES (volume-independent → always computable) ---
    unanswered = t.unanswered_inquiry_pct
    answered_share = 1.0 - unanswered
    recovered_share = unanswered * t.recover_pct
    new_no_show = baseline * (1.0 - reminder)
    before = answered_share * (1.0 - baseline)
    after = (answered_share + recovered_share) * (1.0 - new_no_show)
    uplift = (after - before) / before if before else 0.0

    # --- € projection from the TARGET's absolute numbers (only if real) ---
    annual = None
    if t.provided:
        inquiries = t.new_patient_inquiries_per_week * 52
        new_patients = inquiries * recovered_share * (1.0 - new_no_show)
        booked = t.appts_per_week * 52
        recovered_visits = booked * (baseline - new_no_show)
        annual = round(new_patients * t.new_patient_value_eur
                       + recovered_visits * t.visit_value_eur)

    eur = (f"~€{annual:,.0f}/yr near-term" if annual is not None
           else "€ pending the clinic's real volume & pricing (DIRECTIONAL — escalate)")
    headline = f"+{uplift:.0%} onboarding (computed from rates); {eur}"

    assumptions = [
        f"fixed pains driving upside (from DESIGN): {', '.join(fixed)}",
        f"unanswered-inquiry rate {unanswered:.0%} — DIRECTIONAL (vendor), confirm with clinic",
        f"recover {t.recover_pct:.0%} of missed inquiries — model assumption",
        f"new-patient value €{t.new_patient_value_eur:.0f} / LTV €{t.new_patient_ltv_eur:.0f} "
        f"— DIRECTIONAL until provided",
        ("target numbers PROVIDED by clinic (high confidence)" if t.provided
         else "target numbers ESTIMATED for segment — € left uncomputed on purpose"),
    ]

    return MoneyModel(
        formula="per-inquiry funnel: unanswered → recover → no-show reduced by reminder effect",
        assumptions=assumptions,
        levers=levers,                         # independent + EU only
        annual_value_eur=annual,
        uplift_pct=round(uplift, 3),
        headline=headline,
        headline_provenance=[l.name for l in levers] + ["directional target assumptions"],
        computed=True,
    )

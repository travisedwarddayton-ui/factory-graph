"""COMPOSE — converge the three prior graphs into one PSI ValueStory.

  diagnosis  → Problem  (grounded in real review quotes)
  design     → Solution (the capability, from the authored template)
  economics  → Impact   (qualified by the MoneyModel; target = the computed headline)

The copy comes from state.params.compose (the template on the graph) — that's where
altitude is controlled and where a new brand/segment swaps in, no code change.
Deterministic: same inputs + template → same story.
"""

from __future__ import annotations

from ..state import FactoryState, Impact, Mode, Problem, Solution, ValueStory


def build_value_story(state: FactoryState) -> ValueStory:
    tmpl = state.params.compose
    clinic = state.client_name or f"a {state.segment} clinic"

    # PROBLEM — grounded in the operational clusters' real quotes (most frequent first)
    operational = sorted((c for c in state.diagnosis if c.scope == "operational"),
                         key=lambda c: -c.frequency)
    evidence = [c.evidence[0] for c in operational if c.evidence][:3]
    problem = Problem(id="frontdesk", segment=state.segment, pain=tmpl.pain,
                      evidence=evidence, cost_of_inaction=tmpl.cost_of_inaction)

    # SOLUTION — authored capability + one proof beat (altitude lives in the template)
    solution = Solution(id="frontdesk_ai", addresses="frontdesk",
                        capability=tmpl.capability, proof_beat=tmpl.proof_beat)

    # IMPACT — qualified by the researched MoneyModel; target = its computed headline
    impact = Impact(id="onboarding", from_solution="frontdesk_ai",
                    metric=tmpl.impact_metric, baseline=tmpl.impact_baseline,
                    target=(state.economics.headline if state.economics else "uncomputed"),
                    money_model=state.economics, mode=Mode.can)

    return ValueStory(
        title=tmpl.title.format(clinic=clinic),
        title_claims_impact=tmpl.title_claims_impact,
        problems=[problem], solutions=[solution], impacts=[impact],
    )

"""PRODUCE — render the gate-passed ValueStory into a private+public VideoSpec pair.

Narration beats come from the template on the graph (state.params.produce); the
{invariant} placeholder is forced to the brand invariant line so both cuts carry it.
Shared body, two endings: private (named + direct CTA) and public (anonymized + segment
CTA). Deterministic → idempotent.
"""

from __future__ import annotations

from ..constants import INVARIANT_LINES
from ..state import FactoryState, VideoSpec


def build_videos(state: FactoryState) -> list[VideoSpec]:
    t = state.params.produce
    s = state.value_story
    named = state.client_name or t.anonymized_clinic
    anon = t.anonymized_clinic                       # public NEVER names the target
    quotes = "; ".join(f"“{e.content.rstrip('… ')}”" for e in s.problems[0].evidence[:3])
    capability = s.solutions[0].capability
    headline = s.impacts[0].target
    inv = INVARIANT_LINES[0]

    def body(clinic: str) -> str:
        return " ".join([
            t.cold_open.format(clinic=clinic),
            t.problem.format(quotes=quotes),
            t.solution.format(capability=capability, invariant=inv),
            t.impact.format(headline=headline),
        ])

    private = VideoSpec(cut="private", narration=body(named) + " " + t.cta_private.format(clinic=named),
                        composition={"aspect": "4:5", "name": f"{named}-private"})
    public = VideoSpec(cut="public", narration=body(anon) + " " + t.cta_public,
                       composition={"aspect": "4:5", "name": f"{state.segment}-public"})
    return [private, public]

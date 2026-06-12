"""PRODUCE — render the gate-passed ValueStory into a private+public VideoSpec pair.

The EDUCATION segment is the graph-as-storyboard: it JOINS diagnosis × design, walking
the top-N pains (by frequency, depth = a graph parameter) as teach beats — each pain's
real quote tied to the node that fixes it and the mechanism. That's education + proof +
competence, derived from the two prior graphs (not authored per run). Scene direction
(which node highlights per beat) is emitted in composition for stage-deck.

Deterministic → idempotent. Narration carries the invariant line and stays at altitude
(gate_produce scans it).
"""

from __future__ import annotations

from ..constants import INVARIANT_LINES
from ..state import FactoryState, VideoSpec


def _clean(quote: str) -> str:
    return quote.rstrip("… ").strip()


def _education(state: FactoryState):
    """Top-N fixed operational pains → (teach beat text, scene). Uses diagnosis × design."""
    t = state.params.produce
    spec = state.solution_spec
    fix_node = {n.addresses: n for n in spec.nodes
                if n.addresses and not n.name.startswith("escalate_")}
    pains = sorted((c for c in state.diagnosis
                    if c.scope == "operational" and c.id in fix_node),
                   key=lambda c: -c.frequency)[:t.education_depth]
    beats, scenes = [], []
    for c in pains:
        quote = _clean(c.evidence[0].content) if c.evidence else c.label
        tmpl = t.education_beats.get(c.id, t.education_fallback)
        beats.append(tmpl.format(quote=f"“{quote}”"))
        scenes.append({"pain": c.id, "node": fix_node[c.id].name})
    return beats, scenes


def build_videos(state: FactoryState) -> list[VideoSpec]:
    t = state.params.produce
    s = state.value_story
    named = state.client_name or t.anonymized_clinic
    anon = t.anonymized_clinic
    headline = s.impacts[0].target
    inv = INVARIANT_LINES[0]
    edu_beats, scenes = _education(state)
    education = " ".join([t.education_intro, *edu_beats])

    def body(clinic: str) -> str:
        return " ".join([
            t.cold_open.format(clinic=clinic),
            t.problem,
            education,
            t.closing.format(invariant=inv),
            t.impact.format(headline=headline),
        ])

    comp = {"aspect": "4:5", "education_scenes": scenes}   # drives stage-deck node highlights
    private = VideoSpec(cut="private", narration=body(named) + " " + t.cta_private.format(clinic=named),
                        composition={**comp, "name": f"{named}-private"})
    public = VideoSpec(cut="public", narration=body(anon) + " " + t.cta_public,
                       composition={**comp, "name": f"{state.segment}-public"})
    return [private, public]

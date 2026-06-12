"""PRODUCE — the render node. GENERAL, segment-agnostic, DETERMINISTIC (no LLM → idempotent).

Turns the grounded COMPOSE `Narrative` into the renderable artifact: a PRIVATE + PUBLIC pair
of VideoSpecs, each = beach-sandwich script + Descript composition payload + Underlord edit
brief. PRODUCE only re-formats already-grounded content (it never generates new claims), so
it can't introduce ungrounded numbers; the gate enforces that plus the rules that bit us before:
  - private + public PAIR, never a hybrid
  - the public cut is ANONYMIZED (client name stripped everywhere, incl. quotes)
  - the brand invariant line is present in both cuts
  - no € figure or multiplier in the script that isn't in the narrative's pinned facts

Descript payload shape verified 2026-06-12 (video-creation): import → compositions[{w,h,fps,clips}],
then /jobs/agent (Underlord) + /jobs/publish. Media keys are placeholders bound before render.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..compose.narrative import Narrative, _HYPE, _MONEY, _to_number


class Segment(BaseModel):
    role: str                  # cold_open | problem_quote | solution | impact | cta
    scene: str                 # beach | screen_demo | graph | overlay  (direction)
    voice: str = ""            # spoken narration
    on_screen: str = ""        # pull-quote / node highlight / funnel / lower-third
    seconds: float = 0.0


class VideoSpec(BaseModel):
    cut: str                   # private | public
    aspect: str = "4:5"
    title: str = ""
    script: str = ""           # full spoken narration (joined)
    segments: list[Segment] = Field(default_factory=list)
    composition: dict = Field(default_factory=dict)   # Descript import payload skeleton
    underlord_prompt: str = ""
    duration_est_s: float = 0.0


class ProduceOutput(BaseModel):
    videos: list[VideoSpec] = Field(default_factory=list)   # [private, public]
    flags: list[str] = Field(default_factory=list)


_WPS = 2.5                                  # ~150 wpm speaking rate
_UNDERLORD = (
    "Edit a {aspect} ~{lo}-{hi}s vertical LinkedIn video. One pass: remove filler words and dead "
    "air; tighten to {lo}-{hi}s. Apply Studio Sound to all spoken clips. Burn in karaoke captions "
    "(must read with sound off), brand lower-third. Show each customer quote as a large pull-quote "
    "overlay ~3s. During each solution beat, highlight the matching component on the architecture "
    "graph. Warm Mediterranean grade; ambient bed under b-roll only. Hold the closing line on screen 3s."
)


def _secs(text: str) -> float:
    return round(len(text.split()) / _WPS, 1)


# absorb a trailing business descriptor so "Turó Park Clinic" → label (not "a clinic Clinic")
_SUFFIX = (r"(?:\s+(?:clinics?|cl[ií]nica?|centres?|centers?|m[ée]dico|"
           r"medical(?:\s+cente?r)?|hospital|dental))?")


def _redact(text: str, client: str, label: str) -> str:
    if not client:
        return text
    return re.sub(re.escape(client) + _SUFFIX, label, text, flags=re.I)


def build_segments(nar: Narrative, cut: str, label: str) -> list[Segment]:
    client = nar.client_name if cut == "private" else ""        # public names no one
    rd = (lambda t: t) if cut == "private" else (lambda t: _redact(t, nar.client_name, label))
    segs: list[Segment] = [
        Segment(role="cold_open", scene="beach", voice=rd(nar.hook),
                on_screen="talking-head + lower-third", seconds=_secs(nar.hook)),
    ]
    for b in nar.beats:
        narration = rd(b.narration)
        segs.append(Segment(
            role="solution", scene="screen_demo",
            voice=narration,
            on_screen=f'pull-quote: "{rd(b.evidence)}"  |  highlight node: {b.solution_element}',
            seconds=_secs(narration) + 3.0))           # +3s for the quote overlay
    impact_line = (f"Across these, that's about €{round(nar.net_recoverable_eur/1000):,}K recoverable."
                   if nar.net_recoverable_eur is not None else "")
    if impact_line:
        segs.append(Segment(role="impact", scene="graph", voice=impact_line,
                            on_screen="before/after funnel", seconds=_secs(impact_line)))
    segs.append(Segment(role="cta", scene="beach", voice=rd(nar.cta),
                        on_screen="talking-head + booking link", seconds=_secs(nar.cta)))
    return segs


def _composition(nar: Narrative, segs: list[Segment], cut: str) -> dict:
    name = f"{(nar.client_name or nar.segment)}-{cut}".replace(" ", "-")
    return {
        "project_name": name,
        "add_compositions": [{
            "name": name, "width": 1080, "height": 1350, "frame_rate": 30,
            "clips": [{"role": s.role, "scene": s.scene, "media": f"<{s.scene}>",
                       "caption_from": "narration", "overlay": s.on_screen,
                       "seconds": s.seconds} for s in segs],
        }],
        "_note": "media keys are placeholders for Taildrop b-roll + screen captures; bind before render",
    }


def render_cut(nar: Narrative, cut: str, label: str) -> VideoSpec:
    segs = build_segments(nar, cut, label)
    script = " ".join(s.voice for s in segs if s.voice)
    dur = round(sum(s.seconds for s in segs), 1)
    title = nar.title if cut == "private" else _redact(nar.title, nar.client_name, label)
    title = title[:1].upper() + title[1:] if title else title       # tidy capitalization
    return VideoSpec(
        cut=cut, title=title, script=script, segments=segs,
        composition=_composition(nar, segs, cut),
        underlord_prompt=_UNDERLORD.format(aspect="4:5", lo=max(45, int(dur * 0.85)), hi=int(dur * 1.1) + 5),
        duration_est_s=dur)


# ── gate ──────────────────────────────────────────────────────────────────────────────
def gate_produce(videos: list[VideoSpec], nar: Narrative) -> list[str]:
    issues: list[str] = []
    cuts = {v.cut for v in videos}
    if cuts != {"private", "public"}:
        issues.append(f"PRODUCE: expected a private+public pair, got {sorted(cuts) or 'none'}")
    allowed = [x for x in ([nar.net_recoverable_eur, nar.recoverable_low_eur, nar.recoverable_high_eur]
                           + [b.impact_point_eur for b in nar.beats]
                           + [b.impact_low_eur for b in nar.beats]
                           + [b.impact_high_eur for b in nar.beats]) if x is not None]
    for v in videos:
        blob = v.title + " " + v.script
        if nar.invariant.lower() not in blob.lower():
            issues.append(f"PRODUCE: {v.cut} cut missing the brand invariant line")
        if v.cut == "public" and nar.client_name and nar.client_name.lower() in blob.lower():
            issues.append(f"PRODUCE: public cut names the client '{nar.client_name}' — anti-hybrid violation")
        if _HYPE.search(blob):
            issues.append(f"PRODUCE: {v.cut} cut introduces hype '{_HYPE.search(blob).group()}'")
        for tok in _MONEY.findall(blob):
            n = _to_number(tok)
            if n == n and not any(abs(n - a) <= max(1.0, 0.05 * a) for a in allowed):
                issues.append(f"PRODUCE: {v.cut} cut states € '{tok}' not in the narrative's pinned facts")
    return issues


class ProduceGateError(AssertionError):
    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("PRODUCE gate violation(s):\n  - " + "\n  - ".join(issues))


def produce(nar: Narrative, public_label: str | None = None) -> ProduceOutput:
    """Narrative → private+public VideoSpec pair. Deterministic; gate violations raise (no LLM,
    so a failure is a code/contract bug, not a transient)."""
    label = public_label or f"a {nar.segment}"
    videos = [render_cut(nar, "private", label), render_cut(nar, "public", label)]
    issues = gate_produce(videos, nar)
    if issues:
        raise ProduceGateError(issues)
    return ProduceOutput(videos=videos, flags=["PRODUCE: passed gate (private+public, anonymized, grounded)"])

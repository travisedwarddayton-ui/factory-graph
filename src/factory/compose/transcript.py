"""COMPOSE (long-form) — full 8–15 min case-study video TRANSCRIPT. GENERAL, grounded.

The short beach-sandwich (`narrative.py`) cherry-picks the top 3 pains as one-liners — it
discards most of DIAGNOSE/DESIGN's substance. This composer USES that substance: it walks
EVERY addressable pain in depth (finding + verbatim quotes + frequency + the concrete
component that fixes it + its EVI), then method / economics / honest-limits / close.

Same grounding discipline as the short: facts are PINNED from source per section; the LLM
writes only that section's prose and may not introduce a € figure or multiplier that isn't
pinned. Per-section calls (not one big call) → no truncation, tight per-section grounding.
Target ~1,200–2,200 spoken words (≈ 8–15 min at ~150 wpm).
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, _norm, _parse_json
from ..design.architecture_design import Architecture
from ..quantify.infonomics import QuantifyModel
from .narrative import _HYPE, _MONEY, _to_number      # reuse the prose guards


class Section(BaseModel):
    id: str
    heading: str
    role: str                       # cold_open | method | case | economics | limits | close
    on_screen: str = ""
    target_words: int = 130
    pinned: dict = Field(default_factory=dict)   # facts the prose must stay within
    voice: str = ""                 # LLM-written narration


class Transcript(BaseModel):
    segment: str = ""
    client_name: str = ""
    sections: list[Section] = Field(default_factory=list)
    word_count: int = 0
    minutes_est: float = 0.0
    invariant: str = "the AI knows exactly where its job ends and the human's begins"
    flags: list[str] = Field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(f"## {s.heading}\n{s.voice}" for s in self.sections if s.voice)


_WPM = 150
_SYS = (
    "You are writing ONE section of a long-form (8–15 min) case-study video transcript for an "
    "AI/data consultant — substantive, conversational, teaching while proving. You get the section "
    "heading, role, a word target, and PINNED FACTS. Write spoken narration for THIS section only, "
    "about the target length. HARD RULES:\n"
    "1. This is a PROPOSAL, not a delivered project. Use conditional/future voice — 'here's what I'd "
    "build and what it COULD recover.' NEVER claim results that already happened: no 'we reduced', "
    "'the clinic used this', 'we closed the project', 'we tested', 'already demonstrated', "
    "'delivered a benefit'. Nothing has been deployed.\n"
    "2. Do NOT invent quotes. The ONLY quotes you may use are the customer quotes in the pinned "
    "facts, verbatim. Never attribute a quote to a clinician, client, or staff member.\n"
    "3. Do NOT state any statistic, count, duration, rate, or money figure that is not in the pinned "
    "facts. No '%', no multipliers ('double'). Frequencies are TOTALS across all reviews — never "
    "express them as 'per month/week/day' rates.\n"
    "4. If the fix is the same component named in an earlier problem, say so briefly — do not repeat "
    "its full mechanism. Describe HOW the system works qualitatively; do NOT invent specific "
    "thresholds or parameter values (no '80%', no '12 hours') — say 'above a configured threshold'.\n"
    "5. The brand sign-off line, if given, is the CONSULTANT'S own line — never attribute it to the "
    "client as a quote.\n"
    "6. Do NOT open with 'Here\u2019s what I\u2019d build' and never start consecutive sections with the "
    "same words \u2014 vary every opening and LEAD FROM THE PROBLEM before proposing the fix.\n"
    "Output ONLY the spoken narration prose — plain text, no JSON, no heading, no stage directions."
)


def _plan(diag: Diagnosis, arch: Architecture, quant: QuantifyModel,
          segment: str, client: str, review_total: int) -> list[Section]:
    fix_by_pain: dict[str, str] = {}
    for e in arch.elements:
        if not e.escalation:
            for lbl in e.addresses:
                fix_by_pain.setdefault(lbl, f"{e.name}: {e.responsibility}")
    evi_by_pain = {i.pain_label: i for i in quant.issues}
    quote_by_pain = {p.label: p.quotes for p in diag.pains}
    addressable = [p for p in diag.pains if p.scope == "addressable"]
    _top = max(addressable, key=lambda p: p.frequency, default=None)
    top_quotes = [q for q in (quote_by_pain.get(_top.label) or []) if not _ALLEGATION.search(q)][:2] if _top else []

    secs: list[Section] = [
        Section(id="cold_open", heading="Cold open", role="cold_open", target_words=70,
                on_screen="talking-head, location b-roll",
                pinned={"client": client or f"a {segment}", "segment": segment,
                        "review_total": review_total,
                        "net_recoverable_eur": quant.net_recoverable_evi_eur}),
        Section(id="method", heading="Who this is, and the shape of the problem", role="method",
                target_words=160, on_screen="screen: the customer + issue-category map",
                pinned={"review_total": review_total, "customer_type": segment,
                        "issue_categories": [p.label for p in addressable],
                        "instruction": ("Identify the customer TYPE and scale, then LABEL the main "
                                        "categories of issues found. Do NOT propose fixes here."),
                        "quotes": top_quotes}),
    ]
    addressable.sort(key=lambda p: -(evi_by_pain.get(p.label).evi_point_eur or 0
                                     if evi_by_pain.get(p.label) else p.frequency))
    for n, p in enumerate(addressable, 1):
        iv = evi_by_pain.get(p.label)
        secs.append(Section(
            id=f"case_{n}", heading=f"Problem {n}: {p.label}", role="case", target_words=150,
            on_screen=f"pull-quotes + highlight component",
            pinned={
                "problem": p.finding, "frequency": p.frequency,
                "quotes": [q for q in (quote_by_pain.get(p.label) or []) if not _ALLEGATION.search(q)][:2],
                "fix": fix_by_pain.get(p.label, ""),
                "evi_point_eur": iv.evi_point_eur if iv else None,
                "evi_low_eur": iv.evi_low_eur if iv else None,
                "evi_high_eur": iv.evi_high_eur if iv else None,
            }))
    secs.append(Section(id="economics", heading="What it's worth (the honest number)", role="economics",
                        target_words=170, on_screen="before/after funnel + EVI breakdown",
                        pinned={"net_recoverable_eur": quant.net_recoverable_evi_eur,
                                "recoverable_low_eur": quant.recoverable_evi_low_eur,
                                "recoverable_high_eur": quant.recoverable_evi_high_eur,
                                "method": ("One recoverable pool split across the problems so the "
                                           "per-problem figures SUM to this net headline. Assumes ~5%/yr of "
                                           "patients lost to these issues, ~half recoverable; an estimate to "
                                           "refine with the clinic's real churn and pricing. State the headline "
                                           "and that the parts sum to it.")}))
    escalated = [i.pain_label for i in quant.issues if i.scope == "out_of_scope"]
    secs.append(Section(id="limits", heading="What this does NOT do", role="limits", target_words=130,
                        on_screen="talking-head",
                        pinned={"escalated": escalated,
                                "boundary": "clinical/medical-quality issues are routed to humans, "
                                            "never handled by the AI"}))
    secs.append(Section(id="close", heading="Close", role="close", target_words=80,
                        on_screen="talking-head + booking link",
                        pinned={"client": client or f"a {segment}",
                                "net_recoverable_eur": quant.net_recoverable_evi_eur,
                                "invariant": "the AI knows exactly where its job ends and the human's begins"}))
    return secs


def _write(sec: Section, llm: LLMClient) -> str:
    import json as _json
    user = (f"Heading: {sec.heading}\nRole: {sec.role}\nTarget words: ~{sec.target_words}\n"
            f"PINNED FACTS:\n{_json.dumps(sec.pinned, ensure_ascii=False)}")
    text = llm.complete(_SYS, user).strip()          # plain prose (quotes inside would break JSON)
    if text.startswith("```"):                        # strip a stray code fence if present
        text = text.strip("`")
        text = text[text.find("\n") + 1:] if "\n" in text else text
    if text.startswith("## "):                        # drop an echoed heading line
        text = text.split("\n", 1)[1].strip() if "\n" in text else ""
    return text.strip()


def _allowed_eur(quant: QuantifyModel) -> list[float]:
    out = [x for x in [quant.net_recoverable_evi_eur, quant.recoverable_evi_low_eur,
                       quant.recoverable_evi_high_eur] if x is not None]
    for i in quant.issues:
        out += [v for v in (i.evi_point_eur, i.evi_low_eur, i.evi_high_eur) if v is not None]
    return out


# delivered/DID framing (must be CAN/proposal); invented rate; ungrounded digit+unit stat; quoted span
_DELIVERED = re.compile(
    r"\b(we\s+(closed|delivered|deployed|implemented|achieved|reduced|saved|cut|tested|ran|built it)"
    r"|the\s+clinic\s+(used|reduced|saved|now\s+\w+s)|already\s+(demonstrated|delivered|achieved|reduced|improved)"
    r"|delivered\s+a\s+(net\s+)?benefit|the\s+intervention\s+(delivered|reduced|improved)"
    r"|has\s+(demonstrated|delivered)|the\s+result\s+was\s+a|in\s+production)\b", re.I)
_RATE = re.compile(r"\b(times|incidents|complaints|reviews|patients|cases|people)\s+(a|per|each|every)\s+(day|week|month|year)\b", re.I)
_STAT = re.compile(r"\b(\d[\d,.]*)\s*(minutes?|mins?|hours?|hrs?|days?|weeks?|months?|patients?|"
                   r"interactions?|times?|cases?|incidents?|complaints?)\b", re.I)
_ALLEGATION = re.compile(r"\b(an[a]?esthesia|malpractice|negligen\w*|misdiagnos\w*|lawsuit|sued|assault|"
                         r"without (their |any )?(awareness|consent|knowledge|approval)|killed|died|death|"
                         r"life-threatening|wrongful)\b", re.I)
_QUOTE = re.compile(r"[\"“”]([^\"“”]{8,})[\"“”]")


def _allowed_eur(quant: QuantifyModel) -> list[float]:
    out = [x for x in [quant.net_recoverable_evi_eur, quant.recoverable_evi_low_eur,
                       quant.recoverable_evi_high_eur] if x is not None]
    for i in quant.issues:
        out += [v for v in (i.evi_point_eur, i.evi_low_eur, i.evi_high_eur) if v is not None]
    return out


def _allowed_nums(sec: "Section") -> set[int]:
    """Numbers the section may state: its pinned numeric facts + any digits inside its pinned quotes."""
    nums: set[int] = set()
    for v in sec.pinned.values():
        if isinstance(v, (int, float)):
            nums.add(int(v))
        elif isinstance(v, list):
            for q in v:
                nums.update(int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", str(q)))
        elif isinstance(v, str):
            nums.update(int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", v))
    return nums


def _quote_ok(span: str, pinned_quotes: list[str]) -> bool:
    s = _norm(span)
    return any(s in _norm(q) or _norm(q) in s for q in pinned_quotes if isinstance(q, str))


def _section_issues(sec: "Section", text: str, allowed_eur: list[float]) -> list[str]:
    iss: list[str] = []
    if _HYPE.search(text):
        iss.append(f"hype/multiplier '{_HYPE.search(text).group()}'")
    if _DELIVERED.search(text):
        iss.append(f"delivered/DID framing '{_DELIVERED.search(text).group().strip()}' (must be CAN/proposal)")
    if _RATE.search(text):
        iss.append(f"invented rate '{_RATE.search(text).group()}' (frequencies are corpus totals)")
    for tok in _MONEY.findall(text):
        n = _to_number(tok)
        if n == n and not any(abs(n - a) <= max(1.0, 0.05 * a) for a in allowed_eur):
            iss.append(f"ungrounded € '{tok}'")
    pinned_q = sec.pinned.get("quotes", []) if isinstance(sec.pinned.get("quotes"), list) else []
    if _ALLEGATION.search(text):
        iss.append(f"legal-risk: serious allegation ('{_ALLEGATION.search(text).group()}') — not for a marketing asset")
    for m in _QUOTE.finditer(text):
        if not _quote_ok(m.group(1), pinned_q):
            iss.append(f"invented/ungrounded quote \"{m.group(1)[:40]}…\"")
    allowed_n = _allowed_nums(sec)
    for m in _STAT.finditer(text):
        try:
            n = int(float(m.group(1).replace(",", "")))
        except ValueError:
            continue
        if n not in allowed_n:
            iss.append(f"ungrounded stat '{m.group(0).strip()}'")
    return iss


def compose_transcript(diag: Diagnosis, arch: Architecture, quant: QuantifyModel,
                       segment: str, llm: LLMClient, client_name: str = "",
                       review_total: int = 0, max_retries: int = 2) -> Transcript:
    allowed = _allowed_eur(quant)
    secs = _plan(diag, arch, quant, segment, client_name, review_total)
    flags: list[str] = []
    for s in secs:
        for attempt in range(max_retries + 1):
            s.voice = _write(s, llm)
            bad = _section_issues(s, s.voice, allowed)
            if not bad:
                break
            if attempt == max_retries:
                flags.append(f"section '{s.id}' shipped with prose issues after retries: {bad}")
    wc = sum(len(s.voice.split()) for s in secs)
    t = Transcript(segment=segment, client_name=client_name, sections=secs,
                   word_count=wc, minutes_est=round(wc / _WPM, 1), flags=flags)
    _deap = lambda s: s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()
    if _deap(t.invariant) not in _deap(t.full_text):         # brand constant must appear (apostrophe-agnostic)
        t.flags.append("invariant line missing from transcript")
    return t

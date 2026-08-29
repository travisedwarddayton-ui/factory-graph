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
    "its full mechanism. Do NOT invent customer statistics. BUT when the pinned facts include a "
    "'mechanism', 'metric' or 'safeguard', you SHOULD explain that concrete mechanism in plain spoken "
    "language and may state the pinned 'metric' verbatim (it is a design parameter, not a customer "
    "stat) and name the 'safeguard' (what fails and how it recovers). Do not invent OTHER numbers or "
    "thresholds beyond the pinned metric — for those say 'above a configured threshold'. Keep it "
    "speakable: NO product names (Kafka/Redis/SQL/FHIR), NO protocol or standard codes (HL7, FHIR, "
    "SNOMED, ORU^R01, ICD-10), NO code identifiers or back-ticked names (EventLog, TrainingModule), "
    "NO version numbers (v2.5.1, R4) — say what it DOES in plain words, never what it's built on.\n"
    "5. The brand sign-off line, if given, is the CONSULTANT'S own line — never attribute it to the "
    "client as a quote.\n"
    "6. Do NOT open with 'Here\u2019s what I\u2019d build' and never start consecutive sections with the "
    "same words \u2014 vary every opening and LEAD FROM THE PROBLEM before proposing the fix.\n"
    "7. PRODUCT COHERENCE: if the pinned facts include a 'platform' name, this is ONE product. Refer to "
    "it BY NAME. Each capability is part of that one platform — never describe it as a standalone "
    "tool or give it its own price. The ONLY price is the single pinned 'price' in the economics section.\n"
    "Output ONLY the spoken narration prose — plain text, no JSON, no heading, no stage directions."
)


def _plan(diag: Diagnosis, arch: Architecture, quant: QuantifyModel,
          segment: str, client: str, review_total: int, tech=None, platform=None,
          economics=None) -> list[Section]:
    fix_by_pain: dict[str, str] = {}
    for e in arch.elements:
        if not e.escalation:
            for lbl in e.addresses:
                fix_by_pain.setdefault(lbl, f"{e.name}: {e.responsibility}")
    # depth layer: map each painpoint label → its TDR's speakable mechanism/metric/safeguard
    depth_by_pain: dict[str, dict] = {}
    if tech is not None:
        from ..design.technical_design import speakable
        for tdr in tech.tdrs:
            sp = speakable(tdr)
            for lbl in tdr.painpoints:
                depth_by_pain.setdefault(lbl, sp)
    # platform layer: map each painpoint label → the MODULE of the ONE platform that owns it
    module_by_pain: dict[str, object] = {}
    pname = platform.name if platform else ""
    if platform is not None:
        for m in platform.modules:
            for lbl in m.pains:
                module_by_pain.setdefault(lbl, m)
    evi_by_pain = {i.pain_label: i for i in quant.issues}
    quote_by_pain = {p.label: p.quotes for p in diag.pains}
    addressable = [p for p in diag.pains if p.scope == "addressable"]
    _top = max(addressable, key=lambda p: p.frequency, default=None)
    top_quotes = [q for q in (quote_by_pain.get(_top.label) or []) if not _ALLEGATION.search(q)][:2] if _top else []

    secs: list[Section] = [
        Section(id="cold_open", heading="Cold open", role="cold_open", target_words=75,
                on_screen="talking-head, location b-roll",
                pinned={"client": client or f"a {segment}", "segment": segment,
                        "review_total": review_total, "platform": pname,
                        "net_recoverable_eur": quant.net_recoverable_evi_eur,
                        "instruction": ("Hook with the stakes, then name that there is ONE platform "
                                        f"('{pname}') that addresses what the reviews reveal." if pname
                                        else "Hook with the stakes.")}),
        Section(id="method", heading="Who this is, and the shape of the problem", role="method",
                target_words=160, on_screen="screen: the customer + issue-category map",
                pinned={"review_total": review_total, "customer_type": segment,
                        "issue_categories": [p.label for p in addressable],
                        "instruction": ("Identify the customer TYPE and scale, then LABEL the main "
                                        "categories of issues found. Do NOT propose fixes here."),
                        "quotes": top_quotes}),
    ]
    if platform is not None:                              # the PRODUCT reveal — one platform, one spine
        secs.append(Section(
            id="platform_intro", heading=f"The platform: {pname}", role="platform_intro",
            target_words=150, on_screen="screen: platform architecture — the shared spine + modules",
            pinned={"platform": pname, "positioning": platform.positioning,
                    "substrate": platform.substrate,
                    "modules": [m.name for m in platform.modules],
                    "instruction": (f"Introduce ONE product, {pname}, by name. State its positioning in a "
                                    "sentence. Then explain the SHARED SPINE — walk the substrate services "
                                    "that EVERY part runs on — so it is unmistakably one platform, not "
                                    "separate tools. Name the modules as capabilities OF this one platform. "
                                    "No economics, no price here.")}))
    addressable.sort(key=lambda p: -(evi_by_pain.get(p.label).evi_point_eur or 0
                                     if evi_by_pain.get(p.label) else p.frequency))
    for n, p in enumerate(addressable, 1):
        iv = evi_by_pain.get(p.label)
        dp = depth_by_pain.get(p.label, {})
        mod = module_by_pain.get(p.label)
        if platform is not None and mod is not None:     # capability OF the one platform
            heading = f"Capability {n}: {getattr(mod, 'name', '')}"
            instruction = (
                f"This is ONE capability of {pname} — not a separate product. Lead from the customer "
                "problem and include ONE of the pinned 'quotes' WORD-FOR-WORD in quotation marks, then "
                f"show how {pname} handles it. CONNECT it to the platform: say it rides on the shared "
                "services in 'shared_services', and that the SAME spine powers the sibling capabilities in "
                "'shares_with'. Explain the concrete mechanism plainly. Do NOT state a separate price — "
                "value only.")
            extra = {"platform": pname, "module": getattr(mod, "name", ""),
                     "capability": getattr(mod, "capability", ""),
                     "shared_services": list(getattr(mod, "uses", [])),
                     "shares_with": list(getattr(mod, "shares_with", []))}
        else:
            heading = f"Problem {n}: {p.label}"
            instruction = ""
            extra = {"fix": fix_by_pain.get(p.label, "")}
        secs.append(Section(
            id=f"case_{n}", heading=heading, role="case", target_words=130,
            on_screen="pull-quotes + highlight the capability on the platform diagram",
            pinned={
                "problem": p.finding, "frequency": p.frequency,
                "quotes": [q for q in (quote_by_pain.get(p.label) or []) if not _ALLEGATION.search(q)][:2],
                "mechanism": dp.get("mechanism", ""),     # plain-spoken concrete mechanism (from TDR)
                "metric": dp.get("metric", ""),           # ONE pinned design parameter (number+unit)
                "safeguard": dp.get("safeguard", ""),     # ONE failure→recovery
                "evi_point_eur": iv.evi_point_eur if iv else None,
                "evi_low_eur": iv.evi_low_eur if iv else None,
                "evi_high_eur": iv.evi_high_eur if iv else None,
                **({"instruction": instruction} if instruction else {}),
                **extra,
            }))
    # ECONOMICS — GROUNDED + FAIL-CLOSED. Onboarding uplift from CITED levers (always computable);
    # the € figure is withheld unless the clinic's real volume/pricing is provided (never fabricated).
    uplift = getattr(economics, "uplift_pct", None) if economics is not None else None
    annual = getattr(economics, "annual_value_eur", None) if economics is not None else None
    uplift_str = f"{round(uplift * 100)}%" if isinstance(uplift, (int, float)) else None
    levers = [{"name": l.name, "value": l.value, "unit": l.unit, "sources": l.sources}
              for l in getattr(economics, "levers", [])] if economics is not None else []
    secs.append(Section(
        id="economics", heading="What it's worth (honestly)", role="economics",
        target_words=150, on_screen="before/after onboarding funnel + cited levers",
        pinned={"uplift_pct": uplift, "uplift": uplift_str, "annual_value_eur": annual, "levers": levers,
                "eur_status": ("a directional € figure" if annual is None else None),
                "instruction": (
                    f"State the GROUNDED uplift EXACTLY as '{uplift_str}' (say it verbatim) — NEVER as a "
                    "fraction or 'a percentage point'. Then justify it ONLY from the pinned 'levers': cite "
                    "each lever in plain language by what it is, its value, and that it comes from an "
                    "independent source. Do NOT invent any lever, statistic or domain detail not in the "
                    "pinned facts. "
                    + ("Then say the value in money is DIRECTIONAL and pending the customer's own volume "
                       "and pricing — do NOT state any amount or invent numbers."
                       if annual is None else
                       "Then state the annual value (the pinned 'annual_value_eur') as a near-term estimate.")
                    + " Conditional voice. No price.")}))
    escalated = [i.pain_label for i in quant.issues if i.scope == "out_of_scope"]
    secs.append(Section(id="limits", heading="What this does NOT do", role="limits", target_words=130,
                        on_screen="talking-head",
                        pinned={"escalated": escalated, "platform": pname,
                                "boundary": ("anything requiring human/professional judgment — including the "
                                             "escalated categories listed — is routed to a person, never "
                                             "handled by the AI")}))
    secs.append(Section(id="close", heading="Close", role="close", target_words=80,
                        on_screen="talking-head + booking link",
                        pinned={"client": client or f"a {segment}", "platform": pname,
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
    # grounded percentages allowed ONLY in the economics section: the pinned uplift + cited lever values
    allowed_pct: set[str] = set()
    if sec.role == "economics":
        up = sec.pinned.get("uplift_pct")
        if isinstance(up, (int, float)):
            allowed_pct |= {f"{round(up * 100)}%", f"{int(up * 100)}%"}
        for lv in (sec.pinned.get("levers") or []):
            v = lv.get("value") if isinstance(lv, dict) else None
            if isinstance(v, (int, float)):
                allowed_pct |= {f"{round(v * 100)}%", f"{int(v * 100)}%"}
    for m in _HYPE.finditer(text):
        if m.group() in allowed_pct:
            continue                                     # a grounded, cited percentage — not hype
        iss.append(f"hype/multiplier '{m.group()}'")
    if sec.role == "economics":                          # number-integrity: state the uplift, don't garble it
        up_str = sec.pinned.get("uplift")
        if re.search(r"percentage[- ]point", text, re.I):
            iss.append("economics: uplift mis-stated as a 'percentage point' (it is the pinned % uplift)")
        if up_str and up_str not in text:
            iss.append(f"economics: must state the uplift verbatim as '{up_str}'")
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
    if sec.role == "case" and pinned_q:                  # grounding-by-voice: use the real patient words
        if not any(_quote_ok(m.group(1), pinned_q) for m in _QUOTE.finditer(text)):
            iss.append("missing a verbatim patient quote (use a pinned quote word-for-word)")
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
                       review_total: int = 0, max_retries: int = 2, tech=None, platform=None,
                       economics=None) -> Transcript:
    # fail-closed €: only REAL/grounded euro values are allowed in prose (None price → nothing added)
    allowed = _allowed_eur(quant)
    if economics is not None and getattr(economics, "annual_value_eur", None) is not None:
        allowed.append(economics.annual_value_eur)
    secs = _plan(diag, arch, quant, segment, client_name, review_total, tech, platform, economics)
    flags: list[str] = []
    for s in secs:
        for attempt in range(max_retries + 1):
            s.voice = _write(s, llm)
            bad = _section_issues(s, s.voice, allowed)
            if not bad:
                break
            if attempt == max_retries:
                flags.append(f"section '{s.id}' shipped with prose issues after retries: {bad}")
    _deap = lambda s: s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()
    # The brand invariant is a deterministic CONSTANT — identical every run by design, not
    # model-authored prose. The close pins it and asks the LLM to include it, but a 30B paraphrases
    # it unreliably (dropping the exact clause → a hard "invariant line missing" gate-fail that
    # forces escalation). Guarantee the constant rather than leave a fixed brand line to chance:
    # if the canonical clause is absent from the close, emit it verbatim. This PRODUCES a required
    # brand constant — it is not an output scrub of generated content.
    close = next((s for s in secs if s.id == "close"), None)
    if close is not None:
        canon = close.pinned.get("invariant",
                                 "the AI knows exactly where its job ends and the human's begins")
        if _deap(canon) not in _deap(close.voice):
            tail = close.voice.rstrip()
            joiner = "" if not tail else (" " if tail.endswith((".", "!", "?")) else ". ")
            close.voice = f"{tail}{joiner}The boundary is fixed: {canon}.".strip()
    wc = sum(len(s.voice.split()) for s in secs)
    t = Transcript(segment=segment, client_name=client_name, sections=secs,
                   word_count=wc, minutes_est=round(wc / _WPM, 1), flags=flags)
    if _deap(t.invariant) not in _deap(t.full_text):         # now a belt-and-braces assertion
        t.flags.append("invariant line missing from transcript")
    return t

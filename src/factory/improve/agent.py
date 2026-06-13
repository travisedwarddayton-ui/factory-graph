"""LLM repair-agent — worker inside the loop. Enforces grounding AND structure as HARD gates
(no fabrication, no repetitive openings, an orienting intro must exist), then drives the
weakest scored axis up. Rejects any rewrite that breaks grounding."""
from __future__ import annotations
import re
import itertools
from collections import Counter
from ..diagnose.reviews_diagnostics import LLMClient, _norm
from ..compose import transcript as T
from .scorecard import Scorecard, score, score_human, score_technical, score_value

_STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "via", "are", "was",
         "patient", "patients", "system", "clinic", "care", "real", "time", "data", "their"}


def _terms(text):
    return [w for w in re.findall(r"[a-zA-Z][a-zA-Z\-]{4,}", (text or "").lower()) if w not in _STOP][:12]


def _allowed_eur(quant):
    out = [x for x in [quant.net_recoverable_evi_eur, quant.recoverable_evi_low_eur,
                       quant.recoverable_evi_high_eur] if x is not None]
    for i in quant.issues:
        out += [v for v in (i.evi_point_eur, i.evi_low_eur, i.evi_high_eur) if v is not None]
    return out


_FIX = {
    "safety": ("Remove any serious allegation (consent/malpractice/negligence/injury/anesthesia/death/lawsuit). Keep the operational point (e.g. communication/coordination) WITHOUT the specific "
               "allegation or named incident."),
    "ground": ("Remove every fabricated detail: NO rate framing ('each/per/every month/week/day'), "
               "NO number, %, multiplier, or quote that isn't in the pinned facts. Conditional voice."),
    "vary": ("Rewrite to LEAD FROM THE CUSTOMER PROBLEM with a FRESH opening — do NOT start with "
             "'Here's what I'd build' or the same words as other sections. Propose the fix in "
             "conditional voice after the problem. Keep all facts, quotes and € unchanged."),
    "intro": ("Rewrite as an ORIENTATION (no fixes proposed): name the customer type and scale, then "
              "LABEL the main categories of issues found (group the issue_categories into themes) in "
              "plain language. Do not start with 'Here's what I'd build'."),
    "human": ("Rewrite in a natural SPOKEN voice. Convert PASSIVE to ACTIVE. DELETE hype/buzzwords and "
              "vague filler. Strip jargon (Kafka/Redis/API). Vary sentence length AND the opening. "
              "Keep every fact, quote and € unchanged."),
    "technical": ("Rewrite to explain the CONCRETE MECHANISM in plain language — the specific approach "
                  "and key nouns/verbs from the 'fix' fact, cause→mechanism→effect. Keep facts/quotes/€."),
    "value": ("Rewrite so painpoint→solution→value is explicit: problem, fix, and the € figure provided, "
              "conditional voice. Keep the € EXACTLY as given; invent nothing."),
}


def _regen(sec, axis, llm):
    import json as _json
    sys = T._SYS + "\n\nFOCUS FOR THIS REWRITE: " + _FIX[axis]
    user = (f"Heading: {sec.heading}\nRole: {sec.role}\nTarget words: ~{sec.target_words}\n"
            f"PINNED FACTS:\n{_json.dumps(sec.pinned, ensure_ascii=False)}")
    txt = llm.complete(sys, user).strip()
    if txt.startswith("```"):
        txt = txt.strip("`"); txt = txt[txt.find("\n") + 1:] if "\n" in txt else txt
    if txt.startswith("## "):
        txt = txt.split("\n", 1)[1].strip() if "\n" in txt else ""
    return txt.strip()


def make_score_fn(diag, arch, quant):
    expected = []
    for e in arch.elements:
        if not e.escalation:
            expected += _terms(e.responsibility)
    findings = [p.finding for p in diag.pains if p.scope == "addressable"]
    allowed = _allowed_eur(quant)
    inv = "the ai knows exactly where its job ends and the human's begins"

    def score_fn(t):
        text = t.full_text
        hard = [] if inv in text.replace("’", "'").lower() else ["invariant line missing"]
        for sec in t.sections:                       # grounding hard gate
            for g in T._section_issues(sec, sec.voice, allowed):
                hard.append(f"{sec.id}: {g}")
        # structural hard gate 1: repetitive section openings
        op = {}
        for sec in t.sections:
            if sec.voice:
                op.setdefault(" ".join(sec.voice.split()[:4]).lower(), []).append(sec.id)
        for key, ids in op.items():
            if len(ids) >= 3:
                for sid in ids[1:]:
                    hard.append(f"{sid}: vary — repetitive opening '{key}'")
        # structural hard gate 1b: any content phrase repeated across >=4 sections (e.g. "here's what i'd build")
        shingles = {}
        for sec in t.sections:
            toks = sec.voice.lower().split()
            for i in range(len(toks) - 3):
                sh = " ".join(toks[i:i + 4])
                if any(len(w.strip(".,;:!?'\u2019")) >= 5 for w in toks[i:i + 4]):
                    shingles.setdefault(sh, set()).add(sec.id)
        for sh, ids in shingles.items():
            if len(ids) >= 4:
                for sid in sorted(ids)[1:]:
                    hard.append(f"{sid}: vary — phrase '{sh}' repeats across {len(ids)} sections")
        # structural hard gate 2: orienting intro must name customer type + label >=2 issue categories
        m = next((s for s in t.sections if s.id == "method"), None)
        if m:
            seg_ok = any(w in m.voice.lower() for w in ("clinic", "hospital", "medical", "practice", "business"))
            labeled = sum(1 for f in findings if (re.findall(r"[a-z]{5,}", f.lower())[:3]
                          and any(w in m.voice.lower() for w in re.findall(r"[a-z]{5,}", f.lower())[:3])))
            if not (seg_ok and labeled >= 2):
                hard.append("method: intro must name the customer type AND label >=2 issue categories")
        return score(text, expected, findings, allowed, hard_flags=hard)
    return score_fn



_STOCK = {
    r"here[\u2019']s what i[\u2019']d build:?": ["The fix:", "My approach:", "What I'd put in place:",
        "The build I'd ship:", "Here's the solution:", "What I'd deploy:", "The plan:", "The system I'd build:"],
    r"this isn[\u2019']t just about": ["this goes beyond", "it's bigger than just", "this is more than", "beyond"],
    r"the potential impact[?,]": ["the payoff:", "what this recovers:", "the economics:", "the upside:"],
}


def _destock(sections):
    """Deterministically rotate stock LLM phrases the model won't stop repeating (no LLM call).
    Touches only transition phrasing, never facts/quotes/euro figures."""
    import re as _re
    rot = {k: itertools.cycle(v) for k, v in _STOCK.items()}
    for sec in sections:
        for pat in _STOCK:
            sec.voice = _re.sub(pat, lambda m: next(rot[pat]), sec.voice, flags=_re.I)


def make_improve_fn(diag, arch, quant, llm):
    allowed = _allowed_eur(quant)
    score_fn = make_score_fn(diag, arch, quant)

    def _axis_for(flag):
        if "vary" in flag:
            return "vary"
        if "legal-risk" in flag:
            return "safety"
        if "intro must" in flag:
            return "intro"
        return "ground"

    def improve_fn(t):
        _destock(t.sections)   # kill stock-phrase repetition deterministically
        sc = score_fn(t)
        if sc.hard_flags:                            # 1) hard gates first (grounding + structure)
            by_sec = {}
            for f in sc.hard_flags:
                if ":" in f:
                    by_sec.setdefault(f.split(":")[0], f)
            secs = {s.id: s for s in t.sections}
            for sid, flag in by_sec.items():
                sec = secs.get(sid)
                if sec:
                    new = _regen(sec, _axis_for(flag), llm)
                    if new and not T._section_issues(sec, new, allowed):
                        sec.voice = new
            t.word_count = sum(len(s.voice.split()) for s in t.sections)
            return t, sc.hard_flags
        below = {a: sc.axes[a] for a in sc.axes if sc.axes[a] < sc.targets[a]}   # 2) weakest axis
        if not below:
            return t, []
        axis = min(below, key=below.get)
        scored = []
        for sec in t.sections:
            if not sec.voice:
                continue
            if axis == "human":
                s, _ = score_human(sec.voice)
            elif axis == "technical":
                s, _ = score_technical(sec.voice, _terms(sec.pinned.get("fix", "")))
            else:
                s, _ = score_value(sec.voice, [sec.pinned.get("problem", "")], allowed)
            scored.append((s, sec))
        scored.sort(key=lambda x: x[0])
        for _, sec in scored[:4]:
            new = _regen(sec, axis, llm)
            if new and not T._section_issues(sec, new, allowed):
                sec.voice = new
        t.word_count = sum(len(s.voice.split()) for s in t.sections)
        t.minutes_est = round(t.word_count / 150, 1)
        return t, []
    return improve_fn

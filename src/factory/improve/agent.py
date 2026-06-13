"""LLM repair-agent — the worker inside the loop. Enforces grounding as HARD gates (no
fabrication survives convergence), then drives the weakest scored axis up. Rejects any
rewrite that breaks grounding. What it can't lift becomes the batched escalation."""
from __future__ import annotations
import re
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
    "ground": ("Remove every fabricated detail: NO rate framing ('each/per/every month/week/day'), "
               "NO number, %, multiplier, or quote that isn't in the pinned facts. Frequencies are "
               "TOTALS across reviews, never rates. Conditional voice. Keep only grounded facts."),
    "human": ("Rewrite in a natural SPOKEN voice. Convert PASSIVE to ACTIVE. DELETE every hype/buzzword "
              "(revolutionize, seamless, leverage, 'real impact', 'this isn't just') and vague filler "
              "('a system that', 'streamline', 'robust'). Strip jargon (Kafka/Redis/API/schema). Vary "
              "sentence length. Keep every fact, quote and € unchanged."),
    "technical": ("Rewrite to explain the CONCRETE MECHANISM in plain language — name the specific "
                  "approach and key nouns/verbs from the 'fix' fact, with cause→mechanism→effect. Be "
                  "specific, never 'a system that listens'. No raw jargon. Keep facts/quotes/€ unchanged."),
    "value": ("Rewrite so painpoint→solution→value is explicit: the problem, the fix, and the € figure "
              "provided, in conditional voice ('could recover'). Keep the € EXACTLY as given; invent nothing."),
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
        for sec in t.sections:                       # GROUNDING is a HARD gate, every section
            for g in T._section_issues(sec, sec.voice, allowed):
                hard.append(f"{sec.id}: {g}")
        return score(text, expected, findings, allowed, hard_flags=hard)
    return score_fn


def make_improve_fn(diag, arch, quant, llm):
    allowed = _allowed_eur(quant)
    score_fn = make_score_fn(diag, arch, quant)

    def improve_fn(t):
        sc = score_fn(t)
        # 1) grounding violations first — repair every flagged section
        bad_ids = {f.split(":")[0] for f in sc.hard_flags if ":" in f}
        if bad_ids:
            for sec in t.sections:
                if sec.id in bad_ids:
                    new = _regen(sec, "ground", llm)
                    if new and not T._section_issues(sec, new, allowed):
                        sec.voice = new
            t.word_count = sum(len(s.voice.split()) for s in t.sections)
            return t, [f for f in sc.hard_flags]      # let loop re-evaluate
        # 2) weakest scored axis
        below = {a: sc.axes[a] for a in sc.axes if sc.axes[a] < sc.targets[a]}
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

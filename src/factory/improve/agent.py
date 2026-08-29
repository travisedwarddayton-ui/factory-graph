"""LLM repair-agent — worker inside the loop. Enforces grounding AND structure as HARD gates
(no fabrication, no repetitive openings, an orienting intro must exist), then drives the
weakest scored axis up. Rejects any rewrite that breaks grounding."""
from __future__ import annotations
import re
import itertools
from collections import Counter
from .. import voice
from ..diagnose.reviews_diagnostics import LLMClient, _norm
from ..compose import transcript as T
from .scorecard import Scorecard, score, score_human, score_technical, score_value

_STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "via", "are", "was",
         "patient", "patients", "system", "clinic", "care", "real", "time", "data", "their"}
# spoken-jargon definition lives in ONE place: factory.voice (single source of truth)


def _cnorm(x):
    """Normalise a phrase for COHERENCE-term matching: '&'↔'and', strip punctuation and connective
    words, so 'unified intake & event log' and 'unified intake and event' compare equal."""
    x = (x or "").lower().replace("&", " and ")
    x = re.sub(r"[^a-z0-9 ]", " ", x)
    return " ".join(w for w in x.split() if w not in {"and", "the", "a", "of", "to", "for", "with"})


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
               "NO number, %, multiplier, or quote that isn't in the pinned facts. Do NOT convert or "
               "restate a pinned duration into different units (e.g. hours→minutes) — use the patient's "
               "exact wording or omit the figure. Conditional voice."),
    "vary": ("Rewrite to LEAD FROM THE CUSTOMER PROBLEM with a FRESH opening — do NOT start with "
             "'Here's what I'd build' or the same words as other sections. Propose the fix in "
             "conditional voice after the problem. Keep all facts, quotes and € unchanged."),
    "intro": ("Rewrite as an ORIENTATION (no fixes proposed): name the customer type and scale, then "
              "LABEL the main categories of issues found (group the issue_categories into themes) in "
              "plain language. Do not start with 'Here's what I'd build'."),
    "human": ("Rewrite in a natural SPOKEN voice. Convert PASSIVE to ACTIVE. DELETE hype/buzzwords and "
              "vague filler. Strip jargon (Kafka/Redis/API). Vary sentence length AND the opening. "
              "Keep every fact, quote and € unchanged."),
    "technical": ("Rewrite to explain the CONCRETE MECHANISM in plain spoken language — use the pinned "
                  "'mechanism' (the specific approach, cause→mechanism→effect), state the pinned 'metric' "
                  "verbatim if present (a design parameter, e.g. a timing/latency/interval target), and "
                  "name the 'safeguard' (what fails and how it recovers). NO product names "
                  "(Kafka/Redis/SQL/FHIR). Keep facts/quotes/€ unchanged; invent no other numbers."),
    "value": ("Rewrite so painpoint→solution→value is explicit: problem, fix, and the € figure provided, "
              "conditional voice. Keep the € EXACTLY as given; invent nothing."),
    "tighten": ("Cut this section by about a third. Remove repetition, filler and throat-clearing; keep "
                "EVERY fact, the verbatim quote, the € and the mechanism. Same meaning, tighter and "
                "punchier — it must read aloud cleanly."),
    "quote": ("Weave in ONE of the pinned customer quotes WORD-FOR-WORD in quotation marks, as a patient "
              "review said it. Do not alter the quote. Keep all other facts, €, mechanism and the platform "
              "references intact."),
    "coherence": ("Tie this section to the ONE platform: name the platform (the 'platform' fact) and make"
                  "clear this capability rides on the shared services in 'shared_services' that ALSO power "
                  "the sibling capabilities in 'shares_with' — one product, one spine. Remove any "
                  "standalone price for this capability (the only price lives in the economics section). "
                  "Keep every fact, quote, € and the mechanism."),
    "dejargon": ("Replace EVERY infrastructure/product term with plain spoken language describing what it "
                 "DOES, not what it's built on: 'Kubernetes liveness check'→'an automatic health check "
                 "restarts it'; 'dead-letter queue'→'failed messages are held and retried'; 'FHIR/HL7 "
                 "message'→'a structured record'; 'Lambda function'→'a background process'; 'exponential "
                 "backoff/jitter'→'retries, spaced further apart each time'; 'idempotent projection'→'so "
                 "reprocessing never double-counts'; drop 'p95/p99' but KEEP the number+unit. Preserve the "
                 "mechanism, every number, quote and €. It must read aloud naturally."),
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


def _allowed_with(quant, platform=None, economics=None):
    out = _allowed_eur(quant)
    if platform is not None and getattr(platform.price, "amount_eur", None) is not None:
        out.append(platform.price.amount_eur)
    if economics is not None and getattr(economics, "annual_value_eur", None) is not None:
        out.append(economics.annual_value_eur)
    return out


def make_score_fn(diag, arch, quant, tech=None, platform=None, economics=None, word_budget=2100):
    expected = []
    for e in arch.elements:
        if not e.escalation:
            expected += _terms(e.responsibility)
    if tech is not None:                              # climb toward REAL engineering depth, not the blurb
        for tdr in tech.tdrs:
            expected += _terms(tdr.mechanism + " " + tdr.data_model)
    if platform is not None:                          # reward product-coherence vocabulary
        expected += _terms(platform.name) + [w for s in platform.substrate for w in _terms(s)]
    findings = [p.finding for p in diag.pains if p.scope == "addressable"]
    allowed = _allowed_with(quant, platform, economics)
    # paraphrase-tolerant: accept "it knows…" or "the AI knows…" — only the core clause is required
    inv = "knows exactly where its job ends and the human's begins"
    pname = (platform.name if platform else "")
    subs_norm = [_norm(s) for s in (platform.substrate if platform else []) if _norm(s)]
    voice_allow = {pname} if pname else set()          # the platform brand name is sayable, not jargon
    # coherence cross-references (platform name + module names + substrate) recur ON PURPOSE — the vary
    # gate must not punish them. Normalised phrases to exempt from repetition checks:
    coherence_terms = [_cnorm(x) for x in ([pname] + [m.name for m in (platform.modules if platform else [])]
                                           + list(platform.substrate if platform else [])) if _cnorm(x)]

    def score_fn(t):
        text = t.full_text
        hard = [] if inv in text.replace("’", "'").lower() else ["invariant line missing"]
        for sec in t.sections:                       # grounding hard gate
            for g in T._section_issues(sec, sec.voice, allowed):
                hard.append(f"{sec.id}: {g}")
            jv = voice.first_violation(sec.voice or "", allow=voice_allow)   # shared spoken-jargon gate
            if jv:
                hard.append(f"{sec.id}: jargon — spoken {jv[0]} '{jv[1]}' (say what it DOES)")
        if pname:                                     # PRODUCT-COHERENCE hard gate (one product, one price)
            pn = _norm(pname)
            intro = next((s for s in t.sections if s.id == "platform_intro"), None)
            if intro and pn not in _norm(intro.voice):
                hard.append("platform_intro: coherence — must introduce the platform by name")
            cases = [s for s in t.sections if s.id.startswith("case_") and s.voice]
            named = sum(1 for s in cases if pn in _norm(s.voice))
            if cases and named < (len(cases) + 1) // 2:
                hard.append(f"close: coherence — platform '{pname}' named in only {named}/{len(cases)} capabilities")
            for s in cases:
                v = _norm(s.voice)
                if pn not in v and not any(sub in v for sub in subs_norm):
                    hard.append(f"{s.id}: coherence — does not tie to the platform or its shared spine")
                # only an actual SALE price for the capability itself — NOT the domain topic of "pricing"
                # (a pricing-transparency / refunds capability legitimately discusses the customer's prices)
                if re.search(r"\b(subscription|per month|/month|/mo\b|monthly fee|priced at|costs?\s*€|"
                             r"for\s*€\s*\d|its own (price|cost|fee)|a separate (price|fee|cost))\b",
                             s.voice, re.I):
                    hard.append(f"{s.id}: coherence — a capability must not carry its own sale price")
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
            sh_n = _cnorm(sh)
            is_coherence = any(sh_n and (term in sh_n or sh_n in term) for term in coherence_terms)
            if len(ids) >= 4 and not is_coherence:        # coherence cross-refs are intentional, not lazy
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
        # structural hard gate 3: total word budget (length) — tighten the longest sections if over
        total = sum(len(s.voice.split()) for s in t.sections if s.voice)
        if total > word_budget:
            longest = sorted((s for s in t.sections if s.voice),
                             key=lambda s: -len(s.voice.split()))[:2]
            for s in longest:
                hard.append(f"{s.id}: tighten — transcript {total}w over {word_budget}w budget")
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


def make_improve_fn(diag, arch, quant, llm, tech=None, platform=None, economics=None, word_budget=2100):
    allowed = _allowed_with(quant, platform, economics)
    score_fn = make_score_fn(diag, arch, quant, tech, platform, economics, word_budget)

    def _axis_for(flag):
        if "tighten" in flag:
            return "tighten"
        if "verbatim patient quote" in flag or "verbatim as" in flag:
            return "quote"
        if "coherence" in flag:
            return "coherence"
        if "jargon" in flag:
            return "dejargon"
        if "vary" in flag:
            return "vary"
        if "legal-risk" in flag:
            return "safety"
        if "intro must" in flag:
            return "intro"
        return "ground"

    _vallow = {platform.name} if platform else set()   # platform brand name is sayable, not jargon

    def improve_fn(t):
        _destock(t.sections)      # rotate stock TRANSITION phrasing only (touches no facts/quotes/€)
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
                    for _ in range(3):               # retry: a single regen often re-introduces the flaw
                        new = _regen(sec, _axis_for(flag), llm)
                        if new and not T._section_issues(sec, new, allowed) and not voice.first_violation(new, allow=_vallow):
                            sec.voice = new
                            break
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
                s, _ = score_technical(sec.voice, _terms(sec.pinned.get("mechanism", "") + " "
                                                         + sec.pinned.get("fix", "")))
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

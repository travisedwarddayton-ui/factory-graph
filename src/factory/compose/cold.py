"""Cold-outreach asset — the RIGHT artifact for a cold prospect: ~60-90s, ANONYMIZED, ONE
problem, ONE defensible number with its assumption, a clear ask, non-adversarial. The long
named teardown is a COMMISSIONED deliverable; sending it cold is the category error the buyer
panel rejects. Grounded (real quote, real €) + must survive the panel."""
from __future__ import annotations
from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient
from ..quantify.infonomics import QuantifyModel
from .narrative import _HYPE, _MONEY, _to_number
from .transcript import _ALLEGATION

_INVARIANT = "the AI knows exactly where its job ends and the human's begins"
_SYS = (
    "Write a 60-90 second COLD LinkedIn outreach video script for an AI/data consultant, about an "
    "ANONYMOUS {segment} (NEVER name the business). HARD RULES:\n"
    "- Lead with ONE specific operational problem (the one provided), and quote the ONE provided "
    "patient line verbatim.\n"
    "- Do NOT assert a precise euro figure for THIS clinic (you don't have their data). Use ONE "
    "illustrative, clearly-hedged benchmark ('clinics this size often leave a six-figure sum on the "
    "table each year from gaps like this') and OFFER to quantify it precisely from their numbers. "
    "Never imply the figure is theirs as fact.\n"
    "- Be NON-ADVERSARIAL: acknowledge they likely already have good systems; you're pointing at ONE "
    "gap the public reviews reveal, not trashing them.\n"
    "- End with a clear, low-friction ASK (a short free teardown / a reply).\n"
    "- Include this exact line: '{invariant}'.\n"
    "- NO naming, NO allegations, NO list of problems, NO lecturing, ~150 words. Plain spoken text only."
)


def compose_cold(diag: Diagnosis, quant: QuantifyModel, segment: str, llm: LLMClient,
                 extra_guidance: str = "") -> str:
    top = next((i for i in quant.issues if i.scope == "addressable"), None)
    pain = next((p for p in diag.pains if top and p.label == top.pain_label), diag.pains[0])
    quote = next((q for q in pain.quotes if not _ALLEGATION.search(q)), "")
    money = f"€{round((quant.net_recoverable_evi_eur or 0)/1000)}K"
    facts = (f"Problem: {pain.finding}\nPatient quote (verbatim): \"{quote}\"\n"
             f"Illustrative benchmark only (do not assert as theirs): mid-five to six figures/year for a clinic "
             f"this size; offer to quantify from their data.\nSegment: {segment}")
    sys = _SYS.format(segment=segment, invariant=_INVARIANT)
    if extra_guidance:
        sys += "\n\nFIX THESE OBJECTIONS FROM THE LAST DRAFT:\n" + extra_guidance
    txt = llm.complete(sys, facts).strip()
    return txt.strip("`").strip()

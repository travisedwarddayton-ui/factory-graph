"""Adversarial buyer panel — the systemic gate. Hostile personas who actually decide try to
REJECT the artifact before the user sees it, catching fit/credibility/risk/positioning failures
that shape-gates miss. Not self-grading: each persona's job is to refute, in role."""
from __future__ import annotations
from ..diagnose.reviews_diagnostics import LLMClient

PERSONAS = {
    "CFO": ("a skeptical clinic CFO. Attack the MONEY: does the recoverable € reconcile with the "
            "per-problem figures, is it defensible or invented, false precision, hand-waving, or two "
            "different headline numbers?"),
    "operator": ("a clinic operations director. Attack SOLUTION FIT: does the vendor understand "
                 "clinics, or are human/process/facility/pricing problems answered with generic "
                 "software/infrastructure? Anything that signals they don't get healthcare?"),
    "lawyer": ("a healthcare lawyer screening this before it is sent. Attack LEGAL RISK: strong factual "
               "claims about a NAMED institution from scraped reviews, any malpractice/consent allegation, "
               "defamation exposure, safety of sending this cold."),
    "prospect": ("the COLD recipient — a busy hospital exec who did NOT ask for this. Attack POSITIONING: "
                 "is it adversarial, too long, lecturing; would you close it in 15 seconds or forward it "
                 "annoyed?"),
}


def panel(text: str, context: str, llm: LLMClient) -> list[str]:
    objections: list[str] = []
    for role, brief in PERSONAS.items():
        sys = (f"You are {brief}\nCONTEXT: {context}\nDecide whether, in your role, you would ACT ON this "
               "(CFO: trust it enough to engage; operator: take a 15-min call; lawyer: clear it to send; "
               "prospect: reply). Hold a FAIR bar: good enough not to embarrass, NOT perfection — nitpicks "
               "are a PASS. Reply with EXACTLY 'PASS' if acceptable, otherwise 'REJECT: <one blocking "
               "dealbreaker>'. Only reject on a genuine dealbreaker.")
        out = llm.complete(sys, text).strip()
        if not out.upper().startswith("PASS"):
            objections.append(f"[{role}] " + out.splitlines()[0].strip()[:220])
    return objections

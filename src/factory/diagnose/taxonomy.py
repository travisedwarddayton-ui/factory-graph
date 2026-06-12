"""The fixed pain taxonomy — the STRUCTURAL INVARIANT of DIAGNOSE.

Every clinic, every run, is classified against this same ordered vocabulary. That is
what makes the factory produce the *same structure* regardless of which clinic: the
categories are constant; only the per-clinic frequencies and evidence change.

Lexicons are multilingual (the reviews are EN/FR/ES) and matched as lowercase
substrings — deterministic, so the classification is reproducible run-to-run.
"""

from __future__ import annotations

from typing import NamedTuple


class Category(NamedTuple):
    id: str
    label: str
    severity: str          # default severity for the cluster
    scope: str             # "operational" (front-desk, our lane) | "clinical" (escalate)
    keywords: tuple[str, ...]
    # the distilled diagnostic a consultant would SAY — not a read-aloud of a review.
    finding: str = ""
    # high-signal phrases — used to pick a clean short on-screen support quote.
    anchors: tuple[str, ...] = ()


# Order is fixed and load-bearing — it is the structure carried across all clinics.
TAXONOMY: tuple[Category, ...] = (
    Category("booking", "booking / scheduling failures", "high", "operational", (
        "appointment", "appointments", "book ", "booked", "booking", "slot", "schedul",
        "reschedul", "rendez-vous", "cita", "no appointment", "lost our appointment",
        "lost my appointment", "double book", "same time", "three people", "3 people",
        "overbook", "fictitious", "no timeslot", "didn't have an appointment",
    ), finding="patients booked into the same slot — or no real slot at all",
       anchors=("same time", "3 people", "three people", "double book",
                "lost our appointment", "no appointment", "fictitious", "no timeslot")),
    Category("communication", "unanswered messages / language", "high", "operational", (
        "reply", "replied", "respond", "response", "answer", "whatsapp", "e-mail", "email",
        "message", "no reply", "never reply", "ignore", "ignored", "unanswered", "voicemail",
        "get back to me", "did not answer", "didn't answer", "no response", "in english",
        "doesn't work in english", "never answered", "contact",
    ), finding="messages left unanswered for days, in any language",
       anchors=("never reply", "no reply", "didn't answer", "did not answer",
                "never answered", "ignored", "no response", "doesn't work in english")),
    Category("waiting_noshow", "wait times / no-shows / reminders", "medium", "operational", (
        "wait", "waited", "waiting", "queue", "queuing", "30 min", "45 min", "an hour",
        "one hour", "two hours", "1 hour", "2 hours", "late", "no-show", "no show",
        "never heard an apology", "on time", "made to wait", "long line",
    ), finding="patients waiting 30 minutes or more, with no reminder",
       anchors=("wait at least", "30 min", "45 min", "an hour", "two hours",
                "long line", "made to wait")),
    Category("billing_refunds", "refunds / surprise billing / pricing", "high", "operational", (
        "refund", "refunded", "charged", "charge twice", "charged twice", "overcharg",
        "overpriced", "expensive", "rip off", "rip-off", "scam", "fraud", " price", "prices",
        "no quote", "invoice", "receipt", "consent", "without my consent", "reimburse",
        "money back", "double charge", "two charges", "process the return", "didn't refund",
    ), finding="surprise charges, and refunds that never arrive",
       anchors=("charged twice", "double charge", "two charges", "refund",
                "reimburse", "without my consent", "no quote", "rip off")),
    Category("staff_conduct", "reception attitude / professionalism", "medium", "operational", (
        "rude", "unfriendly", "not very nice", "attitude", "unprofessional", "receptionist",
        "spoke to me", "like dogs", "giggled", "disrespect", "incompeten", "unpleasant",
        "miserable reception",
    ), finding="a cold welcome at the front desk",
       anchors=("rude", "like dogs", "unfriendly", "spoke to me", "miserable reception")),
    # Clinical — reported but explicitly NOT the front-desk product's lane (escalate to staff).
    Category("clinical_quality", "clinical / treatment quality", "high", "clinical", (
        "misdiagnos", "not treated", "filling", "fillings", "tooth", "teeth", "dentist",
        "root canal", "decay", "drill", "drilled", "vaccine", "surgery", "nerve", "abscess",
        "retainer", "cavity", "cavities", "diluent", "poor-quality", "poor quality dental",
        "wrong treatment", "redo", "revision at another",
    )),
)

CATEGORY_IDS: tuple[str, ...] = tuple(c.id for c in TAXONOMY)
BY_ID: dict[str, Category] = {c.id: c for c in TAXONOMY}

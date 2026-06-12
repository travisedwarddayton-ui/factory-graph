"""Pinned evidence base — the independent, EU-fit economic levers.

These are the load-bearing inputs: each has an INDEPENDENT academic source and EU
geography, so they clear the hardened economics gate. Pinning them (vs live web
research at runtime) keeps QUANTIFY reproducible — same as DIAGNOSE/DESIGN. Refresh
is an offline, versioned step, not a per-run call.

Sources are academic/peer-reviewed, deliberately NOT the agencies/vendors that sell
the cure (those remain directional assumptions in the projection, never levers).
"""

from __future__ import annotations

from ..state import EconomicLever


def reminder_effect() -> EconomicLever:
    return EconomicLever(
        name="reminder effect on no-shows", value=0.34, unit="relative reduction",
        basis="appointment reminders reduce non-attendance",
        sources=["jhmhp.amegroups.org — reminder meta-analysis (weighted mean ~34% relative)",
                 "pmc.ncbi.nlm.nih.gov — systematic review of digital reminders"],
        independent=True, geography="EU", confidence="high")


def no_show_baseline() -> EconomicLever:
    return EconomicLever(
        name="no-show baseline", value=0.15, unit="share of appointments",
        basis="outpatient non-attendance baseline",
        sources=["pmc.ncbi.nlm.nih.gov — Catalan/Barcelona non-attendance study",
                 "pmc.ncbi.nlm.nih.gov — European outpatient cohort"],
        independent=True, geography="ES", confidence="medium")


def base_levers() -> list[EconomicLever]:
    return [reminder_effect(), no_show_baseline()]

"""Factory invariants and the independence blocklist.

INVARIANT_LINES must appear in every PRODUCE output — they are the brand's trust
signal / telos. Added after the Turó Park dry run.

INTERESTED_DOMAINS are parties whose business model depends on the problem being
expensive (marketing agencies, AI-receptionist vendors). A lever sourced ONLY from
these is not independent — the QUANTIFY gate rejects it.
"""

from __future__ import annotations

INVARIANT_LINES: list[str] = [
    "the AI knows exactly where its job ends and the doctor's begins",
]

# Known interested parties (sell the cure to the diagnosed problem). Not exhaustive;
# the research node also sets `independent` per source explicitly.
INTERESTED_DOMAINS: frozenset[str] = frozenset({
    "delmain.co", "meetdandy.com", "prospyrmed.com", "flexbone.ai", "curogram.com",
    "resonateapp.com", "agentzap.ai", "neuwark.com", "dentina.ai", "keonahealth.com",
    "peerlogic.com", "call4health.com", "medicalofficeforce.com", "answernet.com",
})

# Acceptable geography tags for a given target market.
GEOGRAPHY_FIT: dict[str, frozenset[str]] = {
    "EU": frozenset({"EU", "Europe", "ES", "Spain", "UK", "Catalonia", "Barcelona"}),
    "US": frozenset({"US", "USA", "North America"}),
}

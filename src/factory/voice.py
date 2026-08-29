"""SPOKEN-SAFE language — the single source of truth (modularity) for what may be SAID on camera.

ONE definition of jargon, used two ways:
  • clean(text)      → remove it at the SOURCE (fail-closed: DROP, never guess a replacement)
  • violations(text) → detect it for the GATE (same definition, so source and gate never drift)

Why this module exists: "no jargon on camera" was previously defined in five places (a product
regex in the composer, a despec helper, an infra regex in the improve gate, a standards regex, the
prompt) — they drifted and every fix had to be made five times. That is the modularity violation
that caused the go-in-circles. One definition here; everyone imports it.
"""
from __future__ import annotations

import re

# Each entry: (kind, pattern). Order is irrelevant — clean() drops all; violations() reports all.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("code span", re.compile(r"`[^`]*`")),                              # `EventLog`, `ORU^R01`
    ("protocol code", re.compile(r"\b[A-Z]{2,}(?:\^[A-Z0-9]+)+\b")),    # ORU^R01, ADT^A01
    ("version", re.compile(r"\bv\d+(?:\.\d+)+\b|\bR\d\b")),              # v2.5.1, R4 — NOT bare decimals (metrics)
    ("identifier", re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+\b")),   # EventLog, TrainingModule
    ("standard", re.compile(r"\b(hl7|fhir|snomed[- ]?ct|snomed|dicom|icd-?10|loinc)\b", re.I)),
    ("product/infra", re.compile(
        r"\b(kafka|redis|postgres\w*|mysql|mongo\w*|kubernetes|k8s|rabbitmq|grpc|graphql|s3|kinesis|"
        r"elasticsearch|nginx|lambda|liveness|readiness|dead[- ]?letter|message broker|broker|"
        r"exponential backoff|backoff|jitter|idempoten\w*|projections?|consumer offset|p9\d|"
        r"microservice|\bsdk\b|\bapi\b|\bsql\b|payload|endpoint)\b", re.I)),
]


def violations(text: str, allow=()) -> list[tuple[str, str]]:
    """Every spoken-jargon hit as (kind, matched-text). `allow` exempts proper nouns that MUST be
    said (e.g. the platform name — a brand, not jargon). Empty list == spoken-safe."""
    al = {a.lower() for a in allow}
    return [(kind, m.group()) for kind, pat in PATTERNS for m in pat.finditer(text or "")
            if m.group().lower() not in al]


def first_violation(text: str, allow=()) -> tuple[str, str] | None:
    v = violations(text, allow)
    return v[0] if v else None


def clean(text: str, allow=()) -> str:
    """Make text spoken-safe by DROPPING every jargon token (fail-closed — no guessed replacement),
    then tidying connectors/punctuation. `allow` keeps proper nouns that must be said. The composer
    rewrites from this, so terse gaps become clean prose; nothing assumes what a dropped term meant."""
    al = {a.lower() for a in allow}
    for _, pat in PATTERNS:
        text = pat.sub(lambda m: m.group() if m.group().lower() in al else "", text)
    text = re.sub(r"\s*[-–]based\b", "", text, flags=re.I)                        # orphaned "-based" (e.g. FHIR-based)
    _conn = r"(via|using|through|against|within|with|and|or|the|a|an|in|on|to|from|of|by|standard)"
    for _ in range(2):                                                            # a drop can expose another
        text = re.sub(rf"\b{_conn}\s*(?=[,.;:]|$)", "", text, flags=re.I)         # connector dangling at clause end
        text = re.sub(rf"\b{_conn}\s+(?={_conn}\b)", "", text, flags=re.I)        # doubled connectors
    text = re.sub(r"\bthe the\b", "the", text, flags=re.I)
    text = re.sub(r"\s*,\s*\.", ".", text)                                        # ", ." → "."
    text = re.sub(r"([,.;:])\s*\1+", r"\1", text)                                 # repeated punctuation
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"[ ]{2,}", " ", text)
    return text.strip(" ,;:").strip()

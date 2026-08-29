"""Deterministic tests for the compose/improve GATES added in fixes 1–5 (no LLM).
Run: .venv/bin/python tests/test_compose_gates.py"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory import voice
from factory.compose.transcript import Section, _section_issues
from factory.improve.agent import _cnorm

_p, _f = 0, 0
def check(name, cond, detail=""):
    global _p, _f
    if cond: _p += 1; print(f"  PASS  {name}")
    else:    _f += 1; print(f"  FAIL  {name}  {detail}")


# Fix 2 — economics number integrity
econ = Section(id="economics", heading="x", role="economics",
               pinned={"uplift_pct": 0.25, "uplift": "25%",
                       "levers": [{"name": "reminder", "value": 0.34}, {"name": "no-show", "value": 0.15}]})
bad_pp = "We'd expect about a quarter of a percentage point of uplift."
good = "We'd expect 25% more onboarding; reminders cut no-shows ~34% on a 15% baseline."
check("2a flags 'percentage point' misuse", any("percentage point" in i for i in _section_issues(econ, bad_pp, [])))
check("2b flags missing verbatim '25%'", any("verbatim as '25%'" in i for i in _section_issues(econ, bad_pp, [])))
check("2c clean economics prose passes", not _section_issues(econ, good, []),
      _section_issues(econ, good, []))

# Fix 4 — verbatim quote required in a capability with pinned quotes
q = "The reception lady was very rude with us"
cap = Section(id="case_1", heading="x", role="case",
              pinned={"problem": "rude staff", "quotes": [q]})
noquote = "CliniFlow holds staff accountable with monthly training and escalation."
withquote = f'A patient said: "{q}." CliniFlow holds staff accountable with monthly training.'
check("4a flags missing patient quote", any("verbatim patient quote" in i for i in _section_issues(cap, noquote, [])))
check("4b verbatim pinned quote passes", not any("verbatim patient quote" in i for i in _section_issues(cap, withquote, [])))

# Fix 5 — coherence normalization: '&' vs 'and' must compare equal
term = _cnorm("unified intake & event log")
shingle = _cnorm("unified intake and event")
check("5a '&'/'and' normalize equal", shingle in term, f"{shingle!r} vs {term!r}")
check("5b distinct phrase does not match", _cnorm("priority routing engine") not in term)

# Fix 1 — voice is the single source of truth, fail-closed, brand allow-list
v = voice.violations("CliniFlow logs to the `EventLog` via ORU^R01 with idempotent projections")
check("1a flags real jargon", {g for _, g in v} >= {"`EventLog`", "ORU^R01"})
check("1b allow-list exempts the brand", not any(g == "CliniFlow" for _, g in
      voice.violations("CliniFlow routes the request", allow={"CliniFlow"})))
check("1c clean() drops jargon (fail-closed), output is spoken-safe",
      voice.violations(voice.clean("idempotent projection via Kafka and the `EventLog`")) == [])
check("1d metric decimals are NOT jargon", voice.violations("acknowledged within 1.2 seconds, 95% of the time") == [])

print(f"\n{_p} passed, {_f} failed")
sys.exit(1 if _f else 0)

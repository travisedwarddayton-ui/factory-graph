"""Failing-test-first proof that QUANTIFY's consistency checks assert the truth value of the
calculations. Offline (fake LLM) so it's deterministic + fast. `python runs/test_quantify_consistency.py`.

Predictions:
  • healthy model            → hard_invariants == []           (passes)
  • each of 8 deliberate breaks → ≥1 violation                 (caught)
  • garbage-LLM via quantify_qa → escalation flag after retries (retryable path)
  • broken model via quantify_qa → raises QuantifyConsistencyError (hard path, no loop)
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose.reviews_diagnostics import Diagnosis, Pain, Review   # noqa: E402
from factory.quantify import consistency as C                              # noqa: E402
from factory.quantify.infonomics import UnitEconomics, quantify           # noqa: E402


class FakeLLM:
    def complete(self, system, user):
        return '[{"label":"A","channels":["retention","reputation"]},{"label":"B","channels":["operational"]}]'


class GarbageLLM:
    def complete(self, system, user):
        return "I cannot help with that."        # → no channels parsed → all default to reputation


DIAG = Diagnosis(pains=[
    Pain(label="A", finding="customers wait too long", severity="high", scope="addressable",
         quotes=["q1", "q2", "q3"], frequency=10),
    Pain(label="B", finding="internal data issue", severity="low", scope="out_of_scope",
         quotes=["q4"], frequency=5),
])
REVIEWS = [Review(rating=1, text="x", date="2 months ago"), Review(rating=2, text="y", date="a year ago")]
CLIENT = UnitEconomics(provided=True, customers_per_year=1000, avg_customer_value_eur=100,
                       customer_ltv_eur=1000, silent_multiplier_low=2, silent_multiplier_high=10,
                       remediation_cost_eur=5000, horizon_T=1, horizon_t=1)


def main() -> None:
    fails = 0
    model = quantify(DIAG, REVIEWS, "seg", FakeLLM(), target=CLIENT)

    # 1) healthy model passes
    viol = C.hard_invariants(model, DIAG, CLIENT)
    ok = (viol == [])
    print(f"[{'PASS' if ok else 'FAIL'}] healthy model → {viol or 'no violations'}")
    fails += not ok

    # 2) each deliberate break must be caught
    breaks = {
        "geomean (point≠√(low·high))": lambda m: setattr(m.issues[0], "evi_point_eur", m.issues[0].evi_point_eur * 2 + 100),
        "ordering (low>high)":         lambda m: setattr(m.issues[0], "evi_low_eur", (m.issues[0].evi_high_eur or 0) + 1),
        "BVI out of [0,1]":            lambda m: setattr(m.issues[0], "bvi", 1.5),
        "IVI ≠ recompute":             lambda m: setattr(m.issues[0], "ivi", m.issues[0].ivi + 0.5),
        "channel not in taxonomy":     lambda m: setattr(m.issues[0], "channels", ["telepathy"]),
        "sum decomposition broken":    lambda m: setattr(m, "recoverable_evi_point_eur", (m.recoverable_evi_point_eur or 0) + 999999),
        "net ≠ recoverable−cost":      lambda m: setattr(m, "net_recoverable_evi_eur", -123.0),
        "dropped an issue":            lambda m: m.issues.pop(),
    }
    for name, mut in breaks.items():
        m = model.model_copy(deep=True)
        mut(m)
        viol = C.hard_invariants(m, DIAG, CLIENT)
        caught = bool(viol)
        print(f"[{'PASS' if caught else 'FAIL'}] break: {name:30} → {'caught: ' + viol[0] if caught else 'MISSED'}")
        fails += not caught

    # 3) retryable path: garbage LLM → escalation flag (not a raise, not a silent pass)
    gm = C.quantify_qa(DIAG, REVIEWS, "seg", GarbageLLM(), target=CLIENT, max_attempts=2)
    escalated = any("ESCALATE" in f for f in gm.flags)
    print(f"[{'PASS' if escalated else 'FAIL'}] garbage LLM → {'escalated' if escalated else 'did NOT escalate'}")
    fails += not escalated

    # 4) hard path through the loop: a deterministic violation must RAISE, not loop
    import factory.quantify.consistency as Cmod
    real = Cmod.quantify
    Cmod.quantify = lambda *a, **k: (lambda mm: (setattr(mm.issues[0], "bvi", 9.9), mm)[1])(real(*a, **k))
    raised = False
    try:
        Cmod.quantify_qa(DIAG, REVIEWS, "seg", FakeLLM(), target=CLIENT, max_attempts=3)
    except C.QuantifyConsistencyError:
        raised = True
    finally:
        Cmod.quantify = real
    print(f"[{'PASS' if raised else 'FAIL'}] hard violation via loop → {'raised (no infinite loop)' if raised else 'did NOT raise'}")
    fails += not raised

    print(f"\n{'ALL CHECKS PASSED' if fails == 0 else str(fails) + ' CHECK(S) FAILED'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

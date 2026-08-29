"""Deterministic tests for grounded severity + current-state evaluation. No LLM/vLLM needed
(channel classification is stubbed). Run: .venv/bin/python tests/test_evaluate.py"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose.reviews_diagnostics import Pain, Review, Diagnosis, quantify
from factory.evaluate.current_state import (
    _assemble, gate_evaluation, evaluate_current_state, build_evaluation_graph,
)

_passed, _failed = 0, 0
def check(name, cond, detail=""):
    global _passed, _failed
    if cond: _passed += 1; print(f"  PASS  {name}")
    else:    _failed += 1; print(f"  FAIL  {name}  {detail}")


class FakeLLM:                       # channel classifier returns nothing → all pains default to reputation
    def complete(self, system, user): return "[]"


def R(rating, text): return Review(rating=rating, text=text)
def P(label, quotes, severity="medium", scope="addressable"):
    return Pain(label=label, finding=f"{label} finding", severity=severity, scope=scope, quotes=quotes)


# 1. GROUNDING overrides the LLM label, both directions
revs = [R(1, "alpha terrible wait"), R(1, "alpha awful"), R(3, "beta minor parking issue")]
pa, pb = quantify([P("A", ["alpha"], severity="low"), P("B", ["beta"], severity="high")], revs)
check("1a grounded: 1★ pain → high (LLM said low)", pa.severity == "high" and pa.severity_intensity == 1.0,
      f"{pa.severity}/{pa.severity_intensity}")
check("1b grounded: 3★ pain → low (LLM said high)", pb.severity == "low" and pb.severity_intensity == 0.0,
      f"{pb.severity}/{pb.severity_intensity}")
check("1c mean_rating recorded", pa.mean_rating == 1.0 and pb.mean_rating == 3.0,
      f"{pa.mean_rating}/{pb.mean_rating}")
check("1d frequency = #supporting reviews", pa.frequency == 2 and pb.frequency == 1,
      f"{pa.frequency}/{pb.frequency}")

# 2. MONOTONICITY: lower mean rating → higher intensity
revs2 = [R(1, "x1"), R(1, "x2"), R(2, "y1"), R(2, "y2"), R(3, "z1")]
m = {p.label: p for p in quantify([P("X", ["x"]), P("Y", ["y"]), P("Z", ["z"])], revs2)}
check("2 monotonic intensity X>Y>Z",
      m["X"].severity_intensity > m["Y"].severity_intensity > m["Z"].severity_intensity,
      f'{m["X"].severity_intensity}/{m["Y"].severity_intensity}/{m["Z"].severity_intensity}')

# 3. CLAMP: out-of-band ratings clamp to [0,1] (positive review → 0, 0★ → 1)
mc = {p.label: p for p in quantify([P("Pos", ["pos"]), P("Zero", ["zero"])],
                                   [R(5, "pos great"), R(0, "zero worst")])}
check("3 clamp 5★→0, 0★→1", mc["Pos"].severity_intensity == 0.0 and mc["Zero"].severity_intensity == 1.0,
      f'{mc["Pos"].severity_intensity}/{mc["Zero"].severity_intensity}')

# 4. FAIL CLOSED: quotes match nothing, and no reviews at all
nf = quantify([P("Ghost", ["nomatch"])], revs)[0]
check("4a no rated support → freq 0, intensity None", nf.frequency == 0 and nf.severity_intensity is None)
nr = quantify([P("A", ["alpha"])], [])[0]
check("4b no reviews → intensity None", nr.severity_intensity is None and nr.mean_rating is None)

# 5. ASSEMBLE: severity_mix_index = prevalence-weighted intensity (exact math)
revs5 = [R(1, "alpha one"), R(1, "alpha two"), R(1, "alpha three"), R(3, "beta four")]  # A:3×1★, B:1×3★
pains5 = quantify([P("A", ["alpha"]), P("B", ["beta"])], revs5)
ev5 = _assemble(Diagnosis(pains=pains5), "seg", {"A": ["retention"], "B": ["reputation"]}, revs5, 4, 4)
check("5a smix = 0.75 (=.75×1.0+.25×0.0)", abs(ev5.severity_mix_index - 0.75) < 1e-6, ev5.severity_mix_index)
check("5b smix grounded note", "grounded" in ev5.severity_note)
check("5c prevalence sums to 1", abs(sum(r.prevalence for r in ev5.pains) - 1.0) < 1e-6)
check("5d ranks are 1..n", sorted(r.priority_rank for r in ev5.pains) == [1, 2])
check("5e money is None", ev5.money is None)
check("5f gate clean", gate_evaluation(ev5, Diagnosis(pains=pains5)) == [],
      gate_evaluation(ev5, Diagnosis(pains=pains5)))

# 6. ASSEMBLE fail-closed: a pain with no intensity → smix None + flagged
mixed = pains5 + [Pain(label="C", finding="c", quotes=["zz"], severity="high")]   # C has no rated support
evm = _assemble(Diagnosis(pains=mixed), "seg", {p.label: ["reputation"] for p in mixed}, revs5, 4, 4)
check("6 smix None when any pain ungrounded", evm.severity_mix_index is None and "fail closed" in evm.severity_note)

# 7. OUT-OF-SCOPE demoted below addressable (relevance 0.3)
revs7 = [R(1, "oo a"), R(1, "oos x")]
p_addr = quantify([P("addr", ["oo a"], scope="addressable")], revs7)
p_oos = quantify([P("oos", ["oos x"], scope="out_of_scope")], revs7)
ev7 = _assemble(Diagnosis(pains=p_addr + p_oos), "seg",
                {"addr": ["retention"], "oos": ["reputation"]}, revs7, 2, 2)
rank = {r.label: r.priority_rank for r in ev7.pains}
check("7 out_of_scope ranked below equal-prevalence addressable", rank["addr"] < rank["oos"], rank)

# 8. GATE catches a dropped issue (coverage invariant)
ev_drop = _assemble(Diagnosis(pains=pains5[:1]), "seg", {"A": ["retention"]}, revs5, 4, 4)
check("8 gate catches issue-set != diagnosis", any("issue set" in f for f in gate_evaluation(ev_drop, Diagnosis(pains=pains5))))

# 9. GATE catches invalid loss channel
ev_bad = _assemble(Diagnosis(pains=pains5), "seg", {"A": ["bogus"], "B": ["reputation"]}, revs5, 4, 4)
check("9 gate catches invalid channel", any("loss channels" in f for f in gate_evaluation(ev_bad, Diagnosis(pains=pains5))))

# 10. END-TO-END graph (stub LLM) → gate clean, money None, smix grounded
ev10 = evaluate_current_state(Diagnosis(pains=pains5), "medical clinic", FakeLLM(),
                              reviews=revs5, review_total=4, complaint_total=4)
check("10a graph gate clean", ev10.flags == [], ev10.flags)
check("10b graph money None", ev10.money is None)
check("10c graph smix grounded ~0.75", abs((ev10.severity_mix_index or 0) - 0.75) < 1e-6, ev10.severity_mix_index)
check("10d every pain has a valid channel", all(r.loss_channels for r in ev10.pains))

# 11. EDGE: empty diagnosis doesn't crash
ev_empty = evaluate_current_state(Diagnosis(pains=[]), "seg", FakeLLM(), reviews=[], review_total=0)
check("11 empty diagnosis → no pains, smix None, gate clean",
      ev_empty.pains == [] and ev_empty.severity_mix_index is None and ev_empty.flags == [])

print(f"\n{_passed} passed, {_failed} failed")
sys.exit(1 if _failed else 0)

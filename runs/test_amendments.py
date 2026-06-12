"""Regression tests for the post-review gate amendments. `python runs/test_amendments.py`.

Covers the silent-failure bugs specifically:
  #1 economics verdict no longer overwritten by coherency
  #2 economics gated over every impact
  #3 independence requires BOTH the research flag and the blocklist
  #4 refine counter increments deterministically (bump_refine owns it)
  #5 title-trace catches quantified time/calls claims, not just %/€/multipliers
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.state import (  # noqa: E402
    FactoryState, ValueStory, Problem, Solution, Impact, Evidence,
    MoneyModel, EconomicLever, Mode,
)
from factory import nodes, gates  # noqa: E402


def _coherent_story(mm: MoneyModel, title="Stop the front-desk leak") -> ValueStory:
    return ValueStory(
        title=title, title_claims_impact="",
        problems=[Problem(id="p", segment="clinics", pain="lose patients at the front desk",
                          evidence=[Evidence(kind="review", content="never replied")],
                          cost_of_inaction="lost visits")],
        solutions=[Solution(id="s", addresses="p",
                            capability="answers patients in seconds and books real held slots",
                            proof_beat="real reservation with locking")],
        impacts=[Impact(id="i", from_solution="s", metric="onboarding", baseline="leak",
                        target="more", money_model=mm, mode=Mode.can)],
    )


def test_1_economics_not_overwritten():
    # internally coherent story, but the money model has a non-independent lever
    bad_mm = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                        levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                              sources=["agentzap.ai/blog"], independent=True,
                                              geography="EU")])
    st = FactoryState(segment="clinics", target_market="EU", value_story=_coherent_story(bad_mm))
    issues = nodes.eval_compose_stage(st)["issues"]
    assert any("QUANTIFY" in i for i in issues), "economics verdict was lost (overwrite bug)!"
    assert gates.gate_coherency(st.value_story) == [], "story should be coherent on its own"
    print("  #1 PASS — economics issues survive alongside a clean coherency check")


def test_2_every_impact_gated():
    good = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                      levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                            sources=["pmc.ncbi.nlm.nih.gov"], independent=True,
                                            geography="EU")])
    bad = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                     levers=[EconomicLever(name="l2", value=1, unit="%", basis="b",
                                           sources=["neuwark.com"], independent=True, geography="US")])
    story = _coherent_story(good)
    story.impacts.append(Impact(id="i2", from_solution="s", metric="m", baseline="b",
                                target="t", money_model=bad))
    st = FactoryState(segment="c", target_market="EU", value_story=story)
    issues = nodes.eval_compose_stage(st)["issues"]
    assert any("l2" in i for i in issues), "second impact's money model was not gated!"
    print("  #2 PASS — economics gated over every impact, not just impacts[0]")


def test_3_independence_needs_both():
    fit = "EU"
    # flag says independent, but the (non-exhaustive) blocklist would miss this vendor —
    # research flag alone must not be enough... here flag True + clean source => ok
    ok = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                    levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                          sources=["pmc.ncbi.nlm.nih.gov"], independent=True, geography="EU")])
    assert gates.gate_economics(ok, fit) == []
    # flag False (research node not confident) but clean source => still rejected
    flag_false = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                            levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                                  sources=["example.com"], independent=False, geography="EU")])
    assert any("not independent" in i for i in gates.gate_economics(flag_false, fit))
    # flag True but blocklisted source => blocklist veto
    blocked = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                         levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                               sources=["agentzap.ai"], independent=True, geography="EU")])
    assert any("not independent" in i for i in gates.gate_economics(blocked, fit))
    print("  #3 PASS — independence requires research-flag AND blocklist (each a veto)")


def test_4_refine_counter_increments():
    st = FactoryState(segment="c", refine_count={})
    out = nodes.bump_refine(st)
    assert out["refine_count"]["compose"] == 1
    st2 = FactoryState(segment="c", refine_count={"compose": 1})
    assert nodes.bump_refine(st2)["refine_count"]["compose"] == 2
    # routing: at the bound, escalate rather than loop
    st_max = FactoryState(segment="c", issues=["x"], refine_count={"compose": nodes.MAX_REFINE})
    assert nodes.route_after_compose(st_max) == "escalate"
    st_lo = FactoryState(segment="c", issues=["x"], refine_count={"compose": 0})
    assert nodes.route_after_compose(st_lo) == "bump_refine"
    print("  #4 PASS — counter increments deterministically; escalates at the bound")


def test_5_time_claim_in_title():
    mm = MoneyModel(formula="f", computed=True, headline="x", headline_provenance=["l"],
                    levers=[EconomicLever(name="l", value=1, unit="%", basis="b",
                                          sources=["pmc.ncbi.nlm.nih.gov"], independent=True, geography="EU")])
    story = _coherent_story(mm, title="Recover 10 hours of front-desk time a week")
    issues = gates.gate_coherency(story)
    assert any("title makes" in i for i in issues), "time-recovery claim escaped the title-trace gate!"
    print("  #5 PASS — title-trace catches quantified time/calls claims")


if __name__ == "__main__":
    for t in [test_1_economics_not_overwritten, test_2_every_impact_gated,
              test_3_independence_needs_both, test_4_refine_counter_increments,
              test_5_time_claim_in_title]:
        t()
    print("ALL AMENDMENT TESTS PASS")

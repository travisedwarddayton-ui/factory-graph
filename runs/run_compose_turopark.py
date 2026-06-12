"""Full chain DIAGNOSE → DESIGN → QUANTIFY → COMPOSE on the real Turó Park reviews.

COMPOSE converges the three prior graphs into one PSI ValueStory; the collapsed stage-4
gate (economics-per-impact + coherency + altitude + title-trace) must pass. Also shows
the COMPOSE template is a graph parameter: swap it → different story, same code.
`python runs/run_compose_turopark.py`.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory import nodes  # noqa: E402
from factory.state import FactoryState, FactoryParams, TargetProfile, ComposeTemplate  # noqa: E402
from factory.diagnose import build_diagnose_graph, clinic_frontdesk  # noqa: E402
from run_diagnose_turopark import load_complaints, REVIEWS  # noqa: E402


def build_state(template: ComposeTemplate | None = None) -> FactoryState:
    complaints = load_complaints(REVIEWS)
    clusters = build_diagnose_graph().invoke({"source_ref": REVIEWS, "reviews": complaints, "config": clinic_frontdesk()})["clusters"]
    spec = nodes.design_solution(FactoryState(segment="medical clinics", diagnosis=clusters))["solution_spec"]
    params = FactoryParams(target=TargetProfile())
    if template:
        params.compose = template
    st = FactoryState(segment="medical clinics", client_name="Turó Park",
                      diagnosis=clusters, solution_spec=spec, params=params)
    st.economics = nodes.research_economics(st)["economics"]
    st.value_story = nodes.compose_story(st)["value_story"]
    return st


def show(st: FactoryState) -> list:
    s = st.value_story
    print(f"  title    : {s.title}")
    print(f"             (claims impact → {s.title_claims_impact or '∅ qualitative'})")
    print(f"  PROBLEM  : {s.problems[0].pain}")
    print(f"             evidence: {len(s.problems[0].evidence)} real quotes, e.g. "
          f"“{s.problems[0].evidence[0].content[:70]}…”")
    print(f"  SOLUTION : {s.solutions[0].capability}")
    print(f"  IMPACT   : {s.impacts[0].target}")
    return nodes.eval_compose_stage(st)["issues"]


def main() -> None:
    print("── default template (on the graph) ──")
    st = build_state()
    issues = show(st)
    print(f"  stage-4 gate: {'PASS' if not issues else issues}\n")

    print("── swapped template (qualitative title), SAME code ──")
    alt = ComposeTemplate(title="How {clinic} can recover the patients it's already losing",
                          title_claims_impact="")
    st2 = build_state(alt)
    issues2 = show(st2)
    print(f"  stage-4 gate: {'PASS' if not issues2 else issues2}\n")

    again = build_state()
    idem = again.value_story.title == st.value_story.title
    swapped = st.value_story.title != st2.value_story.title
    print(f"IDEMPOTENT: {'YES' if idem else 'NO'}   "
          f"TEMPLATE-SWAP changes story w/ no code change: {'YES' if swapped else 'NO'}")
    sys.exit(0 if not issues and not issues2 and idem and swapped else 1)


if __name__ == "__main__":
    main()

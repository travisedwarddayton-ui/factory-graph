"""Chain DIAGNOSE → DESIGN → QUANTIFY on the real Turó Park reviews.

Shows QUANTIFY = f(diagnosis, design, target projection), and that swapping the TARGET
params on the graph (estimated → real clinic numbers) changes the quantification with
NO code change — the scale seam. Economics gate must pass; result idempotent per target.
`python runs/run_quantify_turopark.py`.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory import nodes, gates  # noqa: E402
from factory.state import FactoryState, FactoryParams, TargetProfile  # noqa: E402
from factory.diagnose import build_diagnose_graph, clinic_frontdesk  # noqa: E402
from run_diagnose_turopark import load_complaints, REVIEWS  # noqa: E402


def quantify(clusters, spec, target: TargetProfile):
    st = FactoryState(segment="medical clinics", diagnosis=clusters, solution_spec=spec,
                      params=FactoryParams(target=target))
    return nodes.research_economics(st)["economics"]


def main() -> None:
    complaints = load_complaints(REVIEWS)
    clusters = build_diagnose_graph().invoke({"source_ref": REVIEWS, "reviews": complaints, "config": clinic_frontdesk()})["clusters"]
    spec = nodes.design_solution(FactoryState(segment="medical clinics", diagnosis=clusters))["solution_spec"]
    print(f"DIAGNOSE→DESIGN: {len(clusters)} clusters, {len(spec.nodes)}-node spec\n")

    # Target A — estimated (no real clinic numbers): € stays directional
    estimated = TargetProfile()                       # defaults, provided=False
    mm_a = quantify(clusters, spec, estimated)

    # Target B — SAME code, new target params: real clinic numbers provided
    provided = TargetProfile(provided=True, new_patient_inquiries_per_week=40,
                             appts_per_week=120, no_show_baseline_pct=0.18,
                             new_patient_value_eur=350, visit_value_eur=170)
    mm_b = quantify(clusters, spec, provided)

    for tag, mm in [("TARGET A (estimated)", mm_a), ("TARGET B (real numbers provided)", mm_b)]:
        print(f"── {tag}")
        print(f"   headline : {mm.headline}")
        print(f"   levers   : {[(l.name, l.confidence, l.geography) for l in mm.levers]}")
        print(f"   gate     : {'PASS' if not gates.gate_economics(mm, 'EU') else gates.gate_economics(mm,'EU')}")
        print()

    # idempotency per target
    again = quantify(clusters, spec, estimated)
    idem = (again.headline == mm_a.headline
            and [l.sources for l in again.levers] == [l.sources for l in mm_a.levers])
    scaled = mm_a.headline != mm_b.headline and mm_a.annual_value_eur is None and mm_b.annual_value_eur
    print(f"IDEMPOTENT per target: {'YES' if idem else 'NO'}")
    print(f"SCALES with target params (no code change): {'YES' if scaled else 'NO'}")
    sys.exit(0 if idem and scaled else 1)


if __name__ == "__main__":
    main()

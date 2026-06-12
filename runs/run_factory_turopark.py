"""Run the WHOLE factory end-to-end as one compiled LangGraph, on the real reviews.

DIAGNOSE → DESIGN → QUANTIFY → COMPOSE → PRODUCE, every gate live. Writes the output
(the read-scripts for the private + public cuts) to disk and prints the location.
`python runs/run_factory_turopark.py`.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.graph import build_factory_graph  # noqa: E402
from factory.state import FactoryState, FactoryParams, TargetProfile  # noqa: E402

REVIEWS = "/mnt/projects/dev/turopark-reviews/reviews.json"
OUT_DIR = pathlib.Path(__file__).resolve().parent / "output" / "turopark"


def main() -> None:
    initial = FactoryState(
        segment="medical clinics", client_name="Turó Park", source_ref=REVIEWS,
        target_market="EU", params=FactoryParams(target=TargetProfile()),  # estimated → € directional
    )
    graph = build_factory_graph()
    final = graph.invoke(initial.model_dump())

    status = final["status"]
    print(f"factory status: {status}")
    if status == "escalated":
        print("escalation_reason:", final["escalation_reason"])
        sys.exit(1)

    videos = final["videos"]
    story = final["value_story"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    lines = [f"# {story.title}", "",
             "# Factory output — read scripts. Generated end-to-end from 414 real reviews.", ""]
    for v in sorted(videos, key=lambda v: v.cut):
        lines += [f"## {v.cut.upper()} cut  (aspect {v.composition.get('aspect')})", "",
                  v.narration, "", "─" * 60, ""]
    out_file = OUT_DIR / "turopark_factory.read.md"
    out_file.write_text("\n".join(lines))

    print(f"clusters: {len(final['diagnosis'])}  ·  spec nodes: {len(final['solution_spec'].nodes)}  "
          f"·  cuts: {[v.cut for v in videos]}")
    print(f"\nOUTPUT FILE:\n{out_file.resolve()}")


if __name__ == "__main__":
    main()

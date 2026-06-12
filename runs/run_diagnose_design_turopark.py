"""Run step 1 (DIAGNOSE) then step 2 (DESIGN) against the live model on the real reviews.
Writes the DESIGN architecture and prints it. `python runs/run_diagnose_design_turopark.py`.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose import reviews_diagnostics as d  # noqa: E402
from factory.design import architecture_design as ad  # noqa: E402
from run_diagnose_v2_turopark import OpenAICompatLLM, REVIEWS  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent / "output" / "turopark" / "design_v2.json"


def main() -> None:
    raw = json.loads(pathlib.Path(REVIEWS).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    llm = OpenAICompatLLM()

    print("STEP 1 — DIAGNOSE …", flush=True)
    diag = d.diagnose(raw, llm, min_support=3, coverage_floor=0.4)
    print(f"  → {len(diag.pains)} pains; issues: {diag.issues or 'none'}", flush=True)

    print("STEP 2 — DESIGN …", flush=True)
    arch = ad.design(diag, llm)
    OUT.write_text(arch.model_dump_json(indent=2))

    print("\n=== DESIGN OUTPUT (step 2) ===", flush=True)
    print("ASRs:", arch.asrs)
    print("primary QAs:", arch.primary_qas)
    print("patterns:", arch.patterns)
    print("elements:")
    for e in arch.elements:
        tag = "ESCALATE" if e.escalation else "service"
        print(f"  • [{tag}] {e.name} — {e.responsibility}  addresses={e.addresses}")
    print("tactics:", [(t.quality, t.name) for t in arch.tactics])
    print("tradeoffs:", [(t.kind, t.between) for t in arch.tradeoffs])
    print("measures:", [(m.quality, m.fitness) for m in arch.measures])
    print("constraints:", [(c.kind, c.text) for c in arch.constraints])
    print("build/buy/reuse:", arch.build_buy)
    print("GATE issues:", arch.issues or "none")
    print(f"\nOUTPUT FILE:\n{OUT.resolve()}")


if __name__ == "__main__":
    main()

"""DIAGNOSE (live model) → QUANTIFY (economic impact) on the real Turó Park reviews.

Runs QUANTIFY in two modes to show it's general + honest:
  A) no client numbers   → ranked issues + directional + explicit escalation (no fabrication)
  B) example client unit-economics (the per-run input that VARIES per business) → € ranges
`python runs/run_quantify_v2_turopark.py`.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose import reviews_diagnostics as d          # noqa: E402
from factory.quantify import economic_impact as q              # noqa: E402
from run_diagnose_v2_turopark import OpenAICompatLLM, REVIEWS  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent / "output" / "turopark" / "quantify_v2.json"


def show(model: q.ImpactModel, title: str) -> None:
    print(f"\n=== {title} ===")
    print(f"recoverable: {model.recoverable_low_eur}–{model.recoverable_high_eur} EUR/yr | "
          f"problem cost: {model.problem_cost_low_eur}–{model.problem_cost_high_eur} EUR/yr")
    for i in model.issues[:8]:
        rng = (f"{i.low_eur}–{i.high_eur} EUR" if i.low_eur is not None
               else f"(directional; needs {', '.join(i.needs)})")
        print(f"  • [{i.scope:11}] {i.pain_label}  channels={i.channels}  share={i.complaint_share}  → {rng}")
    print(f"  flags: {model.issues_flags or 'none'}")


def main() -> None:
    raw = json.loads(pathlib.Path(REVIEWS).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    llm = OpenAICompatLLM()

    print("DIAGNOSE …", flush=True)
    diag = d.diagnose(raw, llm, min_support=3, coverage_floor=0.4)
    print(f"  → {len(diag.pains)} pains", flush=True)

    print("QUANTIFY (mode A: no client numbers) …", flush=True)
    a = q.quantify_impact(diag, segment="medical clinic", llm=llm)
    show(a, "MODE A — no client data (honest directional + escalation)")

    print("\nQUANTIFY (mode B: EXAMPLE client unit-economics) …", flush=True)
    example_client = q.UnitEconomics(
        provided=True,                       # these are the CLIENT's numbers, supplied per run
        customers_per_year=6000,
        avg_customer_value_eur=120,
        customer_ltv_eur=1500,
        silent_multiplier_low=5, silent_multiplier_high=20,
    )
    b = q.quantify_impact(diag, segment="medical clinic", llm=llm, target=example_client)
    show(b, "MODE B — example client unit-economics (computed € ranges)")

    OUT.write_text(b.model_dump_json(indent=2))
    print(f"\nOUTPUT FILE:\n{OUT.resolve()}")


if __name__ == "__main__":
    main()

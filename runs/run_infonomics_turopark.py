"""DIAGNOSE (live) → QUANTIFY-via-Infonomics on the real Turó Park reviews.

Mode A: no client numbers → IVI/BVI foundational ranking + directional EVI + escalation.
Mode B: example client unit-economics → EVI € ranges.
`python runs/run_infonomics_turopark.py`.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose import reviews_diagnostics as d          # noqa: E402
from factory.quantify import infonomics as q                   # noqa: E402
from run_diagnose_v2_turopark import OpenAICompatLLM, REVIEWS  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent / "output" / "turopark" / "infonomics_v2.json"


def show(m: q.QuantifyModel, title: str) -> None:
    print(f"\n=== {title} ===")
    if m.recoverable_evi_point_eur is not None:
        print(f"recoverable EVI (expected): {m.recoverable_evi_point_eur:,.0f} {m.currency} "
              f"[range {m.recoverable_evi_low_eur:,.0f}–{m.recoverable_evi_high_eur:,.0f}]")
        print(f"  − remediation {m.remediation_cost_eur} → NET: {m.net_recoverable_evi_eur:,.0f} {m.currency}")
    else:
        print("recoverable EVI: directional (no client data)")
    for i in m.issues[:8]:
        evi = (f"EVI~{i.evi_point_eur:,.0f}€ [{i.evi_low_eur:,.0f}–{i.evi_high_eur:,.0f}]"
               if i.evi_point_eur is not None else f"directional (needs {', '.join(i.needs)})")
        print(f"  • [{i.scope:11}] BVI={i.bvi:<6} {i.pain_label[:40]:40} {i.channels} → {evi}")


def main() -> None:
    raw = json.loads(pathlib.Path(REVIEWS).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    llm = OpenAICompatLLM()

    complaints = d.filter_signal(d.ingest(raw))         # reviews for corpus timeliness
    print(f"DIAGNOSE … ({len(complaints)} complaints)", flush=True)
    diag = d.diagnose(raw, llm, min_support=3, coverage_floor=0.4)
    print(f"  → {len(diag.pains)} pains", flush=True)

    print("QUANTIFY mode A (no client data) …", flush=True)
    a = q.quantify(diag, complaints, segment="medical clinic", llm=llm)
    show(a, "MODE A — Infonomics IVI/BVI ranking, EVI directional")
    print(f"  method: {a.method}")
    print(f"  flags: {a.flags}")

    print("\nQUANTIFY mode B (example client unit-economics) …", flush=True)
    client = q.UnitEconomics(provided=True, customers_per_year=6000, avg_customer_value_eur=120,
                             customer_ltv_eur=1500, silent_multiplier_low=5, silent_multiplier_high=20,
                             remediation_cost_eur=15000, horizon_T=3, horizon_t=1)
    b = q.quantify(diag, complaints, segment="medical clinic", llm=llm, target=client)
    show(b, "MODE B — EVI € (client data, 3-yr horizon, −15k remediation)")
    print(f"  flags: {b.flags}")

    OUT.write_text(b.model_dump_json(indent=2))
    print(f"\nOUTPUT FILE:\n{OUT.resolve()}")


if __name__ == "__main__":
    main()

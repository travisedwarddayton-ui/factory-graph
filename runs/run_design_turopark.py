"""Chain DIAGNOSE → DESIGN on the real Turó Park reviews.

Proves the design node ingests every diagnostic and the emitted GraphSpec covers
100% of clusters (gate_design clean), and is idempotent. `python runs/run_design_turopark.py`.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory import nodes, gates  # noqa: E402
from factory.state import FactoryState  # noqa: E402
from factory.diagnose import build_diagnose_graph, clinic_frontdesk  # noqa: E402
from run_diagnose_turopark import load_complaints, REVIEWS  # noqa: E402


def main() -> None:
    # Step 1 — DIAGNOSE (real)
    complaints = load_complaints(REVIEWS)
    diag = build_diagnose_graph().invoke({"source_ref": REVIEWS, "reviews": complaints, "config": clinic_frontdesk()})
    clusters = diag["clusters"]
    print(f"DIAGNOSE → {len(clusters)} clusters: {[c.id for c in clusters]}\n")

    # Step 2 — DESIGN
    state = FactoryState(segment="medical clinics", diagnosis=clusters)
    spec = nodes.design_solution(state)["solution_spec"]

    print(f"DESIGN → GraphSpec '{spec.name}'  ({len(spec.nodes)} nodes, {len(spec.adapters)} adapters)\n")
    print("  pain cluster        → solution node")
    covered = set()
    for c in clusters:
        node = next((n for n in spec.nodes if n.addresses == c.id), None)
        covered.add(c.id) if node else None
        kind = "ESCALATE" if c.scope == "clinical" else "fix"
        print(f"  {c.id:18} → {node.name:22} [{kind}]")
    print("\n  infra nodes (address no single pain):",
          ", ".join(n.name for n in spec.nodes if not n.addresses))

    # Inclusion proof
    missing = {c.id for c in clusters} - covered
    print(f"\nALL DIAGNOSTICS INCLUDED: {'YES' if not missing else 'NO — missing ' + str(missing)}")

    # Gate + idempotency
    gate = gates.gate_design(spec, clusters)
    print(f"eval_design gate: {'PASS' if not gate else gate}")
    spec2 = nodes.design_solution(FactoryState(segment="medical clinics", diagnosis=clusters))["solution_spec"]
    same = [(n.name, n.addresses) for n in spec.nodes] == [(n.name, n.addresses) for n in spec2.nodes]
    print(f"IDEMPOTENT: {'YES' if same else 'NO'}")

    sys.exit(0 if not missing and not gate and same else 1)


if __name__ == "__main__":
    main()

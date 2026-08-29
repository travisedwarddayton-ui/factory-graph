"""DESIGN stage for Lamborghini Miami: grounded diagnosis -> solution architecture.json.
Turns the 2 diagnosed pains into a concrete solution (elements/capabilities that each ADDRESS a
pain). General machine; grounded in the diagnosis. `python runs/run_lambomiami_design.py`.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from factory.diagnose import reviews_diagnostics as d  # noqa: E402
from factory.design import architecture_design as ad  # noqa: E402
from run_diagnose_v2_turopark import OpenAICompatLLM  # noqa: E402

CACHE = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/lambomiami_cache")


def main() -> None:
    diag = d.Diagnosis.model_validate_json((CACHE / "diagnosis.json").read_text())
    arch = ad.design(diag, OpenAICompatLLM())
    (CACHE / "architecture.json").write_text(arch.model_dump_json(indent=2))

    print("=== SOLUTION ARCHITECTURE ===", flush=True)
    print("primary QAs:", getattr(arch, "primary_qas", None))
    print("patterns:", getattr(arch, "patterns", None))
    print("elements (the solution modules):")
    for e in arch.elements:
        tag = "ESCALATE" if getattr(e, "escalation", False) else "service"
        print(f"  • [{tag}] {e.name} — {e.responsibility}  addresses={e.addresses}")
    print("GATE issues:", arch.issues or "none")
    print("OUT:", CACHE / "architecture.json")


if __name__ == "__main__":
    main()

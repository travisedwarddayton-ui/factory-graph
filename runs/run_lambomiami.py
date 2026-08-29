"""Reprocess Lamborghini Miami's raw reviews through the DIAGNOSE stage on the live model,
writing a grounded diagnosis.json into its own cache (mirrors teknon_cache). General machine —
no dealer-specific logic; every pain is grounded in the 271 scraped reviews.
    python runs/run_lambomiami.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from factory.diagnose import reviews_diagnostics as d  # noqa: E402
from run_diagnose_v2_turopark import OpenAICompatLLM  # noqa: E402

REVIEWS = "/mnt/projects/dev/client-research/data/lambomiami/reviews.json"
CACHE = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/lambomiami_cache")
CACHE.mkdir(parents=True, exist_ok=True)


def main() -> None:
    raw = json.loads(pathlib.Path(REVIEWS).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    llm = OpenAICompatLLM()

    # Miami is mostly 5★ (248/271); only ~12 usable complaints. Calibrate the support floor to the
    # complaint-tail volume (pain = 2+ supporting reviews) — still grounded, just not clinic-scale.
    print(f"DIAGNOSE — {len(raw)} raw reviews (thin complaint tail) …", flush=True)
    diag = d.diagnose(raw, llm, min_support=2, coverage_floor=0.25)

    (CACHE / "diagnosis.json").write_text(diag.model_dump_json(indent=2))
    print(f"  → {len(diag.pains)} pains · coverage={diag.coverage} · issues={diag.issues or 'none'}", flush=True)
    for p in sorted(diag.pains, key=lambda x: -x.frequency):
        print(f"  {p.frequency:>3}  sev={p.severity_intensity}  {p.label}", flush=True)
    print("OUT:", CACHE / "diagnosis.json", flush=True)


if __name__ == "__main__":
    main()

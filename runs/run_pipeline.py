"""Run the UNIFIED end-to-end pipeline on real reviews → grounded coherent transcript.
Reuses the cache dir for idempotency (only changed stages recompute). NO fabricated €."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.pipeline import build_pipeline

CACHE = "/mnt/projects/dev/factory-graph/runs/validation/teknon_cache"
init = {
    "source_ref": "/mnt/projects/dev/factory-graph/runs/validation/teknon_reviews.json",
    "segment": "medical clinic", "client_name": "Centro Médico Teknon", "cache_dir": CACHE,
}
print("running unified pipeline (diagnose→evaluate→design→quantify→economics→technical→platform→compose→produce) …", flush=True)
final = build_pipeline().invoke(init, {"recursion_limit": 60})

ev, econ, plat = final["evaluation"], final["economics"], final["platform"]
print("\n===== UNIFIED RUN =====")
print(f"diagnosis pains: {len(final['diagnosis'].pains)}")
print(f"evaluation: complaints={ev.complaint_total} complaint_share={ev.complaint_share} "
      f"severity_mix_index={ev.severity_mix_index} | gate {ev.flags or 'clean'} | money={ev.money}")
print(f"economics (grounded): uplift_pct={econ.uplift_pct} annual_eur={econ.annual_value_eur} "
      f"| headline: {econ.headline}")
print(f"platform: {plat.name} | price={plat.price.label()} | roi={plat.roi_multiple}")
print(f"compose status: {final['status']} | residual: {final['issues']}")
print(f"transcript words: {len(final['transcript'].full_text.split())}")
print(f"\nOUTPUT FILE:\n{final['output_path']}")

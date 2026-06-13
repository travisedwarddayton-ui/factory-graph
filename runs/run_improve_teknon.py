"""Self-improvement loop on the Teknon long-form transcript: objective per-iteration analysis
of human / technical / value, auto-repair the weakest axis, converge or escalate (batched)."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.quantify import infonomics as q
from factory.compose import transcript as tr
from factory.improve import build_improvement_loop
from factory.improve.agent import make_score_fn, make_improve_fn
from run_diagnose_v2_turopark import OpenAICompatLLM

C = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_cache")
diag = d.Diagnosis.model_validate_json((C/"diagnosis.json").read_text())
arch = ad.Architecture.model_validate_json((C/"architecture.json").read_text())
quant = q.QuantifyModel.model_validate_json((C/"quant.json").read_text())
llm = OpenAICompatLLM()

run_fn = lambda: tr.compose_transcript(diag, arch, quant, "medical clinic", llm,
                                       client_name="Centro Médico Teknon", review_total=630)
score_fn = make_score_fn(diag, arch, quant)
improve_fn = make_improve_fn(diag, arch, quant, llm)

print("running self-improvement loop (build transcript → score → improve weakest axis → repeat) …", flush=True)
graph = build_improvement_loop(run_fn, score_fn, improve_fn, max_iters=6, patience=3)
final = graph.invoke({}, {"recursion_limit": 50})

print("\n===== PER-ITERATION OBJECTIVE ANALYSIS =====")
for line in final["log"]:
    print("  " + line)
sc = final["scorecard"]
print(f"\nSTATUS: {final['status']}")
print(f"final axes: {sc.axes}  composite={sc.composite}")
print(f"sub-metrics: {sc.detail}")
if final["status"] == "escalated":
    print(f"BATCHED ESCALATION (only what the loop couldn't lift): {final['blockers']}")
out = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_transcript_improved.md")
out.write_text(final["artifact"].full_text)
print(f"\nwords={final['artifact'].word_count} (~{final['artifact'].minutes_est} min)  OUTPUT: {out}")

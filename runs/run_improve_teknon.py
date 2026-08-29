"""Self-improvement loop on the Teknon long-form transcript: objective per-iteration analysis
of human / technical / value, auto-repair the weakest axis, converge or escalate (batched)."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.design import technical_design as td
from factory.design import platform as pf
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

# domain reference vocabulary so the depth layer names REAL standards, not confabulations
_VOCAB = ["HL7 v2 / FHIR R4 resources for clinical/admin data interchange",
          "a message queue with idempotent consumers + dead-letter for reliable handoffs",
          "RBAC + immutable audit log; PHI encrypted at rest/in transit (GDPR Art.9 special-category)",
          "triage acuity standards (Emergency Severity Index / Manchester Triage)",
          "an append-only event log as the single source of truth for state transitions"]

# DEPTH LAYER: build (and cache) the per-component TDRs the transcript will draw concrete mechanism from
_TDR_CACHE = C / "technical_design.json"
if _TDR_CACHE.exists():
    tech = td.TechnicalDesign.model_validate_json(_TDR_CACHE.read_text())
    print(f"loaded cached technical design ({len(tech.tdrs)} TDRs)", flush=True)
else:
    print("building technical design (generate→refine→verify per component) …", flush=True)
    tech = td.design_technical(diag, arch, quant, "medical clinic", llm, reference_vocab=_VOCAB)
    _TDR_CACHE.write_text(tech.model_dump_json(indent=2))
    print(f"TDRs={len(tech.tdrs)}  flagged={len(tech.flags)}  → {_TDR_CACHE}", flush=True)
    for f in tech.flags:
        print("   ⚠️ " + f, flush=True)

# PLATFORM: unify the components into ONE product. NO fabricated price — must be supplied by the client.
_PLAT_CACHE = C / "platform.json"
_PRICE = pf.Price(model="one-time", amount_eur=None)
if _PLAT_CACHE.exists():
    platform = pf.Platform.model_validate_json(_PLAT_CACHE.read_text())
    platform.price = _PRICE                                  # price is a live knob, not baked into cache
    print(f"loaded cached platform '{platform.name}' ({len(platform.modules)} modules)", flush=True)
else:
    print("synthesizing platform (one product, shared substrate, coherence-gated) …", flush=True)
    platform = pf.synthesize_platform(diag, arch, tech, quant, "medical clinic", llm, price=_PRICE)
    _PLAT_CACHE.write_text(platform.model_dump_json(indent=2))
    print(f"PLATFORM: {platform.name} | price={platform.price.label()} | ROI≈{platform.roi_multiple}x", flush=True)
    print(f"  substrate (shared spine): {platform.substrate}", flush=True)
    for m in platform.modules:
        print(f"  • {m.name}: uses={m.uses} shares_with={m.shares_with}", flush=True)
    if platform.flags:
        print(f"  ⚠️ coherence flags: {platform.flags}", flush=True)

run_fn = lambda: tr.compose_transcript(diag, arch, quant, "medical clinic", llm,
                                       client_name="Centro Médico Teknon", review_total=630,
                                       tech=tech, platform=platform)
score_fn = make_score_fn(diag, arch, quant, tech, platform)
improve_fn = make_improve_fn(diag, arch, quant, llm, tech, platform)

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

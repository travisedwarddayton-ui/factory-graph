"""Full chain DIAGNOSE→DESIGN→QUANTIFY→COMPOSE (live). Caches the slow upstream (diagnosis,
architecture, quant) to JSON so COMPOSE can be re-iterated without re-running DESIGN.
`python runs/run_compose_narrative_turopark.py`  (delete output/turopark/compose_cache to refresh)."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.quantify import infonomics as q
from factory.compose import narrative as comp
from run_diagnose_v2_turopark import OpenAICompatLLM, REVIEWS

CACHE = pathlib.Path(__file__).resolve().parent / "output" / "turopark" / "compose_cache"
CACHE.mkdir(parents=True, exist_ok=True)
llm = OpenAICompatLLM()
client = q.UnitEconomics(provided=True, customers_per_year=6000, avg_customer_value_eur=120,
                         customer_ltv_eur=1500, silent_multiplier_low=5, silent_multiplier_high=20,
                         remediation_cost_eur=15000, horizon_T=3, horizon_t=1)

def cached(name, builder, model_cls):
    f = CACHE / f"{name}.json"
    if f.exists():
        print(f"  [cache] {name}", flush=True); return model_cls.model_validate_json(f.read_text())
    print(f"  [run ] {name} …", flush=True); obj = builder(); f.write_text(obj.model_dump_json()); return obj

raw = json.loads(pathlib.Path(REVIEWS).read_text()); raw = raw if isinstance(raw, list) else raw.get("reviews", [])
complaints = d.filter_signal(d.ingest(raw))
diag = cached("diagnosis", lambda: d.diagnose(raw, llm, min_support=3, coverage_floor=0.4), d.Diagnosis)
arch = cached("architecture", lambda: ad.design_qa(diag, llm), ad.Architecture)
quant = cached("quant", lambda: q.quantify(diag, complaints, "medical clinic", llm, target=client), q.QuantifyModel)

print("\nCOMPOSE (narrative) …", flush=True)
nar = comp.compose_qa(diag, arch, quant, "medical clinic", llm, client_name="Turó Park", top_n=3)
OUT = CACHE.parent / "narrative_v2.json"; OUT.write_text(nar.model_dump_json(indent=2))

print("\n===== NARRATIVE =====")
print("TITLE:", nar.title)
print("HOOK :", nar.hook)
for b in nar.beats:
    print(f"\n• {b.pain_label}  (€{b.impact_point_eur:,.0f}; {b.channels})")
    print(f"    problem : {b.problem}")
    print(f"    quote   : \"{b.evidence[:90]}\"")
    print(f"    solution: {b.solution[:90]}  [{b.solution_element}]")
    print(f"    narration: {b.narration}")
print(f"\nIMPACT: net recoverable €{nar.net_recoverable_eur:,.0f}")
print("CTA  :", nar.cta)
print("escalated (human-handled):", nar.escalated)
print("flags:", nar.flags)
print("hard grounding re-check:", comp.hard_grounding(nar, diag, quant) or "ALL TRUE")
print("\nOUTPUT FILE:", OUT)

"""N=2 VALIDATION — run the UNCHANGED factory chain on a second, real Barcelona clinic
(Centro Médico Teknon). No factory module edited; this is just a per-input invocation.
DIAGNOSE → DESIGN(design_qa) → QUANTIFY → COMPOSE(compose_qa). Caches upstream for resilience."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.quantify import infonomics as q
from factory.compose import narrative as comp
from run_diagnose_v2_turopark import OpenAICompatLLM

REVIEWS = "/mnt/projects/dev/factory-graph/runs/validation/teknon_reviews.json"
CACHE = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_cache"); CACHE.mkdir(parents=True, exist_ok=True)
llm = OpenAICompatLLM()
client = q.UnitEconomics(provided=True, customers_per_year=30000, avg_customer_value_eur=200,
                         customer_ltv_eur=2500, silent_multiplier_low=5, silent_multiplier_high=20,
                         remediation_cost_eur=15000, horizon_T=3, horizon_t=1)

def cached(name, builder, cls):
    f = CACHE / f"{name}.json"
    if f.exists(): print(f"  [cache] {name}", flush=True); return cls.model_validate_json(f.read_text())
    print(f"  [run ] {name} …", flush=True); o = builder(); f.write_text(o.model_dump_json()); return o

raw = json.loads(pathlib.Path(REVIEWS).read_text()); raw = raw if isinstance(raw, list) else raw.get("reviews", [])
complaints = d.filter_signal(d.ingest(raw))
print(f"loaded {len(raw)} reviews → {len(complaints)} complaints", flush=True)
diag = cached("diagnosis", lambda: d.diagnose(raw, llm, min_support=3, coverage_floor=0.4), d.Diagnosis)
print(f"  DIAGNOSE: {len(diag.pains)} pains, coverage {diag.coverage}, gate {diag.issues or 'clean'}", flush=True)
arch = cached("architecture", lambda: ad.design_qa(diag, llm), ad.Architecture)
print(f"  DESIGN: {len(arch.elements)} elements, gate {arch.issues or 'clean'}", flush=True)
quant = cached("quant", lambda: q.quantify(diag, complaints, "medical clinic", llm, target=client), q.QuantifyModel)
nar = comp.compose_qa(diag, arch, quant, "medical clinic", llm, client_name="Centro Médico Teknon", top_n=3)

print("\n===== TEKNON VALIDATION OUTPUT =====")
print("PAINS (derived from Teknon's own reviews):")
for p in diag.pains: print(f"  - [{p.scope}] {p.label} (freq={p.frequency})")
print("\nDESIGN components (pain-driven):")
for e in arch.elements:
    print(f"  • {e.name} {'[ESCALATE]' if e.escalation else ''} → {e.addresses}")
    print(f"      {e.responsibility[:130]}")
print(f"\nQUANTIFY: net recoverable €{quant.net_recoverable_evi_eur:,.0f} | gate {quant.flags and 'flags' or 'clean'}")
print("\nNARRATIVE:")
print(" TITLE:", nar.title); print(" HOOK :", nar.hook)
for b in nar.beats:
    print(f"  • {b.pain_label} (€{b.impact_point_eur:,.0f}): {b.narration}")
    print(f"      quote: \"{b.evidence[:80]}\"")
print(" CTA  :", nar.cta)
print(" flags:", nar.flags)
print(" hard grounding:", comp.hard_grounding(nar, diag, quant) or "ALL TRUE")
# leakage check
blob = nar.model_dump_json().lower()
print("\nLEAKAGE CHECK: 'turó'/'turo' present?", "turó" in blob or "turo park" in blob, "| invariant:", nar.invariant)
nar_path = CACHE.parent / "teknon_narrative.json"; nar_path.write_text(nar.model_dump_json(indent=2))
print("OUTPUT:", nar_path)

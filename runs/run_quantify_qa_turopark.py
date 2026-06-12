"""DIAGNOSE (live) → quantify_qa (consistency-gated) on real Turó Park reviews, Mode B."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from factory.diagnose import reviews_diagnostics as d
from factory.quantify import consistency as C
from factory.quantify.infonomics import UnitEconomics
from run_diagnose_v2_turopark import OpenAICompatLLM, REVIEWS

raw = json.loads(pathlib.Path(REVIEWS).read_text()); raw = raw if isinstance(raw, list) else raw.get("reviews", [])
llm = OpenAICompatLLM()
complaints = d.filter_signal(d.ingest(raw))
diag = d.diagnose(raw, llm, min_support=3, coverage_floor=0.4)
client = UnitEconomics(provided=True, customers_per_year=6000, avg_customer_value_eur=120,
                       customer_ltv_eur=1500, silent_multiplier_low=5, silent_multiplier_high=20,
                       remediation_cost_eur=15000, horizon_T=3, horizon_t=1)
try:
    m = C.quantify_qa(diag, complaints, "medical clinic", llm, target=client, max_attempts=3)
    print(f"QA RESULT: PASSED — {len(m.issues)} issues, net recoverable €{m.net_recoverable_evi_eur:,.0f}")
    print("QA flag:", [f for f in m.flags if 'QA' in f][0])
    print("hard invariants re-checked:", C.hard_invariants(m, diag, client) or "ALL TRUE")
except C.QuantifyConsistencyError as e:
    print("QA RESULT: ESCALATED (hard violation) —"); print(e)

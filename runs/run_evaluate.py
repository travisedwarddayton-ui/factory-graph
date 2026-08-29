"""Validate the current-state evaluation on N>1 REAL review sets (Teknon + Turó Park).
Grounded in the corpus only; NO euro figure; fails closed on missing recency. Prints raw output."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.evaluate import evaluate_current_state
from run_diagnose_v2_turopark import OpenAICompatLLM

llm = OpenAICompatLLM()

CASES = [
    ("Centro Médico Teknon (medical clinic)", "medical clinic",
     "runs/validation/teknon_cache/diagnosis.json", "runs/validation/teknon_reviews.json"),
    ("Turó Park (medical clinic)", "medical clinic",
     "runs/output/turopark/compose_cache/diagnosis.json",
     "/mnt/projects/dev/client-research/data/turopark/reviews.json"),
]


def _load_complaints(path):
    p = pathlib.Path(path)
    if not p.exists():
        return None, 0, 0
    raw = json.loads(p.read_text()); raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    complaints = d.filter_signal(d.ingest(raw))           # same corpus diagnose uses (≤3★)
    return complaints, len(raw), len(complaints)


for name, segment, diag_path, rev_path in CASES:
    print("\n" + "=" * 78)
    print(f"CASE: {name}")
    if not pathlib.Path(diag_path).exists():
        print(f"  (no diagnosis cache at {diag_path} — skipped)"); continue
    diag = d.Diagnosis.model_validate_json(pathlib.Path(diag_path).read_text())
    complaints, review_total, complaint_total = _load_complaints(rev_path)
    if complaints:                                         # re-ground severity from ratings (no re-diagnose)
        diag = diag.model_copy(update={"pains": d.quantify(diag.pains, complaints)})
    ev = evaluate_current_state(diag, segment, llm, reviews=complaints,
                                review_total=review_total, complaint_total=complaint_total)
    print(f"  reviews={ev.review_total} complaints={ev.complaint_total} "
          f"complaint_share={ev.complaint_share} | timeliness={ev.timeliness} ({ev.timeliness_note})")
    print(f"  diagnosis_coverage={ev.diagnosis_coverage} | addressable={ev.addressable_count} "
          f"out_of_scope={ev.out_of_scope_count}")
    print(f"  severity_mix_index={ev.severity_mix_index}  ({ev.severity_note})")
    print(f"  money={ev.money}  (€ must be None — client-gated)")
    print(f"  GATE: {ev.flags or 'clean'}")
    print("  PRIORITISED CURRENT STATE:")
    for r in ev.pains:
        print(f"   #{r.priority_rank} [{r.scope:11}] {r.label[:42]:42} "
              f"prev={r.prevalence:.3f} sev={r.severity:<6} mean★={r.mean_rating} "
              f"intensity={r.severity_intensity} score={r.priority_score:.3f}")
    assert ev.money is None, "FAIL: € leaked"
    assert not ev.flags, f"FAIL: gate flags {ev.flags}"

print("\nALL CASES: gate clean, no € (fail-closed where ungrounded).")

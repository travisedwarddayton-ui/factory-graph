import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.quantify import infonomics as q
from factory.compose import transcript as tr
from run_diagnose_v2_turopark import OpenAICompatLLM
C = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_cache")
diag = d.Diagnosis.model_validate_json((C/"diagnosis.json").read_text())
arch = ad.Architecture.model_validate_json((C/"architecture.json").read_text())
quant = q.QuantifyModel.model_validate_json((C/"quant.json").read_text())
raw = json.loads(pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_reviews.json").read_text())
review_total = raw.get("totalExtracted") or len(raw.get("reviews", []))
t = tr.compose_transcript(diag, arch, quant, "medical clinic", OpenAICompatLLM(),
                          client_name="Centro Médico Teknon", review_total=review_total)
out = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_transcript.md")
out.write_text(t.full_text)
print(f"WORD COUNT: {t.word_count}  ≈ {t.minutes_est} min   sections={len(t.sections)}")
print("flags:", t.flags or "none")
print("="*70)
print(t.full_text)
print("="*70)
print("OUTPUT:", out)

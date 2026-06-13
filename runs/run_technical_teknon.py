import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad, technical_design as td
from factory.quantify import infonomics as q
from run_diagnose_v2_turopark import OpenAICompatLLM
C = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_cache")
diag = d.Diagnosis.model_validate_json((C/"diagnosis.json").read_text())
arch = ad.Architecture.model_validate_json((C/"architecture.json").read_text())
quant = q.QuantifyModel.model_validate_json((C/"quant.json").read_text())
out = td.design_technical(diag, arch, quant, "medical clinic", OpenAICompatLLM())

md = [f"# Technical Design — {out.segment}  (total value ~€{out.total_value_point_eur:,.0f})\n"]
for t in out.tdrs:
    md.append(f"\n---\n## {t.component}")
    md.append(f"**PAINPOINT** ({t.frequency}× across reviews): {', '.join(t.painpoints)}")
    for e in t.evidence: md.append(f"> \"{e[:160]}\"")
    md.append(f"\n**SOLUTION**")
    md.append(f"- **Data model:** {t.data_model}")
    md.append(f"- **Mechanism:** {t.mechanism}")
    md.append(f"- **Interface:** {t.interface}")
    md.append(f"- **Integrations:** {'; '.join(t.integrations)}")
    md.append(f"- **Sequence:** {t.sequence}")
    md.append(f"- **Failure modes:** " + " | ".join(f"{f.failure}→{f.detection}→{f.recovery}" for f in t.failure_modes))
    md.append(f"- **Budgets:** " + "; ".join(f"{b.metric}={b.target}" for b in t.budgets))
    md.append(f"- **Build/Buy:** " + "; ".join(f"{b.part}:{b.decision}({b.tech})" for b in t.build_buy))
    md.append(f"- **Derived requirements:** " + "; ".join(t.derived_requirements))
    md.append(f"\n**VALUE:** ~€{(t.value_eur_point or 0):,.0f}  [range €{(t.value_eur_low or 0):,.0f}–€{(t.value_eur_high or 0):,.0f}] — {t.value_basis}")
    md.append(f"\n**VERIFICATION:** {t.verification}")
    if t.issues: md.append(f"\n⚠️ FLAGS: {t.issues}")
text = "\n".join(md)
p = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/teknon_technical_design.md"); p.write_text(text)
print(text[:200]); print(f"\n... [{len(out.tdrs)} TDRs] ...\nflags: {len(out.flags)} components flagged")
print("OUTPUT:", p)

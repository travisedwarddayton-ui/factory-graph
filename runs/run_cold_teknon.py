"""Panel-gated cold-asset loop with a MEASURED STATUS at the end of every iteration:
3 axis scores + each buyer-persona verdict + converged flag, so convergence is measurable."""
import json, pathlib, sys
sys.path.insert(0,'src'); sys.path.insert(0,'runs')
from factory.diagnose import reviews_diagnostics as d
from factory.design import architecture_design as ad
from factory.quantify import infonomics as q
from factory.compose.cold import compose_cold
from factory.improve.panel import panel, PERSONAS
from factory.improve.scorecard import score_human, score_technical, score_value
from factory.improve.agent import _terms, _allowed_eur
from run_diagnose_v2_turopark import OpenAICompatLLM

C=pathlib.Path('runs/validation/teknon_cache')
diag=d.Diagnosis.model_validate_json((C/'diagnosis.json').read_text())
arch=ad.Architecture.model_validate_json((C/'architecture.json').read_text())
quant=q.QuantifyModel.model_validate_json((C/'quant.json').read_text())
llm=OpenAICompatLLM()
ctx="COLD outreach; business NOT named (anonymous private clinic); recipient did not ask for this."
expected=[t for e in arch.elements if not e.escalation for t in _terms(e.responsibility)]
findings=[p.finding for p in diag.pains if p.scope=='addressable']
allowed=_allowed_eur(quant)

statuses=[]; guidance=""; final=None
for it in range(1,6):
    text=compose_cold(diag,quant,"private medical clinic",llm,guidance)
    h,_=score_human(text); t,_=score_technical(text,expected); v,_=score_value(text,findings,allowed)
    objs=panel(text,ctx,llm)
    rejected={o.split(']')[0].strip('[ ') for o in objs}
    verdict={r:("REJECT" if r in rejected else "PASS") for r in PERSONAS}
    converged=len(objs)==0
    st={"iter":it,"words":len(text.split()),"human":h,"technical":t,"value":v,
        "panel":verdict,"objections":len(objs),"converged":converged}
    statuses.append(st); final=text
    pv=" ".join(f"{k}={'✓' if verdict[k]=='PASS' else '✗'}" for k in PERSONAS)
    print(f"STATUS iter {it}: human={h:>4} tech={t:>4} value={v:>4} | panel {pv} | obj={len(objs)} | converged={converged}", flush=True)
    for o in objs: print("        ↳ "+o[:140])
    if converged: break
    guidance="\n".join("- "+o for o in objs)

pathlib.Path('runs/validation/teknon_cold.md').write_text(final)
pathlib.Path('runs/validation/teknon_cold_status.json').write_text(json.dumps(statuses,indent=2))
print(f"\nFINAL: {'CONVERGED' if statuses[-1]['converged'] else 'ESCALATED'} after {len(statuses)} iters")
print("status log -> runs/validation/teknon_cold_status.json ; asset -> runs/validation/teknon_cold.md")

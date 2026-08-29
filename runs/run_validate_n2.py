"""N>1 validation of the unified pipeline on two real review sets. Runs each end-to-end and
analyses the outfile against the fix targets: jargon(allow brand)=0, € fail-closed, economics
%-consistent, word budget, ≥1 quote/capability, converged. Honest: both are clinics — this
validates the composer/voice/gates/economics-integrity machinery generalises across inputs;
cross-DOMAIN generality is still limited by the clinic-specific economics engine (flagged)."""
import json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from factory.pipeline import build_pipeline
from factory import voice

CASES = [
    ("Centro Médico Teknon", "medical clinic",
     "/mnt/projects/dev/factory-graph/runs/validation/teknon_reviews.json",
     "/mnt/projects/dev/factory-graph/runs/validation/teknon_cache"),
    ("Turó Park", "medical clinic",
     "/mnt/projects/dev/turopark-reviews/reviews.json",
     "/mnt/projects/dev/factory-graph/runs/validation/turopark_cache"),
]

g = build_pipeline()
for name, seg, src, cache in CASES:
    print("\n" + "=" * 80 + f"\nCASE: {name}", flush=True)
    final = g.invoke({"source_ref": src, "segment": seg, "client_name": name, "cache_dir": cache},
                     {"recursion_limit": 60})
    t = final["transcript"]; text = t.full_text
    plat, econ, ev = final["platform"], final["economics"], final["evaluation"]
    allow = {plat.name}
    caps = [s for s in t.sections if s.id.startswith("case_")]
    quoted_caps = sum(1 for s in caps if re.search(r'[“"][^”"]{8,}[”"]', s.voice or ""))
    up_str = f"{round((econ.uplift_pct or 0)*100)}%"
    print(f"  status: {final['status']} | words: {len(text.split())} (budget 2100) | sections {len(t.sections)}")
    print(f"  JARGON (allow brand): {voice.violations(text, allow=allow)[:6] or 'NONE'}")
    print(f"  EURO figures: {re.findall(r'€[0-9][0-9.,]*', text) or 'NONE'} | money(eval): {ev.money}")
    print(f"  ECONOMICS: uplift {up_str} stated={up_str in text} | 'percentage point' misuse: "
          f"{bool(re.search(r'percentage[- ]point', text, re.I))} | € withheld: {econ.annual_value_eur is None}")
    print(f"  QUOTES: capabilities with a verbatim quote = {quoted_caps}/{len(caps)}")
    print(f"  COHERENCE: '{plat.name}' x{text.lower().count(plat.name.lower())} | "
          f"evaluation severity_mix={ev.severity_mix_index} gate={ev.flags or 'clean'}")
    print(f"  residual: {final['issues'] or 'none'}")
    out = pathlib.Path(cache) / "unified_transcript.md"
    print(f"  OUTPUT: {out}")
print("\nN>1 validation complete.")

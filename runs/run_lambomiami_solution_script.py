"""Compose a ~3-minute to-camera SOLUTION script for Lamborghini Miami: lead with the system
to build, each module tied to the real complaint it fixes. Grounded in architecture.json (the
solution) + diagnosis.json (the verbatim evidence). No fabricated money — engineering substance.
    python runs/run_lambomiami_solution_script.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_diagnose_v2_turopark import OpenAICompatLLM  # noqa: E402

CACHE = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/lambomiami_cache")
OUT = CACHE / "solution_script_3min.md"
CLIENT = "Lamborghini Miami"

diag = json.loads((CACHE / "diagnosis.json").read_text())
arch = json.loads((CACHE / "architecture.json").read_text())

# map each diagnosed pain -> its verbatim quotes
pain_quotes = {p["label"]: (p.get("quotes") or []) for p in diag["pains"]}

modules = []
for e in arch["elements"]:
    addressed = e.get("addresses", []) or []
    ev = []
    for lbl in addressed:
        ev += pain_quotes.get(lbl, [])
    quotes = "; ".join(f'"{q}"' for q in ev[:2])
    modules.append(f"- MODULE: {e['name']}\n  Fixes: {', '.join(addressed)}\n  Does: {e['responsibility']}\n  Real complaint it answers: {quotes}")
mods_block = "\n".join(modules)

SYSTEM = (
    "You write a spoken, to-camera SOLUTION pitch for a value-led AI operations consultant. "
    "Voice: assertive, anti-hype, value-first, respectful of an already-excellent business. "
    "This video is about the FIX, not the problem — spend most of the time on the system being built. "
    "HARD RULES: use ONLY the pinned modules and quotes — never invent statistics, money, or quotes. "
    "Quote at least one real customer line WORD-FOR-WORD. Do NOT state any dollar/euro figure. "
    "Plain language, no jargon, no version numbers. ~450 spoken words (~3 min at 150 wpm). "
    "Add short [BRACKETED] cues where each solution module's diagram appears on screen."
)
USER = f"""CLIENT: {CLIENT} (luxury automotive dealership & service).
CONTEXT (one sentence only): they are overwhelmingly loved — but a few high-value buyers walk over two
fixable things. This video shows the SYSTEM that fixes them.

THE SOLUTION TO PRESENT (these are the only modules; each maps to a real complaint):
{mods_block}

Write the ~3-minute SOLUTION script. Arc:
1. One-sentence frame: you're great; here's the system that closes the two gaps.
2. For EACH module: name it in plain language, state the real complaint it answers (quote one verbatim),
   then describe how the module makes that failure impossible going forward. [diagram cue per module]
3. Tie the modules together: one connected front-desk + service-transparency layer over the whole journey.
4. Close: assured, value-first — this protects the reputation the cars already earned.
"""

script = OpenAICompatLLM().complete(SYSTEM, USER)
OUT.write_text(script)
words = len(script.split())
print(f"WORDS: {words}  (~{words/150:.1f} min)\nOUT: {OUT}\n" + "=" * 70)
print(script)

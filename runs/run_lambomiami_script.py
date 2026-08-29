"""Compose a ~3-minute to-camera script for Lamborghini Miami, grounded STRICTLY in the
diagnosis (real pains + verbatim customer quotes). Honest arc: they are overwhelmingly loved,
here is the small specific leak, here is the fix. No invented numbers, no invented quotes.
    python runs/run_lambomiami_script.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_diagnose_v2_turopark import OpenAICompatLLM  # noqa: E402

CACHE = pathlib.Path("/mnt/projects/dev/factory-graph/runs/validation/lambomiami_cache")
OUT = CACHE / "script_3min.md"

CLIENT = "Lamborghini Miami"
TOTAL_REVIEWS = 271
FIVE_STAR = 248
COMPLAINTS = 12

diag = json.loads((CACHE / "diagnosis.json").read_text())
pains = []
for p in diag["pains"]:
    quotes = "; ".join(f'"{q}"' for q in (p.get("quotes") or [])[:3])
    pains.append(f"- {p['label']} (mean {p.get('mean_rating')}★): {p.get('finding','')}\n  Verbatim: {quotes}")
pinned = "\n".join(pains)

SYSTEM = (
    "You write a spoken, to-camera script for a value-led AI operations consultant. "
    "Voice: assertive, anti-hype, value-first, credible — never salesy or hyperbolic. "
    "He leads with the truth and respects the business. HARD RULES: "
    "use ONLY the pinned facts and quotes below — never invent statistics, money figures, or quotes. "
    "Include at least one verbatim customer quote WORD-FOR-WORD in quotation marks. "
    "Do NOT claim a specific dollar/euro loss — speak about it as risk at this price point, qualitatively. "
    "No version numbers, no jargon. Target ~450 spoken words (~3 minutes at 150 wpm). "
    "Output the script as spoken paragraphs with short [BRACKETED] stage/diagram cues where the Pareto chart appears."
)
USER = f"""CLIENT: {CLIENT} (luxury automotive dealership & service)
PINNED FACTS (the only numbers you may use):
- {TOTAL_REVIEWS} customer reviews analyzed; {FIVE_STAR} are 5-star. The operation is overwhelmingly loved.
- Only {COMPLAINTS} usable complaints exist — but they cluster into 2 recurring, fixable themes.
- These are six- and seven-figure cars; one mistreated buyer who walks is a very expensive loss.

THE 2 GROUNDED THEMES (with verbatim customer words):
{pinned}

Write the ~3-minute to-camera script. Arc:
1. Open with the truth: they are excellent, the cars and most of the experience earn real praise.
2. The turn: the few unhappy customers all describe the SAME two things — name them, and read one verbatim quote for each.
3. Why it matters at THIS price point (qualitative risk, not a fabricated figure).
4. The fix in plain language: a front-desk + service-transparency layer so no walk-in is ignored and every estimate/status is captured and communicated.
5. Close: assured, respectful, value-first.
"""

llm = OpenAICompatLLM()
script = llm.complete(SYSTEM, USER)
OUT.write_text(script)
words = len(script.split())
print(f"WORDS: {words}  (~{words/150:.1f} min)\nOUT: {OUT}\n" + "=" * 70)
print(script)

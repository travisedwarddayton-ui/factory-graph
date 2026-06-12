"""Run the GENERAL reviews-diagnostics module against the live local model on the real
Turó Park reviews. The LLMClient is injected here (outside the factory core).
Writes the diagnosis to disk and prints the path. `python runs/run_diagnose_v2_turopark.py`.
"""

import json
import pathlib
import sys

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose import reviews_diagnostics as d  # noqa: E402

REVIEWS = "/mnt/projects/dev/turopark-reviews/reviews.json"
OUT = pathlib.Path(__file__).resolve().parent / "output" / "turopark" / "diagnose_v2.json"
BASE, MODEL = "http://localhost:8000/v1", "qwen3-30b"


class OpenAICompatLLM:
    """Injected dependency — any OpenAI-compatible endpoint. temperature 0 for determinism."""

    def complete(self, system: str, user: str) -> str:
        resp = requests.post(f"{BASE}/chat/completions", timeout=600, json={
            "model": MODEL, "temperature": 0, "max_tokens": 5000,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        })
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


def main() -> None:
    raw = json.loads(pathlib.Path(REVIEWS).read_text())
    raw = raw if isinstance(raw, list) else raw.get("reviews", [])
    print(f"loaded {len(raw)} raw reviews; running diagnose() against {MODEL} …")

    diag = d.diagnose(raw, OpenAICompatLLM(), min_support=3, coverage_floor=0.4)

    OUT.write_text(diag.model_dump_json(indent=2))
    print(f"\npains: {len(diag.pains)}  coverage: {diag.coverage}  issues: {diag.issues or 'none'}")
    for p in diag.pains:
        print(f"  • [{p.scope:11}] {p.label}  (freq={p.frequency}, sev={p.severity})  → \"{p.finding}\"")
    print(f"\nOUTPUT FILE:\n{OUT.resolve()}")


if __name__ == "__main__":
    main()

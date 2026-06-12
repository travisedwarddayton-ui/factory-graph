"""Run the DIAGNOSE sub-graph on the real 414 Turó Park reviews.

Proves step 1 is a real, running LangGraph and is idempotent (runs twice -> identical
hash + identical clusters). `python runs/run_diagnose_turopark.py`.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.diagnose import build_diagnose_graph, clinic_frontdesk  # noqa: E402

REVIEWS = "/mnt/projects/dev/turopark-reviews/reviews.json"
_OWNER_HINTS = ("feedback@turoparkclin", "turoparkclin", "we are sorry to hear",
                "we would love to hear", "thank you for your review")


def load_complaints(path: str) -> list[dict]:
    raw = json.loads(pathlib.Path(path).read_text())
    rows = raw if isinstance(raw, list) else raw.get("reviews", raw.get("data", []))
    out = []
    for r in rows:
        text = (r.get("text") or "").strip()
        if not text:
            continue
        try:
            rating = int(float(str(r.get("rating", "")).replace("★", "").strip()))
        except ValueError:
            continue
        low = text.lower()
        if any(h in low for h in _OWNER_HINTS):        # drop clinic's own replies
            continue
        if rating <= 3:                                 # complaint corpus
            out.append({"rating": rating, "text": text, "date": r.get("date", "")})
    return out


def fingerprint(result) -> tuple:
    return (result["content_hash"], result["coverage"],
            tuple((c.id, c.frequency, tuple(e.content for e in c.evidence))
                  for c in result["clusters"]))


def main() -> None:
    complaints = load_complaints(REVIEWS)
    print(f"loaded {len(complaints)} complaints (rating<=3, owner-replies removed) from 414 reviews\n")

    graph = build_diagnose_graph()
    inp = {"source_ref": REVIEWS, "reviews": complaints, "config": clinic_frontdesk()}
    r1 = graph.invoke(inp)

    print(f"content_hash: {r1['content_hash']}   coverage: {r1['coverage']}")
    print(f"clusters ({len(r1['clusters'])}):\n")
    for c in r1["clusters"]:
        tag = "" if c.scope == "operational" else "  [CLINICAL — escalate, not our lane]"
        print(f"  • {c.id:16} freq={c.frequency:<3} severity={c.severity:<6}{tag}")
        print(f"      e.g. “{c.evidence[0].content[:90]}…”")
    if r1["issues"]:
        print("\nissues:", r1["issues"])

    # idempotency: run again, compare
    r2 = build_diagnose_graph().invoke(inp)
    same = fingerprint(r1) == fingerprint(r2)
    print(f"\nIDEMPOTENT: {'YES — identical hash + clusters on re-run' if same else 'NO'}")
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()

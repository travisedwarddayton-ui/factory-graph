"""Deterministic complaint loader — reviews JSON → filtered complaint corpus.

Lives in the package (not a runner) so the factory's diagnose node can use it.
"""

from __future__ import annotations

import json
import pathlib

_OWNER_HINTS = ("feedback@turoparkclin", "turoparkclin", "we are sorry to hear",
                "we would love to hear", "thank you for your review")


def load_complaints(path: str, max_rating: int = 3) -> list[dict]:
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
        if any(h in text.lower() for h in _OWNER_HINTS):
            continue
        if rating <= max_rating:
            out.append({"rating": rating, "text": text, "date": r.get("date", "")})
    return out

"""Google-reviews diagnostics — GENERAL. No segment, no taxonomy, no lexicons.

The pains are DERIVED from whatever corpus is passed in, by an injected LLM client
(the factory depends on the abstraction, not on a model or hand-authored categories).
Everything around the generative step is deterministic: filtering, a grounding guard
that drops any quote not verbatim in the corpus, quantification, the gate, and caching.

Each constituent part is one single-purpose function; `diagnose()` wires them.
Status: implemented + imports clean. The generative path needs a live LLMClient
injected to run — it has NOT been run against a model yet (no green theater).
"""

from __future__ import annotations

import hashlib
import json
from typing import MutableMapping, Protocol

from pydantic import BaseModel, Field


# ── injected dependency: any OpenAI-compatible/local model implements this ──────────
class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str:  # returns model text (expected JSON)
        ...


# ── output contract (part 11) ───────────────────────────────────────────────────────
class Review(BaseModel):
    rating: int
    text: str
    date: str = ""
    lang: str = "und"


class Pain(BaseModel):
    label: str                     # emergent, derived from the corpus
    finding: str                   # one consultant-style line (part 8)
    severity: str = "medium"       # low | medium | high — GROUNDED in supporting-review ratings (part 6)
    scope: str = "addressable"     # addressable | out_of_scope (part 7)
    quotes: list[str] = Field(default_factory=list)   # verbatim, grounded (part 5)
    frequency: int = 0             # distinct supporting reviews (part 6)
    mean_rating: float | None = None        # mean star rating of supporting reviews (None = ungrounded)
    severity_intensity: float | None = None  # (3 − mean_rating)/2 ∈ [0,1]; dissatisfaction intensity


class Diagnosis(BaseModel):
    pains: list[Pain] = Field(default_factory=list)
    coverage: float = 0.0
    content_hash: str = ""
    issues: list[str] = Field(default_factory=list)


_SEVERITIES = {"low", "medium", "high"}
_SCOPES = {"addressable", "out_of_scope"}
_OWNER_HINTS = ("we are sorry to hear", "we would love to hear", "thank you for your review",
                "please contact us", "reach out to us at")


def _norm(s: str) -> str:
    return " ".join(s.split()).lower()


# ── part 1: ingest ───────────────────────────────────────────────────────────────────
def ingest(raw: list[dict]) -> list[Review]:
    """Normalize raw Google-review records to the canonical shape."""
    out: list[Review] = []
    for r in raw:
        text = (r.get("text") or "").strip()
        if not text:
            continue
        try:
            rating = int(float(str(r.get("rating", "")).replace("★", "").strip()))
        except (TypeError, ValueError):
            continue
        out.append(Review(rating=rating, text=text, date=str(r.get("date", "")),
                          lang=str(r.get("lang", "und"))))
    return out


# ── part 2: filter to signal ──────────────────────────────────────────────────────────
def filter_signal(reviews: list[Review], max_rating: int = 3) -> list[Review]:
    """Keep complaints (low rating), drop owner replies, dedupe by text."""
    seen, kept = set(), []
    for r in reviews:
        low = r.text.lower()
        if any(h in low for h in _OWNER_HINTS):
            continue
        if r.rating > max_rating:
            continue
        key = _norm(r.text)
        if key in seen:
            continue
        seen.add(key)
        kept.append(r)
    return kept


# ── part 3: language ──────────────────────────────────────────────────────────────────
def detect_language(reviews: list[Review], llm: LLMClient | None = None) -> list[Review]:
    """Tag language. The downstream derivation is language-agnostic, so this is advisory;
    a real impl can batch-ask the llm. Left as a no-op tag when no client is given."""
    return reviews


# ── part 10: determinism ──────────────────────────────────────────────────────────────
def content_hash(reviews: list[Review]) -> str:
    blob = "\n".join(f"{r.rating}|{_norm(r.text)}" for r in sorted(reviews, key=lambda r: _norm(r.text)))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ── part 4: pain derivation (GENERATIVE — the only "intelligence", and it's injected) ──
_DERIVE_SYSTEM = (
    "You are a business analyst. You are given customer reviews for ONE business. "
    "Derive the recurring problems they describe — ONLY what is in the reviews, never invented. "
    "Return STRICT JSON: a list of objects with keys: label (short), finding (one consultant-style "
    "sentence a person would say, e.g. 'patients wait 30+ minutes'), severity (low|medium|high), "
    "scope ('addressable' if an operational/front-desk/process fix could solve it, 'out_of_scope' if "
    "it's about the core professional service itself), and quotes (a list of SHORT VERBATIM excerpts "
    "copied exactly from the reviews that evidence this problem). No prose outside the JSON."
)


def _parse_json(raw: str):
    """Tolerate code fences / preamble around the JSON."""
    s = raw.strip()
    if s.startswith("```"):
        s = s.strip("`")
        nl = s.find("\n")
        s = s[nl + 1:] if nl != -1 else s
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        for op, cl in (("[", "]"), ("{", "}")):
            i, j = s.find(op), s.rfind(cl)
            if i != -1 and j > i:
                try:
                    return json.loads(s[i:j + 1])
                except json.JSONDecodeError:
                    continue
        salvaged = _salvage_array(s)   # truncated (max_tokens) → recover complete objects
        if salvaged is not None:
            return salvaged
        raise


def _salvage_array(s: str):
    """Recover the complete leading objects of a truncated JSON array (model hit max_tokens
    mid-stream). Returns the objects that fully serialized; the incomplete tail is dropped."""
    i = s.find("[")
    if i == -1:
        return None
    objs, depth, start, instr, esc = [], 0, None, False, False
    for k in range(i + 1, len(s)):
        c = s[k]
        if instr:
            esc = (c == "\\" and not esc)
            if c == '"' and not esc:
                instr = False
            continue
        if c == '"':
            instr = True
        elif c == "{":
            if depth == 0:
                start = k
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    objs.append(json.loads(s[start:k + 1]))
                except json.JSONDecodeError:
                    pass
                start = None
    return objs or None


def _as_pain_list(data) -> list[dict]:
    """The model may return a bare list OR an object wrapping the list. Find the list of objects."""
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        data = lists[0] if lists else []
    return [it for it in data if isinstance(it, dict)]


def derive_pains(reviews: list[Review], llm: LLMClient, batch_size: int = 30) -> list[Pain]:
    """Surface the corpus's own pains (no preset categories), MAP-REDUCE over batches:

    A single call over the whole corpus makes the JSON output unbounded — it overran
    max_tokens and truncated. Batching bounds per-call output AND lets the corpus scale
    past one context window (the 10k-review case). map = derive per batch; reduce = merge
    by normalized label, unioning quotes. Deterministic: fixed order in, fixed order out.
    """
    batches = [reviews[i:i + batch_size] for i in range(0, len(reviews), batch_size)]
    merged: dict[str, Pain] = {}
    for batch in batches:
        corpus = "\n".join(f"- ({r.rating}★) {r.text}" for r in batch)
        items = _as_pain_list(_parse_json(llm.complete(_DERIVE_SYSTEM, corpus)))
        for it in items:
            label = str(it.get("label", "")).strip()
            if not label:
                continue
            quotes = [str(q).strip() for q in it.get("quotes", []) if str(q).strip()]
            key = _norm(label)
            if key in merged:                       # reduce: same pain seen in another batch
                prev = merged[key]
                merged[key] = prev.model_copy(update={
                    "quotes": list(dict.fromkeys(prev.quotes + quotes))})
            else:
                merged[key] = Pain(
                    label=label,
                    finding=str(it.get("finding", "")).strip(),
                    severity=str(it.get("severity", "medium")).lower(),
                    scope=str(it.get("scope", "addressable")).lower(),
                    quotes=quotes,
                )
    return list(merged.values())


# ── part 4b: semantic dedup (REDUCE) — collapse same-pain-different-label across batches ──
_MERGE_SYSTEM = (
    "You are given NUMBERED problem labels derived from customer reviews of ONE business. Some "
    "describe the SAME underlying problem in different words (e.g. 'rude staff' and 'unprofessional "
    "reception'; 'no refund' and 'refund never processed'). Group true duplicates/synonyms together; "
    "keep genuinely distinct problems separate. Return STRICT JSON: a list of "
    "{canonical_label, canonical_finding, members:[indices]} where `members` are the INTEGER indices "
    "of the grouped items. EVERY index must appear in exactly one group. canonical_finding is one "
    "consultant-style sentence. No prose outside the JSON."
)
_SEV_RANK = {"low": 0, "medium": 1, "high": 2}


def merge_synonyms(pains: list[Pain], llm: LLMClient) -> list[Pain]:
    """Collapse semantically-equivalent pains (the map step names the same pain differently per
    batch; exact-label merge can't see that). Members are matched back by INDEX, not by label
    string — the model echoes integer indices reliably, labels it does not. Unions quotes so the
    later frequency recompute counts each review ONCE (kills the double-count). Never drops a pain:
    any index the model fails to place survives as its own cluster."""
    if len(pains) <= 1:
        return pains
    listing = "\n".join(f"{i}: {p.label} — {p.finding}" for i, p in enumerate(pains))
    groups = _as_pain_list(_parse_json(llm.complete(_MERGE_SYSTEM, listing)))
    merged: list[Pain] = []
    claimed: set[int] = set()
    for g in groups:
        idxs: list[int] = []
        for x in g.get("members", []):
            try:
                i = int(x)
            except (TypeError, ValueError):
                continue
            if 0 <= i < len(pains) and i not in claimed:
                idxs.append(i)
        if not idxs:
            continue
        claimed.update(idxs)
        members = [pains[i] for i in idxs]
        rep = max(members, key=lambda m: len(m.quotes))         # most-evidenced member
        sev = max((m.severity for m in members), key=lambda s: _SEV_RANK.get(s, 1))
        merged.append(Pain(
            label=(str(g.get("canonical_label", "")).strip() or rep.label),
            finding=(str(g.get("canonical_finding", "")).strip() or rep.finding),
            severity=sev, scope=rep.scope,
            quotes=list(dict.fromkeys(q for m in members for q in m.quotes)),
        ))
    for i, p in enumerate(pains):                               # safety: never drop an unplaced pain
        if i not in claimed:
            merged.append(p)
    return merged


def merge_to_fixpoint(pains: list[Pain], llm: LLMClient, max_passes: int = 4) -> list[Pain]:
    """Iterate merge_synonyms until it stops reducing. One pass under-merges a large list
    (the model misses cross-pairs among 40+ items); each pass re-clusters the now-fewer
    canonical labels and catches more. Merge is monotonic (never grows the count), so this
    converges. Found necessary by the Teknon N=2 run (460 complaints → 38 pains in one pass)."""
    for _ in range(max_passes):
        before = len(pains)
        if before <= 1:
            break
        pains = merge_synonyms(pains, llm)
        if len(pains) >= before:                                # no further reduction → stable
            break
    return pains


# ── part 5: grounding guard (anti-hallucination — drop any quote not really in the corpus) ──
def ground(pains: list[Pain], reviews: list[Review]) -> list[Pain]:
    corpus = [_norm(r.text) for r in reviews]
    grounded: list[Pain] = []
    for p in pains:
        verified = [q for q in p.quotes if any(_norm(q) in c for c in corpus)]
        if verified:                       # a pain with no real quote is dropped, not kept
            grounded.append(p.model_copy(update={"quotes": verified}))
    return grounded


# ── part 6: quantify ──────────────────────────────────────────────────────────────────
def quantify(pains: list[Pain], reviews: list[Review]) -> list[Pain]:
    """Frequency AND severity, both GROUNDED in the corpus. A review supports a pain if it contains
    any of the pain's quotes; severity is derived from the star ratings of those supporting reviews
    (1★ = most severe), NOT from the LLM's label and NOT from the cluster max-aggregation. Ratings
    are in the complaint band [1,3] (diagnose filters ≤3★), so intensity = (3 − mean)/2 ∈ [0,1]."""
    corpus = [(_norm(r.text), r.rating) for r in reviews]
    out: list[Pain] = []
    for p in pains:
        nq = [_norm(q) for q in p.quotes]
        supporting = [rating for (c, rating) in corpus if any(q in c for q in nq)]
        freq = len(supporting)
        ratings = [r for r in supporting if isinstance(r, int) and 0 <= r <= 5]
        if ratings:                                          # grounded severity
            mean_rating = round(sum(ratings) / len(ratings), 3)
            intensity = round(max(0.0, min(1.0, (3.0 - mean_rating) / 2.0)), 4)   # 1★→1.0, 3★→0.0
            sev = "high" if mean_rating <= 1.5 else "medium" if mean_rating <= 2.3 else "low"
        else:                                                # no rated support → fail closed (flag via None)
            mean_rating, intensity = None, None
            sev = p.severity if p.severity in _SEVERITIES else "medium"
        out.append(p.model_copy(update={"frequency": freq, "severity": sev,
                                        "mean_rating": mean_rating, "severity_intensity": intensity}))
    return sorted(out, key=lambda p: -p.frequency)


# ── part 7: scope (validate the model's call; don't author it) ─────────────────────────
def annotate_scope(pains: list[Pain]) -> list[Pain]:
    return [p.model_copy(update={"scope": p.scope if p.scope in _SCOPES else "addressable"})
            for p in pains]


# ── part 8: findings (ensure each pain has a crisp statement) ──────────────────────────
def ensure_findings(pains: list[Pain]) -> list[Pain]:
    return [p if p.finding else p.model_copy(update={"finding": p.label}) for p in pains]


# ── part 9: evaluate / gate ────────────────────────────────────────────────────────────
def evaluate(pains: list[Pain], reviews: list[Review],
             min_support: int = 3, coverage_floor: float = 0.5) -> list[str]:
    issues: list[str] = []
    if not any(p.scope == "addressable" and p.frequency >= min_support for p in pains):
        issues.append("DIAGNOSE: no addressable pain above the support floor")
    corpus = [_norm(r.text) for r in reviews]
    covered = sum(1 for c in corpus if any(_norm(q) in c for p in pains for q in p.quotes))
    coverage = covered / len(reviews) if reviews else 0.0
    if coverage < coverage_floor:
        issues.append(f"DIAGNOSE: coverage {coverage:.2f} below floor {coverage_floor}")
    return issues


# ── orchestrator: wire the parts ───────────────────────────────────────────────────────
def diagnose(raw_reviews: list[dict], llm: LLMClient,
             cache: MutableMapping[str, Diagnosis] | None = None,
             min_support: int = 3, coverage_floor: float = 0.5) -> Diagnosis:
    reviews = detect_language(filter_signal(ingest(raw_reviews)), llm)
    h = content_hash(reviews)
    if cache is not None and h in cache:          # idempotency
        return cache[h]

    pains = merge_to_fixpoint(derive_pains(reviews, llm), llm)   # dedup to a fixpoint (scale)
    pains = quantify(ground(pains, reviews), reviews)            # ground + compute frequency
    pains = [p for p in pains if p.frequency >= min_support]     # prune below-support junk (singletons)
    pains = ensure_findings(annotate_scope(pains))
    covered = sum(1 for r in reviews
                  if any(_norm(q) in _norm(r.text) for p in pains for q in p.quotes))
    diag = Diagnosis(
        pains=pains,
        coverage=round(covered / len(reviews), 3) if reviews else 0.0,
        content_hash=h,
        issues=evaluate(pains, reviews, min_support, coverage_floor),
    )
    if cache is not None:
        cache[h] = diag
    return diag

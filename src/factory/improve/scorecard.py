"""Objective per-iteration quality analysis — 3 axes, transparent sub-metrics (not a black box):
sounds-human, technical-depth, business-value (measured & provable). Deterministic proxies."""
from __future__ import annotations
import re
from pydantic import BaseModel, Field
from ..diagnose.reviews_diagnostics import _norm

_HYPE = ("revolutioniz", "seamless", "cutting-edge", "cutting edge", "leverage", "synergy",
         "game-chang", "game chang", "unlock", "empower", "world-class", "transformative",
         "real impact", "real results", "best-in-class", "next-gen", "paradigm", "supercharge",
         "elevate", "one truth", "turn silence into", "from a barrier into a bridge")
_VAGUE = ("a system that", "leverages ai", "powered by ai", "streamline", "robust", "holistic",
          "end-to-end solution", "optimize operations", "reimagining", "this isn't just")
_SPOKEN_JARGON = ("kafka", "redis", " api", "sql", "schema", "idempotenc", "mutex", "http",
                  "json", "microservice", " sdk", "payload", "endpoint", "consumer offset")
_PASSIVE = re.compile(r"\b(was|were|been|is|are|be)\s+\w+(ed|en)\b", re.I)
_MECH = re.compile(r"\b(because|by |using|when |if |so that|via |through|detect|reconcile|"
                   r"validate|reroute|reschedul|queue|retry|constraint|threshold)\b", re.I)
_NUM = re.compile(r"€\s?\d|\b\d+\s*(ms|s|min|hour|%|/\d)|\bp95\b", re.I)
_EUR = re.compile(r"€\s?\d[\d.,]*\s*[kKmM]?")


class Scorecard(BaseModel):
    axes: dict[str, float] = Field(default_factory=dict)
    detail: dict[str, dict] = Field(default_factory=dict)
    hard_flags: list[str] = Field(default_factory=list)
    targets: dict[str, float] = Field(default_factory=lambda: {"human": 75, "technical": 70, "value": 80})

    @property
    def composite(self) -> float:
        return round(sum(self.axes.values()) / max(1, len(self.axes)), 1)

    @property
    def deficiencies(self) -> list[str]:
        return [f"{a} {self.axes[a]:.0f}<{self.targets[a]:.0f}" for a in self.axes
                if self.axes[a] < self.targets[a]] + self.hard_flags

    def line(self) -> str:
        return "composite={}  {}  hard={}".format(
            self.composite, "  ".join(f"{k}={v:.0f}" for k, v in self.axes.items()), len(self.hard_flags))


def _per_kw(n, words):
    return n / max(1, words) * 1000


def score_human(text):
    low = text.lower(); words = max(1, len(text.split()))
    hype = sum(low.count(h) for h in _HYPE); vague = sum(low.count(v) for v in _VAGUE)
    jarg = sum(low.count(j) for j in _SPOKEN_JARGON)
    sents = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    lens = [len(s.split()) for s in sents] or [0]
    sd = (sum((x - sum(lens) / len(lens)) ** 2 for x in lens) / len(lens)) ** 0.5
    passive = len(_PASSIVE.findall(text))
    sc = 100.0 - 7 * _per_kw(hype, words) - 5 * _per_kw(vague, words) - 6 * _per_kw(jarg, words) - 1.5 * _per_kw(passive, words)
    if sd < 4:
        sc -= 10
    return round(max(0.0, min(100.0, sc)), 1), {"hype": hype, "vague": vague, "spoken_jargon": jarg,
                                                 "passive": passive, "sentence_len_sd": round(sd, 1), "words": words}


def score_technical(text, expected_terms):
    low = text.lower()
    mech = len(_MECH.findall(text)); nums = len(_NUM.findall(text))
    vague = sum(low.count(v) for v in _VAGUE)
    covered = sum(1 for t in expected_terms if _norm(t) and _norm(t) in low)
    coverage = covered / max(1, len(expected_terms))
    sc = min(35, mech * 1.5) + min(20, nums * 4) + 45 * coverage - 6 * vague
    return round(max(0.0, min(100.0, sc)), 1), {"mechanism_markers": mech, "numeric_specifics": nums,
                                                 "mechanism_coverage": round(coverage, 2), "vague": vague}


def score_value(text, pain_findings, allowed_eur):
    low = text.lower()
    def _cov(f):
        terms = re.findall(r"[a-z]{5,}", f.lower())[:6]
        return bool(terms) and sum(1 for t in terms if t in low) / len(terms) >= 0.4
    pc = (sum(1 for f in pain_findings if _cov(f)) / len(pain_findings)) if pain_findings else 0.0
    grounded_eur = 0
    for tok in _EUR.findall(text):
        n = tok.replace("€", "").replace(",", "").strip()
        mult = 1000 if n[-1:] in "kK" else 1_000_000 if n[-1:] in "mM" else 1
        try:
            val = float(re.sub(r"[kKmM]$", "", n)) * mult
        except ValueError:
            continue
        if any(abs(val - a) <= max(1.0, 0.05 * a) for a in allowed_eur):
            grounded_eur += 1
    directional = any(w in low for w in ("directional", "could", "would", "i'd build", "recover"))
    sc = 40 * pc + (35 if grounded_eur else 0) + (10 if directional else 0) + (15 if (pc > 0 and grounded_eur) else 0)
    return round(min(100.0, sc), 1), {"pain_coverage": round(pc, 2), "grounded_eur_mentions": grounded_eur,
                                      "directional_honesty": directional}


def score(text, expected_terms, pain_findings, allowed_eur, hard_flags=None):
    h, hd = score_human(text); t, td = score_technical(text, expected_terms); v, vd = score_value(text, pain_findings, allowed_eur)
    return Scorecard(axes={"human": h, "technical": t, "value": v},
                     detail={"human": hd, "technical": td, "value": vd}, hard_flags=hard_flags or [])

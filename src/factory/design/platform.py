"""PLATFORM synthesis — unify the per-pain components into ONE product.

A demo video must sell a single platform with one price, not a catalogue of seven isolated
fixes. This node consumes DESIGN (components) + TECHNICAL DESIGN (mechanisms) and synthesises:
  • a product identity (name + one-sentence positioning),
  • a SHARED SUBSTRATE — the services every module reuses (the spine that makes it one product),
  • the components reframed as MODULES, each tagged with the substrate it uses and the sibling
    modules it shares that substrate with (the coherence links),
  • ONE price and the resulting ROI against the recoverable pool from QUANTIFY.

Coherence is GATED, not hoped: every substrate service must be used by >=2 modules, and every
module must share >=1 service with a sibling. If synthesis fails the gate it is refined.
Price is a PARAMETER (the one business knob); default is a single one-time fee.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..diagnose.reviews_diagnostics import Diagnosis, LLMClient, _norm, _parse_json
from ..design.architecture_design import Architecture
from ..quantify.infonomics import QuantifyModel


# ── output contract ───────────────────────────────────────────────────────────────────
class Price(BaseModel):
    model: str = "one-time"          # one-time | annual
    amount_eur: float | None = None  # NO assumed price — must be supplied or it stays unset

    @property
    def unit(self) -> str:
        return "one-time" if self.model == "one-time" else "per year"

    def label(self) -> str:
        if self.amount_eur is None:
            return "price not set"
        return f"€{self.amount_eur:,.0f} {self.unit}"


class Module(BaseModel):
    name: str
    pains: list[str] = Field(default_factory=list)
    capability: str = ""
    uses: list[str] = Field(default_factory=list)          # shared substrate services it rides on
    shares_with: list[str] = Field(default_factory=list)   # sibling modules on the same spine
    value_eur_point: float | None = None


class Platform(BaseModel):
    name: str = ""
    positioning: str = ""
    substrate: list[str] = Field(default_factory=list)
    modules: list[Module] = Field(default_factory=list)
    price: Price = Field(default_factory=Price)
    recoverable_point_eur: float | None = None
    recoverable_low_eur: float | None = None
    recoverable_high_eur: float | None = None
    roi_multiple: float | None = None
    payback_note: str = ""
    flags: list[str] = Field(default_factory=list)


# ── synthesis (one JSON call, refined against the coherence gate) ──────────────────────
_SYN_SYS = (
    "You are a product architect. Several point-components were designed to fix a customer's distinct "
    "painpoints. Unify them into ONE platform/product with a SHARED technical substrate, so it is sold "
    "as a single product — not seven tools. Return STRICT JSON only:\n"
    "{\n"
    '  "name": "<short, real product name>",\n'
    '  "positioning": "<ONE sentence: what the platform is and who it is for>",\n'
    '  "substrate": ["<4-6 SHARED services every module reuses, e.g. unified intake & event log, '
    'priority & routing engine, operational dashboards, human-in-the-loop escalation, access control & audit>"],\n'
    '  "modules": [{"name": "<EXACT component name given>", "capability": "<one line: what it does for '
    'the user>", "uses": ["<substrate items this module relies on — at least one, copied from substrate>"]}]\n'
    "}\n"
    "RULES: substrate items are GENERIC shared services, each used by >=2 modules. Every module lists "
    ">=1 substrate item. Use the EXACT component names provided. JSON only, no prose."
)


def _ctx(arch: Architecture, mech_by_name: dict[str, str], segment: str) -> str:
    lines = [f"Customer segment: {segment}", "", "Components to unify into ONE platform:"]
    for e in arch.elements:
        if e.escalation:
            continue
        lines.append(f"- {e.name}: {e.responsibility}")
        m = mech_by_name.get(e.name, "")
        if m:
            lines.append(f"    (mechanism: {m[:200]})")
    return "\n".join(lines)


def _parse(raw: str, arch: Architecture):
    valid = {e.name for e in arch.elements if not e.escalation}
    d = _parse_json(raw) or {}
    subs = [s.strip() for s in (d.get("substrate") or []) if isinstance(s, str) and s.strip()]
    mods: list[Module] = []
    for m in (d.get("modules") or []):
        nm = (m.get("name") or "").strip()
        if nm in valid:
            uses = [u.strip() for u in (m.get("uses") or []) if isinstance(u, str) and u.strip()]
            mods.append(Module(name=nm, capability=(m.get("capability") or "").strip(), uses=uses))
    return (d.get("name") or "").strip(), (d.get("positioning") or "").strip(), subs, mods


def _match(use: str, substrate: list[str]) -> str | None:
    """Resolve a module's 'uses' entry to a canonical substrate item (fuzzy contains)."""
    nu = _norm(use)
    for s in substrate:
        ns = _norm(s)
        if nu and (nu in ns or ns in nu):
            return s
    return None


def coherence_issues(name, positioning, substrate, modules):
    """The gate that proves it is ONE product: shared spine + every module connected to a sibling."""
    iss: list[str] = []
    if not name:
        iss.append("platform has no name")
    if len(positioning.split()) < 5:
        iss.append("positioning too thin")
    if len(substrate) < 3:
        iss.append("substrate has <3 shared services")
    use_count = {s: 0 for s in substrate}
    for m in modules:
        for u in m.uses:
            s = _match(u, substrate)
            if s:
                use_count[s] += 1
    shared = {s for s, c in use_count.items() if c >= 2}
    if not shared:
        iss.append("no substrate service is shared by >=2 modules (not one product)")
    for m in modules:
        if not any(_match(u, list(shared)) for u in m.uses):
            iss.append(f"module '{m.name}' shares no substrate with its siblings")
    return iss, shared


# ── orchestrator ──────────────────────────────────────────────────────────────────────
def synthesize_platform(diag: Diagnosis, arch: Architecture, tech, quant: QuantifyModel,
                        segment: str, llm: LLMClient, price: Price | None = None,
                        rounds: int = 2) -> Platform:
    price = price or Price()
    mech_by_name = {t.component: t.mechanism for t in (tech.tdrs if tech else [])}
    evi = {i.pain_label: i for i in quant.issues}
    addressable = {p.label for p in diag.pains if p.scope == "addressable"}

    name = positioning = ""
    substrate: list[str] = []
    modules: list[Module] = []
    shared: set[str] = set()
    issues: list[str] = []
    ctx = _ctx(arch, mech_by_name, segment)
    for r in range(rounds):
        user = ctx if r == 0 else ctx + (
            "\n\nThe previous attempt was NOT coherent: " + "; ".join(issues) +
            "\nFix it: give a shared substrate where each service is used by >=2 modules, and connect "
            "every module to the spine.")
        name, positioning, substrate, modules = _parse(llm.complete(_SYN_SYS, user), arch)
        issues, shared = coherence_issues(name, positioning, substrate, modules)
        if not issues:
            break

    # attach pains + value, and compute the coherence links (which siblings share each module's spine)
    by_name = {e.name: e for e in arch.elements if not e.escalation}
    for m in modules:
        e = by_name.get(m.name)
        m.pains = [l for l in (e.addresses if e else []) if l in addressable]
        m.value_eur_point = round(sum((evi[l].evi_point_eur or 0) for l in m.pains if l in evi), 2) or None
        mine = {_match(u, substrate) for u in m.uses} - {None}
        m.uses = sorted(mine)                            # canonicalise to the shared-spine vocabulary
        m.shares_with = sorted({o.name for o in modules if o.name != m.name
                                and ({_match(u, substrate) for u in o.uses} & mine)})

    pt = quant.net_recoverable_evi_eur or quant.recoverable_evi_point_eur
    roi = round(pt / price.amount_eur, 1) if pt and price.amount_eur else None
    if pt and price.amount_eur:
        payback = (f"the platform pays for itself by recovering just €{price.amount_eur:,.0f} of the "
                   f"€{pt:,.0f} at stake — a small slice of the identified pool")
    else:
        payback = ""

    return Platform(name=name, positioning=positioning, substrate=substrate, modules=modules,
                    price=price, recoverable_point_eur=pt,
                    recoverable_low_eur=quant.recoverable_evi_low_eur,
                    recoverable_high_eur=quant.recoverable_evi_high_eur,
                    roi_multiple=roi, payback_note=payback, flags=issues)

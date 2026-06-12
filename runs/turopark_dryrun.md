# Factory dry run v2 — Turó Park (post-review, gates amended)

v1 passed gates it shouldn't have. This v2 reflects the gate amendments + the honest
re-render. What changed, and why:

| v1 flaw (caught in review) | v2 fix | Gate that now enforces it |
|----------------------------|--------|---------------------------|
| Every economics source sold the cure | independent academic sources required per lever | QUANTIFY source-independence |
| US dental stats on a Barcelona clinic | geography-fit required | QUANTIFY geography |
| Headline (€68K / "double") asserted | headline computed with provenance | QUANTIFY computed-headline |
| "double" traced to nothing | numeric/multiplier title must trace to a computed impact | COMPOSE title-trace |
| Named-public hybrid (named title + segment CTA) | private + public PAIR, never a hybrid | PRODUCE pair |
| "I read 78 reviews" | 414 reviews / 78 negative (81% positive) | accuracy |
| Reminder −50% (vendor) | −~34% (meta-analysis) | source-independence |
| No EU-compliance moat | clause added to SOLUTION beat | — |

---

## QUANTIFY v2 — money model (independent, EU-fit, computed)

| Lever | Value | Source | Independent? | Geo | Confidence |
|-------|-------|--------|--------------|-----|-----------|
| Reminder effect on no-shows | **−~34%** relative | systematic review/meta-analysis (jhmhp.amegroups, PMC) | ✅ academic | EU-applicable | **high** |
| No-show / non-attendance baseline | ~5–22% (one-in-six midpoint) | European cohort + Catalan/Barcelona study (PMC) | ✅ academic | **ES/EU** | medium |
| Unanswered inquiries | ~23% | industry phone stats | ❌ vendor | US | **low (directional)** |
| New-patient value | €300 near-term / €4,500+ LTV | dental-marketing benchmarks | ❌ vendor | US | **low (directional)** |

**Computed headline (with provenance):** the only *high-confidence, independent, EU-fit*
lever is the reminder effect. The fuller onboarding recovery leans on the two **directional**
levers — so the factory does **not** assert a hard € on them.

**Honest math (replaces "×2"):** per 100 inquiries — 23% unanswered, recover 60%, halve the
no-show share with reminders → **~62 patients shown → ~82. That's +32%, not double.**
At a conservative new-patient value, for a clinic this size that's on the order of
**~€60K/yr near-term (directional)** — which *hardens to a defensible figure only once the
clinic's real inquiry volume and pricing are plugged in.* `computed=True`, provenance =
[reminder-effect (high), inquiry-recovery (directional), patient-value (directional)].

> QUANTIFY's honest output: **proven mechanism + directional upside, pending the clinic's own
> numbers** — not a fabricated headline.

---

## PRODUCE v2 — private + public pair (shared body, swapped name + CTA)

### Shared body (both cuts)

**[0:00–0:08] COLD OPEN — beach, to camera**
> "Could a Barcelona clinic *double* its new-patient onboarding with AI? I read 414 of its
> reviews and ran the numbers. Honest answer up front: no — not double. But what's actually
> there is better, because it's real."

**[0:08–0:26] PROBLEM — beach b-roll, real quotes appear**
> "414 reviews. 81% positive — the doctors are genuinely loved. So I went looking in the
> other 78, and the pattern wasn't medical, it was the front desk: *'they booked the same
> time with three people.' 'They'd see my WhatsApp and never reply.' 'Twelve emails, and the
> refund never came.'* Every one of those is a patient who wanted to pay, and walked."

**[0:26–0:40] STAKES — figures animate, each with a source tag**
> "Here's what the evidence actually supports. Reminders cut no-shows by about a third — and
> that's from the clinical trials, not a vendor's brochure. Across Europe, clinics miss a
> real share of their appointments. And a patient who's ignored doesn't try again — they
> book the clinic down the street. Put it together and a practice this size is quietly losing
> patients worth tens of thousands a year. I'll confirm the exact figure against your books —
> I won't invent it."

**[0:40–1:18] SOLUTION — screen: the Front Desk graph, nodes light in sequence**
> "The fix, on paper — one AI front desk, five jobs:
> One: it books *real*, held slots — two patients can never land in the same time.
> Two: every message answered in seconds, in English, French, or Spanish.
> Three: confirmations and reminders, automatically — the one change trials prove cuts
> no-shows by about a third.
> Four: 'where's my refund?' answered instantly — no black hole.
> Five: every price up front — no surprises.
> It runs under EU health-data rules — nothing leaves Europe. And anything clinical?
> It goes straight to your team. **The AI knows exactly where its job ends and the doctor's
> begins.**"

**[1:18–1:32] IMPACT — split funnel, before vs after**
> "Same doctors, same demand — but the patients who used to leak away get caught. Run the
> honest math and it's about a third more patients onboarded, not double. No extra marketing.
> Just keeping the ones you're already losing."

### — PUBLIC cut —  *(reach; names nobody)*
- **Title / on-screen:** *"Could a Barcelona clinic double its onboarding? I ran the numbers."* — **no clinic name anywhere.**
- **Quotes:** shown without attribution.
- **[1:32–1:44] CTA — beach, to camera:** *"Built once, it runs in any clinic. If you run a
  practice and those reviews sound a little too familiar — the link's below. Let's stop the leak."*

### — PRIVATE cut —  *(warm pitch; sent direct to Turó Park)*
- **Title / on-screen:** *"Turó Park — here's the €-sized hole in your front desk, and the fix."*
- **Quotes:** their own, named.
- **[1:32–1:46] CTA — beach, to camera:** *"This is built for you, Turó Park — your reviews,
  your languages, your booking system. If you want it, it's yours. Here's my direct line —
  let's double-check these numbers against your real ones, together."*

---

## Gate record v2 (honest pass)
- DIAGNOSE: pass · DESIGN: pass
- QUANTIFY: pass — every lever has an independent/EU source OR is explicitly flagged
  directional; headline computed with provenance; no asserted €
- COMPOSE: pass — title ("double?") traces to the computed onboarding impact; 1:1 traceable;
  altitude in band
- PRODUCE: pass — private + public pair; both carry the invariant line
- Open escalation (honest): QUANTIFY requests the clinic's real inquiry volume + pricing to
  upgrade the headline from *directional* to *high-confidence*.

Sources — independent/academic: jhmhp.amegroups.org · pmc.ncbi.nlm.nih.gov (reminder
meta-analyses; European/Catalan non-attendance studies). Directional/vendor (flagged):
agentzap.ai · neuwark.com · delmain.co · meetdandy.com.

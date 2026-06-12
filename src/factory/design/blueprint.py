"""DESIGN — turn diagnostics into a solution GraphSpec, including EVERY diagnostic.

The contract: one node per PainCluster, with `addresses = cluster.id`, so the
eval_design coverage gate passes. Inclusion is guaranteed structurally —
`build_spec` iterates ALL clusters and, as a final pass, adds a fallback node for any
cluster not yet covered, so a diagnostic can never be silently dropped.

  - operational cluster  → a capability node that fixes it
  - clinical cluster      → an escalation node (covered, never "solved"; the AI knows
                            where its job ends)
  - unknown category      → a generic handler (still covered)

Deterministic: stable mapping + clusters arrive in fixed taxonomy order → idempotent.
"""

from __future__ import annotations

from ..state import AdapterSpec, GraphSpec, NodeSpec, PainCluster

# taxonomy category id -> (node name, capability role, gate)
BLUEPRINT: dict[str, tuple[str, str, str | None]] = {
    "booking": ("book_appointment",
                "books real, held slots so two patients never land in the same time",
                "booking_conflict_gate"),
    "communication": ("answer_messages",
                      "answers every message in seconds, in the patient's language", None),
    "waiting_noshow": ("reminders",
                       "sends confirmations and reminders that cut no-shows", None),
    "billing_refunds": ("billing_and_refunds",
                        "gives prices up front and answers refund status instantly", None),
    "staff_conduct": ("service_consistency",
                      "handles every patient with consistent, logged service and routes "
                      "friction to a manager", None),
}

# shared infrastructure nodes — present in every solution graph, address no single pain
_INFRA = [
    NodeSpec(name="ingest_normalize", role="canonical inbound from any channel; dedup"),
    NodeSpec(name="detect_language", role="detect language once; govern all replies"),
    NodeSpec(name="identify_patient", role="match directory; consent capture (GDPR)"),
    NodeSpec(name="classify_intent", role="route to a capability; confidence gate",
             gate="intent_confidence_gate"),
    NodeSpec(name="compose_reply", role="localized, on-brand reply"),
    NodeSpec(name="deliver", role="send via channel; idempotent"),
    NodeSpec(name="persist_audit", role="checkpoint + audit + metrics"),
]

_ADAPTERS = [
    AdapterSpec(name="calendar", protocol="CalendarAdapter"),
    AdapterSpec(name="messaging", protocol="MessagingAdapter"),
    AdapterSpec(name="payments", protocol="PaymentsAdapter"),
    AdapterSpec(name="kb", protocol="KnowledgeBase"),
    AdapterSpec(name="directory", protocol="PatientDirectory"),
    AdapterSpec(name="locks", protocol="SlotLock"),
    AdapterSpec(name="audit", protocol="AuditSink"),
]

_STATE_FIELDS = ["tenant_id", "conversation_id", "channel", "message_id", "language",
                 "patient", "intent", "proposed_slots", "action", "draft_reply",
                 "needs_human", "status"]


def _node_for(cluster: PainCluster) -> NodeSpec:
    if cluster.scope == "clinical":
        return NodeSpec(name=f"escalate_{cluster.id}",
                        role=f"route '{cluster.label}' straight to the care team; never advise",
                        addresses=cluster.id, gate="safety_gate")
    bp = BLUEPRINT.get(cluster.id)
    if bp:
        return NodeSpec(name=bp[0], role=bp[1], addresses=cluster.id, gate=bp[2])
    # fallback: unknown operational category still gets a node — nothing dropped
    return NodeSpec(name=f"handle_{cluster.id}",
                    role=f"address: {cluster.label}", addresses=cluster.id)


def build_spec(clusters: list[PainCluster], segment: str) -> GraphSpec:
    nodes: list[NodeSpec] = list(_INFRA)
    for c in clusters:                       # one node per diagnostic, in order
        nodes.append(_node_for(c))

    # inclusion guarantee: any cluster still uncovered gets a fallback node
    covered = {n.addresses for n in nodes if n.addresses}
    for c in clusters:
        if c.id not in covered:
            nodes.append(NodeSpec(name=f"handle_{c.id}", role=f"address: {c.label}",
                                  addresses=c.id))

    name = f"{(segment or 'segment').lower().replace(' ', '-')}-frontdesk"
    return GraphSpec(name=name, state_fields=list(_STATE_FIELDS), nodes=nodes, adapters=list(_ADAPTERS))

"""Run the factory graph END-TO-END on real Turó Park reviews and write the grounded
current-state EVALUATION output file. Streams the graph so the evaluation (an early node) is
captured even if a later, stubbed stage aborts. NO euro figure — € is client-gated/fail-closed."""
import pathlib, sys, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from factory.graph import build_factory_graph
from factory.state import FactoryState, FactoryParams, TargetProfile

REVIEWS = "/mnt/projects/dev/turopark-reviews/reviews.json"
OUT_DIR = pathlib.Path(__file__).resolve().parent / "output" / "turopark"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _as_dict(cs):
    if cs is None: return None
    return cs.model_dump() if hasattr(cs, "model_dump") else cs


def main():
    initial = FactoryState(segment="medical clinics", client_name="Turó Park", source_ref=REVIEWS,
                           target_market="EU", params=FactoryParams(target=TargetProfile()))
    graph = build_factory_graph()

    captured, last_status, err = None, "running", None
    try:
        for state in graph.stream(initial.model_dump(), stream_mode="values"):
            if state.get("current_state") is not None:
                captured = state["current_state"]            # capture as soon as the node emits it
            last_status = state.get("status", last_status)
    except Exception as e:                                    # a later stubbed stage may abort — keep the eval
        err = f"{type(e).__name__}: {e}"

    cs = _as_dict(captured)
    if cs is None:
        print("NO current_state produced.", "error:", err); sys.exit(1)

    (OUT_DIR / "current_state_evaluation.json").write_text(json.dumps(cs, indent=2, ensure_ascii=False))

    L = [f"# Current-state evaluation — {initial.client_name} ({cs['segment']})",
         "",
         "_Generated end-to-end through the factory graph (DIAGNOSE → EVALUATE) from real Google reviews._",
         "_Grounded in the corpus only. Severity = star ratings of supporting reviews. € is NOT computed here (client-gated)._",
         "",
         f"- reviews analysed: **{cs['review_total']}**  ·  complaints (≤3★): **{cs['complaint_total']}**  "
         f"·  complaint share: **{cs['complaint_share']}**",
         f"- recency (timeliness): **{cs['timeliness']}** — {cs['timeliness_note']}",
         f"- diagnosis coverage: **{cs['diagnosis_coverage']}**  ·  addressable: **{cs['addressable_count']}**  "
         f"·  out-of-scope: **{cs['out_of_scope_count']}**",
         f"- severity-mix index (grounded): **{cs['severity_mix_index']}** — {cs['severity_note']}",
         f"- money (€): **{cs['money']}**  _(client-gated — never fabricated)_",
         f"- gate: **{cs['flags'] or 'clean'}**",
         "",
         "## Prioritised current state",
         "",
         "| # | scope | issue | prevalence | severity | mean★ | intensity | channels |",
         "|---|---|---|---|---|---|---|---|"]
    for r in cs["pains"]:
        L.append(f"| {r['priority_rank']} | {r['scope']} | {r['label']} | {r['prevalence']} | "
                 f"{r['severity']} | {r['mean_rating']} | {r['severity_intensity']} | "
                 f"{', '.join(r['loss_channels'])} |")
    out_md = OUT_DIR / "current_state_evaluation.md"
    out_md.write_text("\n".join(L))

    print(f"factory status: {last_status}" + (f"  (downstream aborted: {err})" if err else ""))
    print(f"evaluation gate: {cs['flags'] or 'clean'}  ·  money: {cs['money']}")
    print(f"\nOUTPUT FILE:\n{out_md.resolve()}")


if __name__ == "__main__":
    main()

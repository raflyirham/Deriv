import json
from pathlib import Path
from collections import defaultdict


def run(
    predictions_path: str = "triage_predictions.json",
    overrides_path: str = "review_overrides.json",
    config_path: str = "triage_config.json",
    queue_path: str = "final_queue.json",
    summary_path: str = "queue_summary.md",
    escalations_path: str = "escalations.json",
) -> list:
    predictions = json.loads(Path(predictions_path).read_text(encoding="utf-8"))
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    routing_rules = config["routing_rules"]

    overrides_raw = []
    if Path(overrides_path).exists():
        overrides_raw = json.loads(Path(overrides_path).read_text(encoding="utf-8"))
    overridden_ids = {o["ticket_id"] for o in overrides_raw}

    final_queue = []
    escalations = []

    for p in predictions:
        tid = p["ticket_id"]
        category = p["category"]
        priority = p["priority"]
        confidence = p.get("confidence", 0.5)
        route_to = routing_rules.get(category, routing_rules.get("other", "manual_review_queue"))

        final_queue.append({
            "ticket_id": tid,
            "final_category": category,
            "final_priority": priority,
            "final_route_to": route_to,
            "suggested_reply": p.get("suggested_reply", ""),
            "was_overridden": tid in overridden_ids,
        })

        should_escalate = (category == "other") or (confidence < 0.60)
        if should_escalate:
            reason_parts = []
            if category == "other":
                reason_parts.append("category is other")
            if confidence < 0.60:
                reason_parts.append(f"confidence {confidence:.2f} < 0.60")
            escalations.append({
                "ticket_id": tid,
                "category": category,
                "priority": priority,
                "confidence": confidence,
                "escalation_reason": "; ".join(reason_parts),
            })

    Path(queue_path).write_text(json.dumps(final_queue, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[queue_generator] Wrote {len(final_queue)} entries -> {queue_path}")

    Path(escalations_path).write_text(json.dumps(escalations, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[queue_generator] Wrote {len(escalations)} escalation(s) -> {escalations_path}")

    _write_summary(final_queue, overrides_raw, escalations, summary_path)
    print(f"[queue_generator] Wrote summary -> {summary_path}")
    return final_queue


def _write_summary(final_queue: list, overrides: list, escalations: list, summary_path: str):
    total = len(final_queue)
    by_category = defaultdict(int)
    by_priority = defaultdict(int)
    by_route = defaultdict(int)
    for entry in final_queue:
        by_category[entry["final_category"]] += 1
        by_priority[entry["final_priority"]] += 1
        by_route[entry["final_route_to"]] += 1

    lines = []
    lines.append("# Queue Summary")
    lines.append("")
    lines.append(f"**Total tickets:** {total}")
    lines.append("")
    lines.append("## By Category")
    lines.append("")
    lines.append("| Category | Count |")
    lines.append("|---|---|")
    for cat, count in sorted(by_category.items()):
        lines.append(f"| {cat} | {count} |")
    lines.append("")
    lines.append("## By Priority")
    lines.append("")
    lines.append("| Priority | Count |")
    lines.append("|---|---|")
    for pri in ["urgent", "high", "normal", "low"]:
        if pri in by_priority:
            lines.append(f"| {pri} | {by_priority[pri]} |")
    lines.append("")
    lines.append("## Queue Breakdown by Destination")
    lines.append("")
    lines.append("| Queue | Count |")
    lines.append("|---|---|")
    for route, count in sorted(by_route.items()):
        lines.append(f"| {route} | {count} |")
    lines.append("")
    lines.append("## Overridden Tickets")
    lines.append("")
    if overrides:
        lines.append("| Ticket ID | Old Category | New Category | Old Priority | New Priority |")
        lines.append("|---|---|---|---|---|")
        for o in overrides:
            tid = o["ticket_id"]
            old_cat = o["old_category"]
            new_cat = o["new_category"]
            old_pri = o["old_priority"]
            new_pri = o["new_priority"]
            lines.append(f"| {tid} | {old_cat} | {new_cat} | {old_pri} | {new_pri} |")
    else:
        lines.append("_No overrides were applied._")
    lines.append("")
    lines.append("## Escalations")
    lines.append("")
    if escalations:
        lines.append("| Ticket ID | Category | Priority | Confidence | Reason |")
        lines.append("|---|---|---|---|---|")
        for e in escalations:
            tid = e["ticket_id"]
            cat = e["category"]
            pri = e["priority"]
            conf = e["confidence"]
            reason = e["escalation_reason"]
            lines.append(f"| {tid} | {cat} | {pri} | {conf:.2f} | {reason} |")
    else:
        lines.append("_No escalations._")

    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run()

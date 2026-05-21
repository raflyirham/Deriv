import json
from pathlib import Path


def run(
    predictions_path: str = "triage_predictions.json",
    config_path: str = "triage_config.json",
    output_path: str = "review_overrides.json",
) -> list:
    predictions = json.loads(Path(predictions_path).read_text(encoding="utf-8"))
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    allowed_categories = config["allowed_categories"]
    allowed_priorities = config["allowed_priorities"]
    routing_rules = config["routing_rules"]

    print("\n" + "=" * 60)
    print("  HUMAN REVIEW CHECKPOINT")
    print("=" * 60)
    for p in predictions:
        tid = p["ticket_id"]
        cat = p["category"]
        pri = p["priority"]
        conf = p.get("confidence", 0.0)
        print(f"  {tid:10s}  category={cat:20s}  priority={pri:8s}  confidence={conf:.2f}")
    print("=" * 60)
    print("Allowed categories:", ", ".join(allowed_categories))
    print("Allowed priorities:", ", ".join(allowed_priorities))
    print()
    print("Enter any overrides as: ticket_id,category,priority")
    print("Press Enter on an empty line when done.")
    print()

    pred_by_id = {p["ticket_id"]: p for p in predictions}
    overrides = []

    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            break
        if not line:
            break
        parts = [x.strip() for x in line.split(",")]
        if len(parts) != 3:
            print("  [!] Invalid format. Expected: ticket_id,category,priority")
            continue
        tid, new_cat, new_pri = parts
        if tid not in pred_by_id:
            print(f"  [!] Unknown ticket_id: {tid}")
            continue
        if new_cat not in allowed_categories:
            print(f"  [!] Invalid category {new_cat!r}. Allowed: {allowed_categories}")
            continue
        if new_pri not in allowed_priorities:
            print(f"  [!] Invalid priority {new_pri!r}. Allowed: {allowed_priorities}")
            continue
        old_cat = pred_by_id[tid]["category"]
        old_pri = pred_by_id[tid]["priority"]
        overrides.append({
            "ticket_id": tid,
            "old_category": old_cat,
            "new_category": new_cat,
            "old_priority": old_pri,
            "new_priority": new_pri,
        })
        pred_by_id[tid]["category"] = new_cat
        pred_by_id[tid]["priority"] = new_pri
        pred_by_id[tid]["route_to"] = routing_rules.get(new_cat, routing_rules["other"])
        print(f"  [ok] Override applied: {tid} -> category={new_cat}, priority={new_pri}")

    Path(output_path).write_text(json.dumps(overrides, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[reviewer] Wrote {len(overrides)} override(s) -> {output_path}")
    updated_predictions = list(pred_by_id.values())
    Path(predictions_path).write_text(json.dumps(updated_predictions, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[reviewer] Updated predictions saved -> {predictions_path}")
    return overrides


if __name__ == "__main__":
    run()

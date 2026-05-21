import json
import re
from pathlib import Path


def normalize_text(subject: str, message: str) -> str:
    combined = f"{subject.strip()} | {message.strip()}"
    combined = re.sub(r"[ \t]+", " ", combined)
    combined = combined.strip()
    return combined


def normalize_tickets(tickets: list[dict]) -> list[dict]:
    normalized = []
    for ticket in tickets:
        text_for_model = normalize_text(ticket["subject"], ticket["message"])
        normalized.append({
            "ticket_id": ticket["ticket_id"],
            "subject": ticket["subject"].strip(),
            "message": ticket["message"].strip(),
            "channel": ticket["channel"].strip().lower(),
            "created_at": ticket["created_at"],
            "text_for_model": text_for_model,
            "char_count": len(text_for_model),
        })
    return normalized


def run(tickets_path: str = "tickets.json", output_path: str = "normalized_tickets.json") -> list[dict]:
    raw = json.loads(Path(tickets_path).read_text(encoding="utf-8"))
    normalized = normalize_tickets(raw)
    Path(output_path).write_text(json.dumps(normalized, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[normalizer] Wrote {len(normalized)} normalized tickets -> {output_path}")
    return normalized


if __name__ == "__main__":
    run()


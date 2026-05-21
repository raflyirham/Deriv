
import json
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

LLM_CALLS_LOG = "llm_calls.jsonl"


def _hash_prompt(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


def _log_llm_call(stage: str, provider: str, model: str, prompt: str,
                  input_artifacts: list, output_artifact: str):
    entry = {
        "stage": stage,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "model": model,
        "prompt_hash": _hash_prompt(prompt),
        "input_artifacts": input_artifacts,
        "output_artifact": output_artifact,
    }
    with open(LLM_CALLS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _build_prompt(normalized_tickets: list[dict], config: dict) -> str:
    tickets_json = json.dumps(normalized_tickets, indent=2, ensure_ascii=False)
    config_json = json.dumps(config, indent=2, ensure_ascii=False)
    prompt = f"""You are a customer support triage assistant.

You will be given a list of normalized support tickets and a triage configuration.
For EACH ticket, produce a JSON object with exactly these fields:
- ticket_id: string (copy from input)
- category: one of the allowed_categories in the config
- priority: one of the allowed_priorities in the config
- confidence: float between 0.0 and 1.0 representing your confidence in the classification
- reason: short string explaining why you chose this category and priority
- suggested_reply: a reply to the customer following the reply_style in the config (tone: {config["reply_style"]["tone"]}, max {config["reply_style"]["max_words"]} words)
- route_to: the routing destination from routing_rules matching the chosen category

Return a JSON array of objects, one per ticket, in the same order as the input.
Do NOT include any text outside the JSON array.

=== TRIAGE CONFIG ===
{config_json}

=== NORMALIZED TICKETS ===
{tickets_json}
"""
    return prompt


def _parse_response(response_text: str, normalized_tickets: list[dict], config: dict) -> list[dict]:
    allowed_categories = config["allowed_categories"]
    allowed_priorities = config["allowed_priorities"]
    routing_rules = config["routing_rules"]
    ticket_ids = {t["ticket_id"] for t in normalized_tickets}

    try:
        raw = json.loads(response_text.strip())
        if not isinstance(raw, list):
            raise ValueError("Response is not a JSON array")
    except Exception as e:
        print(f"[predictor] Failed to parse LLM response as JSON array: {e}")
        raw = []

    parsed_by_id = {}
    for item in raw:
        try:
            tid = item.get("ticket_id", "")
            if tid not in ticket_ids:
                print(f"[predictor] Unknown ticket_id in response: {tid}, skipping")
                continue
            category = item.get("category", "other")
            if category not in allowed_categories:
                print(f"[predictor] Invalid category {category!r} for {tid}, defaulting to other")
                category = "other"
            priority = item.get("priority", "normal")
            if priority not in allowed_priorities:
                print(f"[predictor] Invalid priority {priority!r} for {tid}, defaulting to normal")
                priority = "normal"
            route_to = routing_rules.get(category, routing_rules["other"])
            confidence = float(item.get("confidence", 0.5))
            confidence = max(0.0, min(1.0, confidence))
            parsed_by_id[tid] = {
                "ticket_id": tid,
                "category": category,
                "priority": priority,
                "confidence": confidence,
                "reason": str(item.get("reason", "")),
                "suggested_reply": str(item.get("suggested_reply", "")),
                "route_to": route_to,
            }
        except Exception as e:
            print(f"[predictor] Error parsing item {item}: {e}")

    results = []
    for ticket in normalized_tickets:
        tid = ticket["ticket_id"]
        if tid in parsed_by_id:
            results.append(parsed_by_id[tid])
        else:
            print(f"[predictor] Missing prediction for {tid}, using fallback")
            results.append({
                "ticket_id": tid,
                "category": "other",
                "priority": "normal",
                "confidence": 0.0,
                "reason": "Fallback: LLM did not return a prediction for this ticket.",
                "suggested_reply": "Thank you for contacting us. A support agent will review your request shortly.",
                "route_to": routing_rules["other"],
            })
    return results


def run(normalized_path: str = "normalized_tickets.json",
        config_path: str = "triage_config.json",
        output_path: str = "triage_predictions.json") -> list[dict]:

    normalized_tickets = json.loads(Path(normalized_path).read_text(encoding="utf-8"))
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY environment variable is not set.")

    client = OpenAI(api_key=api_key)
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    prompt = _build_prompt(normalized_tickets, config)

    print(f"[predictor] Calling {model} for {len(normalized_tickets)} tickets...")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a precise customer support triage assistant. Always respond with valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        response_format={"type": "json_object"} if "gpt-4" in model else None,
    )

    response_text = response.choices[0].message.content or ""

    if response_text.strip().startswith("{"):
        try:
            wrapped = json.loads(response_text)
            for key in wrapped:
                if isinstance(wrapped[key], list):
                    response_text = json.dumps(wrapped[key])
                    break
        except Exception:
            pass

    _log_llm_call(
        stage="TRIAGE_PREDICTED",
        provider="openai",
        model=model,
        prompt=prompt,
        input_artifacts=[normalized_path, config_path],
        output_artifact=output_path,
    )

    predictions = _parse_response(response_text, normalized_tickets, config)
    Path(output_path).write_text(json.dumps(predictions, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[predictor] Wrote {len(predictions)} predictions -> {output_path}")
    return predictions


if __name__ == "__main__":
    run()



# Support Triage Pipeline

A replayable, LLM-powered support-ticket triage pipeline. It reads customer support tickets from disk, classifies each ticket, detects urgency, drafts suggested replies, supports a human review checkpoint, and produces a final queue summary for agents.

## Architecture

`
INIT
 -> INPUTS_LOADED          (reads tickets.json + triage_config.json)
 -> TICKETS_NORMALIZED      (deterministic preprocessing -> normalized_tickets.json)
 -> TRIAGE_PREDICTED        (LLM call -> triage_predictions.json)
 -> HUMAN_REVIEW_COMPLETE   (interactive terminal review -> review_overrides.json)
 -> FINAL_QUEUE_GENERATED   (final_queue.json + queue_summary.md + escalations.json)
 -> VALIDATION_COMPLETE     (validate.py checks all artifacts)
 -> RESULTS_FINALISED
`

## Requirements

- Python 3.10+
- An OpenAI API key

## Installation

`ash
pip install -r requirements.txt
`

## Configuration

Set your OpenAI API key as an environment variable:

`ash
# Windows (PowerShell)
 = "sk-..."

# Windows (CMD)
set OPENAI_API_KEY=sk-...

# Linux / macOS
export OPENAI_API_KEY=sk-...
`

Optionally override the model (default: gpt-4o-mini):

`ash
 = "gpt-4o"
`

## Input Files

### 	ickets.json
Array of support ticket objects:
`json
[
  {
    "ticket_id": "T-1001",
    "customer_id": "C-001",
    "subject": "Charged twice for my deposit",
    "message": "Hi, I made one deposit...",
    "channel": "email",
    "created_at": "2026-05-10T09:15:00Z"
  }
]
`

### 	riage_config.json
Controls allowed labels, priorities, reply style, and routing:
`json
{
  "allowed_categories": ["billing_issue", "account_access", "product_how_to", "bug_report", "other"],
  "allowed_priorities": ["urgent", "high", "normal", "low"],
  "reply_style": { "tone": "clear, polite, concise", "max_words": 80 },
  "routing_rules": {
    "billing_issue": "payments_queue",
    "account_access": "trust_and_access_queue",
    "product_how_to": "general_support_queue",
    "bug_report": "technical_queue",
    "other": "manual_review_queue"
  }
}
`

## Usage

### Run the full pipeline

`ash
python pipeline.py
`

The pipeline will:
1. Load and validate input files
2. Normalize all tickets deterministically (no LLM involved)
3. Call the LLM to classify, prioritize, and draft replies for all tickets in one batch
4. Pause for **human review** — you can override any ticket's category and/or priority
5. Generate the final queue, summary, and escalation list
6. Run validation automatically

### Human Review Checkpoint

During the pipeline run, you will see a table like:

`
============================================================
  HUMAN REVIEW CHECKPOINT
============================================================
  T-1001     category=billing_issue        priority=urgent    confidence=0.95
  T-1002     category=account_access       priority=urgent    confidence=0.92
  T-1003     category=product_how_to       priority=normal    confidence=0.88
  T-1004     category=bug_report           priority=high      confidence=0.85
============================================================
Allowed categories: billing_issue, account_access, product_how_to, bug_report, other
Allowed priorities: urgent, high, normal, low

Enter any overrides as: ticket_id,category,priority
Press Enter on an empty line when done.
`

To override a ticket:
`
> T-1003,billing_issue,high
> T-1004,bug_report,urgent
>
`

Press Enter on an empty line to finish review.

### Run validation only

`ash
python validate.py
`

Checks:
- All required artifacts exist
- All JSON files are valid
- Normalization fields are correct (char_count matches text_for_model)
- Every ticket has exactly one prediction
- Category and priority values are restricted to config values
- Route mappings match the config
- Overrides are valid and applied in final outputs
- Reply length respects 
eply_style.max_words

## Output Files

| File | Description |
|---|---|
| 
ormalized_tickets.json | Deterministically preprocessed tickets |
| 	riage_predictions.json | LLM classifications with confidence scores |
| 
eview_overrides.json | Human corrections applied during review |
| inal_queue.json | Final per-ticket queue entries for agents |
| queue_summary.md | Markdown summary with counts and breakdowns |
| escalations.json | Tickets flagged for manual escalation |
| llm_calls.jsonl | Log of every LLM call made |

## Module Overview

| File | Role |
|---|---|
| pipeline.py | Main orchestrator — runs all stages in order |
| 
ormalizer.py | Deterministic ticket normalization (no LLM) |
| predictor.py | LLM triage prediction with batch resilience |
| 
eviewer.py | Interactive human review checkpoint |
| queue_generator.py | Final queue, escalations, and summary generation |
| alidate.py | Artifact validation script |

## Escalation Rules

Tickets are automatically flagged for escalation if:
- category == "other", **or**
- confidence < 0.60

Escalation logic is deterministic code — the confidence value may come from the model, but the escalation decision does not.

## Batch Resilience

If the LLM response is missing or malformed for a ticket, the pipeline recovers gracefully:
- The ticket is assigned category=other, priority=normal, 
oute_to=manual_review_queue
- A fallback reason is recorded in 	riage_predictions.json
- The pipeline continues without crashing

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| OPENAI_API_KEY | *(required)* | Your OpenAI API key |
| OPENAI_MODEL | gpt-4o-mini | Model to use for triage prediction |

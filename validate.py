import json
import sys
from pathlib import Path

ERRORS = []
WARNINGS = []

def err(msg):
    ERRORS.append(msg)
    print(f'  [FAIL] {msg}')

def ok(msg):
    print(f'  [PASS] {msg}')

def warn(msg):
    WARNINGS.append(msg)
    print(f'  [WARN] {msg}')

def load_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        ok(f'{path} is valid JSON')
        return data
    except FileNotFoundError:
        err(f'{path} does not exist')
        return None
    except json.JSONDecodeError as e:
        err(f'{path} is invalid JSON: {e}')
        return None

def main():
    print('\n=== Validation Report ===')

    required = ['tickets.json','triage_config.json','normalized_tickets.json',
                'triage_predictions.json','review_overrides.json','final_queue.json','queue_summary.md']
    optional = ['escalations.json','llm_calls.jsonl']

    print('\n-- Required artifacts --')
    for f in required:
        if Path(f).exists():
            ok(f'{f} exists')
        else:
            err(f'{f} is missing')

    print('\n-- Optional artifacts --')
    for f in optional:
        if Path(f).exists():
            ok(f'{f} exists')
        else:
            warn(f'{f} not found (optional)')

    print('\n-- JSON validity --')
    tickets = load_json('tickets.json')
    config = load_json('triage_config.json')
    normalized = load_json('normalized_tickets.json')
    predictions = load_json('triage_predictions.json')
    overrides = load_json('review_overrides.json')
    final_queue = load_json('final_queue.json')

    if config is None or tickets is None:
        err('Cannot continue validation without config and tickets')
        _report()
        return

    allowed_categories = config['allowed_categories']
    allowed_priorities = config['allowed_priorities']
    routing_rules = config['routing_rules']

    print('\n-- Normalization before LLM --')
    if normalized is not None and tickets is not None:
        ticket_ids = {t['ticket_id'] for t in tickets}
        norm_ids = {n['ticket_id'] for n in normalized}
        if ticket_ids == norm_ids:
            ok('All ticket IDs present in normalized_tickets.json')
        else:
            err(f'Ticket ID mismatch: tickets={ticket_ids}, normalized={norm_ids}')
        for n in normalized:
            required_fields = ['ticket_id','subject','message','channel','created_at','text_for_model','char_count']
            for field in required_fields:
                if field not in n:
                    err(f'normalized ticket {n.get("ticket_id")} missing field: {field}')
            if 'text_for_model' in n and 'char_count' in n:
                if n['char_count'] == len(n['text_for_model']):
                    ok(f'{n["ticket_id"]}: char_count matches text_for_model length')
                else:
                    err(f'{n["ticket_id"]}: char_count {n["char_count"]} != len(text_for_model) {len(n["text_for_model"])}')

    print('\n-- Predictions --')
    if predictions is not None and tickets is not None:
        ticket_ids = {t['ticket_id'] for t in tickets}
        pred_ids = {p['ticket_id'] for p in predictions}
        if ticket_ids == pred_ids:
            ok('Every ticket has exactly one prediction')
        else:
            missing = ticket_ids - pred_ids
            extra = pred_ids - ticket_ids
            if missing:
                err(f'Missing predictions for: {missing}')
            if extra:
                err(f'Extra predictions for unknown tickets: {extra}')
        for p in predictions:
            tid = p['ticket_id']
            if p.get('category') not in allowed_categories:
                err(f'{tid}: invalid category {p.get("category")!r}')
            else:
                ok(f'{tid}: category {p["category"]!r} is valid')
            if p.get('priority') not in allowed_priorities:
                err(f'{tid}: invalid priority {p.get("priority")!r}')
            else:
                ok(f'{tid}: priority {p["priority"]!r} is valid')
            expected_route = routing_rules.get(p.get('category',''), '')
            if p.get('route_to') != expected_route:
                err(f'{tid}: route_to {p.get("route_to")!r} != expected {expected_route!r}')
            else:
                ok(f'{tid}: route_to {p["route_to"]!r} matches config')
            reply = p.get('suggested_reply', '')
            word_count = len(reply.split())
            max_words = config.get('reply_style', {}).get('max_words', 80)
            if word_count <= max_words:
                ok(f'{tid}: reply word count {word_count} <= {max_words}')
            else:
                err(f'{tid}: reply word count {word_count} exceeds max_words {max_words}')

    print('\n-- Overrides --')
    if overrides is not None and predictions is not None:
        pred_ids = {p['ticket_id'] for p in predictions}
        for o in overrides:
            tid = o.get('ticket_id','')
            if tid not in pred_ids:
                err(f'Override references unknown ticket_id: {tid}')
            if o.get('new_category') not in allowed_categories:
                err(f'Override {tid}: invalid new_category {o.get("new_category")!r}')
            if o.get('new_priority') not in allowed_priorities:
                err(f'Override {tid}: invalid new_priority {o.get("new_priority")!r}')
        if overrides:
            ok(f'{len(overrides)} override(s) validated')
        else:
            ok('No overrides (empty list is valid)')

    print('\n-- Final queue --')
    if final_queue is not None and tickets is not None:
        ticket_ids = {t['ticket_id'] for t in tickets}
        fq_ids = {e['ticket_id'] for e in final_queue}
        if ticket_ids == fq_ids:
            ok('All tickets present in final_queue.json')
        else:
            err(f'final_queue ticket ID mismatch')
        overridden_ids = {o['ticket_id'] for o in (overrides or [])}
        for e in final_queue:
            tid = e['ticket_id']
            if e.get('final_category') not in allowed_categories:
                err(f'{tid}: invalid final_category {e.get("final_category")!r}')
            if e.get('final_priority') not in allowed_priorities:
                err(f'{tid}: invalid final_priority {e.get("final_priority")!r}')
            expected_route = routing_rules.get(e.get('final_category',''), '')
            if e.get('final_route_to') != expected_route:
                err(f'{tid}: final_route_to {e.get("final_route_to")!r} != expected {expected_route!r}')
            if tid in overridden_ids and not e.get('was_overridden'):
                err(f'{tid}: was_overridden should be True')
            if tid not in overridden_ids and e.get('was_overridden'):
                err(f'{tid}: was_overridden should be False')
        ok('Final queue entries validated')

    _report()

def _report():
    print('\n=== Summary ===')
    print(f'  Errors:   {len(ERRORS)}')
    print(f'  Warnings: {len(WARNINGS)}')
    if ERRORS:
        print('\nValidation FAILED.')
        sys.exit(1)
    else:
        print('\nValidation PASSED.')

if __name__ == '__main__':
    main()

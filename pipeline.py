import sys
import json
from pathlib import Path
from enum import Enum
from dotenv import load_dotenv

load_dotenv()


class Stage(str, Enum):
    INIT = 'INIT'
    INPUTS_LOADED = 'INPUTS_LOADED'
    TICKETS_NORMALIZED = 'TICKETS_NORMALIZED'
    TRIAGE_PREDICTED = 'TRIAGE_PREDICTED'
    HUMAN_REVIEW_COMPLETE = 'HUMAN_REVIEW_COMPLETE'
    FINAL_QUEUE_GENERATED = 'FINAL_QUEUE_GENERATED'
    VALIDATION_COMPLETE = 'VALIDATION_COMPLETE'
    RESULTS_FINALISED = 'RESULTS_FINALISED'


def banner(stage: Stage):
    print(f'\n>>> STAGE: {stage.value}')


def main():
    banner(Stage.INIT)
    print('[pipeline] Starting support-triage pipeline...')

    tickets_path = 'tickets.json'
    config_path = 'triage_config.json'

    if not Path(tickets_path).exists():
        print(f'[pipeline] ERROR: {tickets_path} not found. Please create it first.')
        sys.exit(1)
    if not Path(config_path).exists():
        print(f'[pipeline] ERROR: {config_path} not found. Please create it first.')
        sys.exit(1)

    tickets = json.loads(Path(tickets_path).read_text(encoding='utf-8'))
    config = json.loads(Path(config_path).read_text(encoding='utf-8'))
    print(f'[pipeline] Loaded {len(tickets)} tickets and config with {len(config["allowed_categories"])} categories.')
    banner(Stage.INPUTS_LOADED)

    import normalizer
    normalizer.run(tickets_path, 'normalized_tickets.json')
    banner(Stage.TICKETS_NORMALIZED)

    import predictor
    predictor.run('normalized_tickets.json', config_path, 'triage_predictions.json')
    banner(Stage.TRIAGE_PREDICTED)

    import reviewer
    reviewer.run('triage_predictions.json', config_path, 'review_overrides.json')
    banner(Stage.HUMAN_REVIEW_COMPLETE)

    import queue_generator
    queue_generator.run(
        'triage_predictions.json',
        'review_overrides.json',
        config_path,
        'final_queue.json',
        'queue_summary.md',
        'escalations.json',
    )
    banner(Stage.FINAL_QUEUE_GENERATED)

    import subprocess
    result = subprocess.run([sys.executable, 'validate.py'], capture_output=True, text=True)
    print(result.stdout)
    if result.returncode != 0:
        print('[pipeline] WARNING: Validation reported errors (see above).')
        if result.stderr:
            print(result.stderr)
    banner(Stage.VALIDATION_COMPLETE)

    print('[pipeline] All artifacts generated successfully.')
    print('[pipeline] Output files:')
    for artifact in ['normalized_tickets.json', 'triage_predictions.json', 'review_overrides.json',
                     'final_queue.json', 'queue_summary.md', 'escalations.json', 'llm_calls.jsonl']:
        p = Path(artifact)
        if p.exists():
            print(f'  {artifact} ({p.stat().st_size} bytes)')
    banner(Stage.RESULTS_FINALISED)


if __name__ == '__main__':
    main()

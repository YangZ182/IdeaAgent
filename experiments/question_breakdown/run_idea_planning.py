"""Run transcript-only P1/P2 experiments without importing the web application."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'experiments')]
from _eval_common import complete, MODEL
from ideaagent.idea_cards.extractor import extract_ideas, PROMPT_VERSION
from ideaagent.models import IdeaExtraction
from ideaagent.research.pipeline import plan_research
from ideaagent.transcription.whisperx import load_transcript

BATCH = ROOT / 'artifacts/transcripts/local/ami20-local-20261208-152422'
RUNS = ROOT / 'artifacts/runs/idea_planning'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def fingerprint():
    paths = ['src/ideaagent/idea_cards/extractor.py', 'src/ideaagent/research/pipeline.py',
             'src/ideaagent/models.py', 'src/ideaagent/research/clarification.py',
             'src/ideaagent/transcription/whisperx.py', 'experiments/_eval_common.py', 'experiments/question_breakdown/run_idea_planning.py']
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}


def attempt(operation):
    for index in range(2):
        try:
            return {'status': 'ready', 'result': operation()}
        except (RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            error = str(exc)
        except Exception as exc:
            # HTTP errors from the existing experiment client also remain resumable.
            import requests
            if not isinstance(exc, requests.RequestException):
                raise
            error = str(exc)
    return {'status': 'failed', 'error': error}


def run_meeting(code, folder, manifest, client=complete):
    manifest['current_meeting'] = code
    chunks = load_transcript(BATCH / 'results' / code / 'audio.json')
    idea_path, plan_path = folder / 'ideas.json', folder / 'plans.json'
    extraction = read(idea_path) if idea_path.exists() else {}
    if extraction.get('status') != 'ready':
        manifest['current_idea'] = None
        manifest['phase'] = 'extraction'
        extraction = attempt(lambda: extract_ideas(code, chunks, client).model_dump())
        save(idea_path, extraction)
    if extraction['status'] != 'ready':
        save(plan_path, {'meeting_id': code, 'status': 'blocked', 'plans': []})
        return
    extracted = IdeaExtraction.model_validate(extraction['result'])
    ideas = extracted.ideas
    previous = read(plan_path).get('plans', []) if plan_path.exists() else []
    plans = {item['idea_id']: item for item in previous}
    for idea in ideas:
        if plans.get(idea.idea_id, {}).get('status') == 'ready':
            continue
        manifest['current_idea'] = idea.idea_id
        manifest['phase'] = 'planning'
        result = attempt(lambda: plan_research(chunks, complete=client, target_idea=idea, confirmed_facts=[fact.model_dump() for fact in extracted.confirmed_facts]).model_dump())
        item = {'idea_id': idea.idea_id, 'status': result['status']}
        item.update({'plan': result['result']} if result['status'] == 'ready' else {'error': result['error']})
        plans[idea.idea_id] = item
        save(plan_path, {'meeting_id': code, 'plans': list(plans.values())})
    save(plan_path, {'meeting_id': code, 'status': 'ready' if all(
        x['status'] == 'ready' for x in plans.values()) else 'partial', 'plans': list(plans.values())})


def summarize(folder, manifest):
    rows = {}
    for code in manifest['meetings']:
        ip, pp = folder / code / 'ideas.json', folder / code / 'plans.json'
        ideas = read(ip) if ip.exists() else {}
        plans = read(pp) if pp.exists() else {}
        entries = plans.get('plans', [])
        tasks = [t for p in entries if p['status'] == 'ready' for t in p['plan']['tasks']]
        ids = {c['chunk_index'] for c in load_transcript(ROOT / manifest['inputs'][code]['path'])}
        refs = [i for t in tasks for i in t['evidence_ids']]
        rows[code] = {'status': plans.get('status', 'processing' if ideas.get('status') == 'ready' else ideas.get('status', 'pending')),
                      'ideas': len(ideas.get('result', {}).get('ideas', [])),
                      'questions': len(tasks), 'evidence_references': len(refs),
                      'valid_evidence_references': sum(type(i) is int and i in ids for i in refs), 'source_types': dict(Counter(t['source_type'] for t in tasks)),
                      'questions_per_idea': {p['idea_id']: len(p.get('plan', {}).get('tasks', [])) for p in entries},
                      'failed_ideas': [p['idea_id'] for p in entries if p['status'] != 'ready']}
    summary = {'meetings': rows, 'model_requests': manifest.get('requests', []),
               'source_types': dict(sum((Counter(row['source_types']) for row in rows.values()), Counter())),
               'total_calls': len(manifest.get('requests', [])),
               'token_usage': {key: sum(x.get('usage', {}).get(key, 0) for x in manifest.get('requests', [])) for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')},
               'idea_distribution': dict(Counter(r['ideas'] for r in rows.values())),
               'question_distribution': dict(Counter(n for r in rows.values() for n in r['questions_per_idea'].values()))}
    save(folder / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--meetings', nargs='+')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--resume')
    parser.add_argument('--summary-only', action='store_true')
    args = parser.parse_args()
    if args.resume and Path(args.resume).name != args.resume:
        parser.error('--resume accepts a run ID, not a path')
    if args.summary_only and not args.resume:
        parser.error('--summary-only requires --resume')
    all_codes = [i['id'] for i in read(BATCH / 'manifest.json')['items']]
    codes = all_codes if args.all else args.meetings
    if codes and not set(codes).issubset(all_codes):
        parser.error('Unknown meeting ID')
    run_id = args.resume or datetime.now().strftime('%Y%m%d-%H%M%S')
    folder = RUNS / run_id
    config = {'model': MODEL, 'thinking': 'disabled', 'max_tokens': 4096,
              'prompt_version': PROMPT_VERSION, 'source_hashes': fingerprint()}
    if args.resume:
        manifest = read(folder / 'manifest.json')
        if args.summary_only:
            print(json.dumps(summarize(folder, manifest), ensure_ascii=False, indent=2))
            return
        if manifest['config'] != config:
            raise RuntimeError('Code/model configuration changed. Start a new run.')
        codes = list(dict.fromkeys(manifest['meetings'] + (codes or [])))
    else:
        if folder.exists():
            raise RuntimeError('Run already exists. Use --resume.')
        codes = codes or ['ES2014a', 'IN1009', 'IS1008a']
        manifest = {'run_id': run_id, 'config': config, 'meetings': [], 'inputs': {}, 'requests': []}
    for code in codes:
        path = BATCH / 'results' / code / 'audio.json'
        source = {'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        if code in manifest['inputs'] and manifest['inputs'][code] != source:
            raise RuntimeError(f'{code}: transcript changed. Start a new run.')
        manifest['inputs'][code] = source
    manifest['meetings'] = codes
    save(folder / 'manifest.json', manifest)
    # Observe the existing client's transport to capture usage without a second client.
    import _eval_common
    post = _eval_common.requests.post
    def observed_post(*a, **kw):
        event = {'meeting_id': manifest.get('current_meeting'), 'idea_id': manifest.get('current_idea'), 'phase': manifest.get('phase'), 'at': datetime.now(timezone.utc).isoformat(), 'status': 'failed'}
        manifest['requests'].append(event)
        try:
            response = post(*a, **kw)
            event.update(status='ready' if response.ok else 'failed', usage=response.json().get('usage', {}))
            return response
        finally:
            save(folder / 'manifest.json', manifest)
    _eval_common.requests.post = observed_post
    try:
        for code in codes:
            print(f'{run_id} {code}', flush=True)
            run_meeting(code, folder / code, manifest)
            summary = summarize(folder, manifest)
            manifest['status'] = 'ready' if all(x['status'] == 'ready' for x in summary['meetings'].values()) else 'partial'
            save(folder / 'manifest.json', manifest)
    finally:
        _eval_common.requests.post = post
    print(folder, flush=True)


if __name__ == '__main__':
    main()

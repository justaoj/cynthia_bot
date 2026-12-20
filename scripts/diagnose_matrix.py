"""Are the matrix candidate's overrides wrong by a strong-search standard?

  python3 scripts/diagnose_matrix.py --positions 600 --budget-ms 2000 --workers 4

Runs the matrix candidate on saved positions that already have a 10-second search label and
counts, for the decisions where the matrix replaced the search's move, whether the 10-second
search preferred the matrix move, the original search move, or neither. No games are played.
"""
import argparse
import collections
import gzip
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'runs/engine/versions/struggle_pr29'))
CORPUS = ROOT / 'runs/positions/native_assistance'
ENGINE = None


def run(task):
    global ENGINE
    row, budget_ms = task
    from cynthia.engine.matrix_policy import MatrixEngine
    from cynthia.eval.position_corpus import load_position
    if ENGINE is None:
        ENGINE = MatrixEngine(budget_ms=budget_ms, worlds=4, seed=1)
    tracker, request = load_position(ENGINE, row)
    action = ENGINE.choose(tracker, request)
    report = ENGINE.last_diagnostics.get('matrix', {})
    return {'id': row['id'], 'turn': row.get('turn'), 'chosen': action.command, 'search': report.get('search_move', action.command),
            'reason': (report.get('reason') or 'no search').split(':')[0], 'values': report.get('values'),
            'disagreement': report.get('disagreement'), 'matrix': report.get('matrix'), 'rows': report.get('rows'), 'columns': report.get('columns')}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--positions', type=int, default=600)
    p.add_argument('--budget-ms', type=int, default=2000)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--output', default='runs/eval/matrix_diagnosis.json')
    a = p.parse_args()
    labels = {r['id']: r['label'] for r in map(json.loads, (CORPUS / 'labels.jsonl').read_text().splitlines())}
    with gzip.open(CORPUS / 'positions.jsonl.gz', 'rt') as stream:
        rows = sorted((r for r in map(json.loads, stream) if r['id'] in labels), key=lambda r: hashlib.sha256(r['id'].encode()).hexdigest())[:a.positions]
    with ProcessPoolExecutor(a.workers) as pool:
        results = list(pool.map(run, [(row, a.budget_ms) for row in rows], chunksize=4))
    counts = collections.Counter()
    overrides = []
    for r in results:
        label = labels[r['id']]
        counts['positions'] += 1
        counts['search agrees with 10 s label'] += r['search'] == label
        counts['final choice agrees with 10 s label'] += r['chosen'] == label
        counts['reason: ' + r['reason']] += 1
        if r['chosen'] != r['search']:
            side = 'matrix move' if r['chosen'] == label else 'search move' if r['search'] == label else 'neither'
            counts['override, 10 s label prefers ' + side] += 1
            overrides.append({**r, 'label': label, 'label_prefers': side})
    summary = {'budget_ms': a.budget_ms, 'counts': dict(counts), 'overrides': overrides}
    out = ROOT / a.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + '\n')
    print(json.dumps(dict(counts), indent=1))


if __name__ == '__main__':
    main()

"""Run the matrix candidate on saved positions and report what it did. No games, no opponent, no network.

  python3 scripts/smoke_matrix.py --positions 100 --budget-ms 2000

Prints how often the matrix agreed with search, abstained, overrode or failed, and the time used.
A healthy run has zero "error:" reasons, an override rate well under the old rule's 59%, and
decisions inside the budget. This is a plumbing check, not a strength result.
"""
import argparse
import collections
import gzip
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'runs/engine/versions/struggle_pr29'))      # the pinned native engine build


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--positions', type=int, default=100)
    p.add_argument('--budget-ms', type=int, default=2000)
    p.add_argument('--corpus', default='runs/positions/native_assistance/positions.jsonl.gz')
    p.add_argument('--output', default='runs/eval/matrix_smoke.json')
    a = p.parse_args()
    from cynthia.engine.matrix_policy import MatrixEngine
    from cynthia.eval.position_corpus import load_position
    with gzip.open(ROOT / a.corpus, 'rt') as stream:
        rows = sorted((json.loads(line) for line in stream), key=lambda r: hashlib.sha256(r['id'].encode()).hexdigest())[:a.positions]
    policy = MatrixEngine(budget_ms=a.budget_ms, worlds=4, seed=1)
    reasons, seconds, examples, scored = collections.Counter(), [], [], []
    for row in rows:
        tracker, request = load_position(policy, row)
        started = time.perf_counter()
        action = policy.choose(tracker, request)
        seconds.append(time.perf_counter() - started)
        report = policy.last_diagnostics.get('matrix', {})
        reason = report.get('reason') or ('no search: ' + str(policy.last_diagnostics.get('no_search') or policy.last_diagnostics.get('fallback_reason')))
        reasons[reason.split(':')[0] if reason.startswith('error') else reason] += 1
        scored.append(report.get('positions_scored', 0))
        if reason.startswith('error') and len(examples) < 5:
            examples.append({'id': row['id'], 'reason': reason})
        if report.get('used') and len(examples) < 10:
            examples.append({'id': row['id'], 'search': report['search_move'], 'matrix': action.command, 'values': report['values'], 'disagreement': report['disagreement']})
    summary = {'positions': len(rows), 'budget_ms': a.budget_ms, 'reasons': dict(reasons),
               'override_rate': reasons['matrix override'] / max(1, len(rows)),
               'seconds_mean': sum(seconds) / len(seconds), 'seconds_max': max(seconds),
               'positions_scored_mean': sum(scored) / len(scored), 'examples': examples}
    out = ROOT / a.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k != 'examples'}, indent=1))


if __name__ == '__main__':
    main()

"""Compare two local Foul Play runs that used the same pair offset (same teams, seeds and sides game by game).

  python3 scripts/compare_fp_runs.py runs/eval/fp_default_v1 runs/eval/fp_pivot_v1

Prints each run's score against Foul Play with a 95% interval, the game-by-game difference between the two
runs (the second minus the first) with an interval from resampling team pairs, and the health counters
(timeouts, budget overruns, fallbacks, world errors). Works on unfinished runs: only games both have played count
for the difference.

Games are matched by the server's schedule.jsonl (room -> game index and team pair). Both folders must have
one; without it the script stops instead of guessing from completion order (which does not line games up).
Search compute is reported as Cynthia's native MCTS iterations per decision (from the client's
search_diagnostics, and per searched decision from decisions.jsonl.gz when the probe recorded native_visits).
Foul Play's own compute is not audited here: it runs with a fixed --search-time-ms in both runs.
"""
import gzip
import json
import math
import random
import sys
from pathlib import Path


def require_schedule(folder):
    path = Path(folder) / 'schedule.jsonl'
    if not path.exists():
        raise SystemExit(f'{path} is missing: games cannot be matched to team pairs without the server schedule. '
                         'Refusing to fall back to completion order; use runs made with the paired server hook.')


def load(folder):
    folder = Path(folder)
    require_schedule(folder)
    schedule = {}
    for line in (folder / 'schedule.jsonl').open():
        row = json.loads(line)
        schedule[row['room']] = row
    games = {}
    unscheduled = 0
    for line in (folder / 'client.jsonl').open() if (folder / 'client.jsonl').exists() else []:
        row = json.loads(line)
        slot = schedule.get(row['battle_id'])
        if slot is None:
            unscheduled += 1                # a finished game the schedule does not know: never guess its index
            continue
        index = slot['index']
        diag = row.get('search_diagnostics') or {}
        games[index] = {'win': 1.0 if row['result'] == 'win' else 0.0 if row['result'] == 'loss' else 0.5, 'pair': slot.get('pair', index // 2),
                        'timeouts': row.get('decision_timeouts', 0), 'overruns': row.get('budget_overruns', 0), 'decisions': row.get('decision_count', 0),
                        'fallbacks': diag.get('fallbacks', 0), 'world_errors': diag.get('world_errors', 0),
                        'search_ms': diag.get('native_ms_requested', 0), 'native_visits': diag.get('native_visits', 0),
                        'search_decisions': diag.get('decisions', 0)}
    load.unscheduled[str(folder)] = unscheduled
    return games


load.unscheduled = {}


def probe_iterations(folder):
    """Native iterations per searched decision from the probe's decision record (None when not recorded)."""
    path = Path(folder) / 'decisions.jsonl.gz'
    if not path.exists():
        return None
    counts = []
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            try:
                value = json.loads(line).get('native_visits')
            except json.JSONDecodeError:
                continue                    # a partly written last line of a running probe
            if value is not None:
                counts.append(value)
    searched = [n for n in counts if n > 0]
    if not counts:
        return None
    return {'recorded_decisions': len(counts), 'searched_decisions': len(searched),
            'mean_iterations_per_searched_decision': round(sum(searched) / len(searched), 1) if searched else None}


def interval(values, by, draws=4000, seed=1):
    """95% interval of the mean, resampling whole groups (team pairs)."""
    groups = {}
    for value, key in zip(values, by):
        groups.setdefault(key, []).append(value)
    keys = list(groups)
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [v for key in rng.choices(keys, k=len(keys)) for v in groups[key]]
        means.append(sum(sample) / len(sample))
    means.sort()
    return means[int(0.025 * draws)], means[int(0.975 * draws)]


def describe(name, games):
    if not games:
        return {'run': name, 'games': 0}
    wins = [g['win'] for g in games.values()]
    low, high = interval(wins, [g['pair'] for g in games.values()])
    total = lambda key: sum(g[key] for g in games.values())
    return {'run': name, 'games': len(wins), 'wins': sum(w == 1 for w in wins), 'losses': sum(w == 0 for w in wins),
            'score': round(sum(wins) / len(wins), 4), 'ci95': [round(low, 4), round(high, 4)],
            'timeouts': total('timeouts'), 'budget_overruns': total('overruns'), 'fallbacks': total('fallbacks'), 'world_errors': total('world_errors'),
            'decisions': total('decisions'), 'search_ms_per_decision': round(total('search_ms') / max(1, total('decisions')), 1),
            'native_iterations_per_decision': round(total('native_visits') / max(1, total('search_decisions')), 1),
            'unscheduled_games_skipped': load.unscheduled.get(str(Path(name)), 0), 'probe_iterations': probe_iterations(name)}


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    for folder in sys.argv[1:]:
        require_schedule(folder)
    first, second = load(sys.argv[1]), load(sys.argv[2])
    report = {'first': describe(sys.argv[1], first), 'second': describe(sys.argv[2], second)}
    a, b = report['first'].get('native_iterations_per_decision'), report['second'].get('native_iterations_per_decision')
    if a and b:
        report['iteration_ratio_second_over_first'] = round(b / a, 4)
    shared = sorted(set(first) & set(second))
    if shared:
        diff = [second[i]['win'] - first[i]['win'] for i in shared]
        low, high = interval(diff, [first[i]['pair'] for i in shared])
        report['second_minus_first'] = {'games_in_both': len(shared), 'difference': round(sum(diff) / len(diff), 4), 'ci95': [round(low, 4), round(high, 4)],
                                        'same_result': sum(d == 0 for d in diff), 'second_better': sum(d > 0 for d in diff), 'first_better': sum(d < 0 for d in diff)}
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()

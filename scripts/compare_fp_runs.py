"""Compare two local Foul Play runs that used the same pair offset (same teams, seeds and sides game by game).

  python3 scripts/compare_fp_runs.py runs/eval/fp_default_v1 runs/eval/fp_pivot_v1

Prints each run's score against Foul Play with a 95% interval, the game-by-game difference between the two
runs (the second minus the first) with an interval from resampling team pairs, and the health counters
(timeouts, budget overruns, fallbacks, world errors). Works on unfinished runs: only games both have played count
for the difference.
"""
import json
import math
import random
import sys
from pathlib import Path


def load(folder):
    folder = Path(folder)
    schedule = {}
    if (folder / 'schedule.jsonl').exists():
        for line in (folder / 'schedule.jsonl').open():
            row = json.loads(line)
            schedule[row['room']] = row
    games = {}
    for line in (folder / 'client.jsonl').open() if (folder / 'client.jsonl').exists() else []:
        row = json.loads(line)
        slot = schedule.get(row['battle_id'], {})
        index = slot.get('index', len(games))
        games[index] = {'win': 1.0 if row['result'] == 'win' else 0.0 if row['result'] == 'loss' else 0.5, 'pair': slot.get('pair', index // 2),
                        'timeouts': row.get('decision_timeouts', 0), 'overruns': row.get('budget_overruns', 0), 'decisions': row.get('decision_count', 0),
                        'fallbacks': (row.get('search_diagnostics') or {}).get('fallbacks', 0), 'world_errors': (row.get('search_diagnostics') or {}).get('world_errors', 0),
                        'search_ms': (row.get('search_diagnostics') or {}).get('native_ms_requested', 0)}
    return games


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
            'decisions': total('decisions'), 'search_ms_per_decision': round(total('search_ms') / max(1, total('decisions')), 1)}


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    first, second = load(sys.argv[1]), load(sys.argv[2])
    report = {'first': describe(sys.argv[1], first), 'second': describe(sys.argv[2], second)}
    shared = sorted(set(first) & set(second))
    if shared:
        diff = [second[i]['win'] - first[i]['win'] for i in shared]
        low, high = interval(diff, [first[i]['pair'] for i in shared])
        report['second_minus_first'] = {'games_in_both': len(shared), 'difference': round(sum(diff) / len(diff), 4), 'ci95': [round(low, 4), round(high, 4)],
                                        'same_result': sum(d == 0 for d in diff), 'second_better': sum(d > 0 for d in diff), 'first_better': sum(d < 0 for d in diff)}
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()

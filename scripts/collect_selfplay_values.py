"""Default-vs-default local games that record, at every decision, how the search and the value net rate the position.

  python3 scripts/collect_selfplay_values.py --games 200 --budget-ms 500 --workers 3 --output runs/eval/selfplay_values_v1
  python3 scripts/collect_selfplay_values.py --summarise runs/eval/selfplay_values_v1

Question it answers: is the engine's own evaluation (what the search reports for its chosen move) a
better or worse judge of who wins than our value net? Both are scored against the game's result.
Also keeps every snapshot and request, so the positions can be reused as search-labelled training data.
"""
import argparse
import gzip
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'runs/engine/versions/struggle_pr29'))
ENSEMBLE = None


def play(task):
    global ENSEMBLE
    seed, budget_ms, value_path, reverse = task
    import numpy as np
    from cynthia.client.worker import policy_snapshot, restore
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    from cynthia.engine.default_engine import DefaultEngine
    from cynthia.eval.simulator import Simulator
    from cynthia.learn.value import ValueEnsemble
    from cynthia.learn.value_features import encode, encode_field
    if ENSEMBLE is None:
        ENSEMBLE = ValueEnsemble.load(ROOT / value_path)
    engines = [DefaultEngine(budget_ms=budget_ms, worlds=4, seed=seed * 2 + i) for i in range(2)]
    trackers = [AbilityMovesTracker('p1'), AbilityMovesTracker('p2')]
    offsets, rows = [0, 0], []
    record = {'seed': seed, 'winner': None, 'error': None}
    teams = [{'seed': [seed & 65535, (seed >> 16) & 65535, 2026, n]} for n in (1, 2)]
    try:
        for engine in engines:
            engine.reset_episode()
        with Simulator() as sim:
            state = sim.call(op='init', seed=[seed & 65535, (seed >> 16) & 65535, 7, 6], p1=teams[0], p2=teams[1])
            choices = 0
            while not state['ended']:
                if choices > 5000:
                    raise TimeoutError('5000-choice limit')
                pending = []
                for i in ((1, 0) if reverse else (0, 1)):          # which player is asked first; should not matter
                    view = state['views'][i]
                    request, delta = view['request'], view['log'][offsets[i]:]
                    offsets[i] = len(view['log'])
                    tracker = trackers[i]
                    for line in delta.splitlines():
                        if line.startswith('|turn|'):
                            tracker.turn_moves = []
                        elif line.startswith('|move|') and '[from]' not in line:
                            tracker.turn_moves = getattr(tracker, 'turn_moves', []) + [line.split('|')[2][:2]]
                    engines[i].observe_public(delta, tracker.own)
                    tracker.feed(delta)
                    tracker.update_request(request)
                    if not request or request.get('wait'):
                        continue
                    snapshot = policy_snapshot(tracker)
                    action = engines[i].choose(restore(snapshot), request)
                    d = engines[i].last_diagnostics
                    totals = d.get('root_action_totals') or {}
                    visits = sum(t['visits'] for t in totals.values())
                    chosen = totals.get(action.command)
                    slots, species, moves = encode(snapshot)
                    probability, spread = ENSEMBLE.predict({'slots': slots[None], 'species': species[None], 'moves': moves[None], 'field': encode_field(snapshot)[None]})
                    rows.append({'player': i, 'turn': tracker.turn, 'choice': action.command, 'forced_switch': bool(request.get('forceSwitch')),
                                 'search_value_chosen': chosen['total_score'] / chosen['visits'] if chosen and chosen['visits'] else None,
                                 'search_value_root': sum(t['total_score'] for t in totals.values()) / visits if visits else None,
                                 'net_value': float(probability[0]), 'net_spread': float(spread[0]), 'shares': d.get('shares'),
                                 'snapshot': snapshot, 'request': request})
                    pending.append((i, action))
                if not pending:
                    raise RuntimeError('no requests before the battle ended')
                for i, action in pending:
                    state = sim.call(op='choose', side='p' + str(i + 1), choice=action.command)
                    choices += 1
            record['winner'] = {'Cynthia 1': 0, 'Cynthia 2': 1}.get(state['winner'])
            record['turns'] = state['turn']
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    record['rows'] = rows
    return record


def summarise(out):
    import numpy as np
    data = {'search_value_chosen': [], 'search_value_root': [], 'net_value': []}
    turns, labels, games, first_player_wins = [], [], 0, 0
    for path in sorted(out.glob('game_*.json.gz')):
        with gzip.open(path, 'rt') as stream:
            game = json.load(stream)
        if game['winner'] is None:
            continue
        games += 1
        first_player_wins += game['winner'] == 0
        for row in game['rows']:
            if row['forced_switch'] or any(row[k] is None for k in data):
                continue
            for k in data:
                data[k].append(row[k])
            turns.append(row['turn'])
            labels.append(float(row['player'] == game['winner']))
    turns, labels = np.array(turns), np.array(labels)
    report = {'games': games, 'positions': int(len(labels)), 'player_1_win_rate': first_player_wins / max(1, games)}
    for name, values in data.items():
        v = np.clip(np.array(values), 0, 1)
        report[name] = {'brier': float(np.mean((v - labels) ** 2)), 'accuracy': float(np.mean((v >= 0.5) == (labels == 1))),
                        'mean': float(v.mean()),
                        'by_turn': {f'{lo}-{hi}': {'n': int(m.sum()), 'accuracy': float(np.mean((v[m] >= 0.5) == (labels[m] == 1))), 'brier': float(np.mean((v[m] - labels[m]) ** 2))}
                                    for lo, hi in ((1, 5), (6, 15), (16, 30), (31, 999)) for m in [(turns >= lo) & (turns <= hi)] if m.any()}}
    v, n = np.clip(np.array(data['search_value_chosen']), 0, 1), np.array(data['net_value'])
    report['agreement_on_who_is_ahead'] = float(np.mean((v >= 0.5) == (n >= 0.5)))
    report['correlation'] = float(np.corrcoef(v, n)[0, 1])
    (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report, indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--summarise')
    p.add_argument('--games', type=int, default=200)
    p.add_argument('--budget-ms', type=int, default=500)
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--reverse-order', action='store_true', help='ask player 2 before player 1 each turn (seat-bias check)')
    p.add_argument('--seed-offset', type=int, default=860000)
    p.add_argument('--value', default='runs/models/value_ensemble_v4/ensemble.pt')
    p.add_argument('--output', default='runs/eval/selfplay_values_v1')
    a = p.parse_args()
    if a.summarise:
        return summarise(ROOT / a.summarise)
    out = ROOT / a.output
    out.mkdir(parents=True, exist_ok=True)
    todo = [k for k in range(a.games) if not (out / f'game_{k:04}.json.gz').exists()]
    started = time.monotonic()
    with ProcessPoolExecutor(a.workers) as pool:
        for k, record in zip(todo, pool.map(play, [(a.seed_offset + k, a.budget_ms, a.value, a.reverse_order) for k in todo])):
            with gzip.open(out / f'game_{k:04}.json.gz', 'wt') as stream:
                json.dump(record, stream, default=lambda value: sorted(value) if isinstance(value, (set, frozenset)) else str(value))
            print(f'game {k}: winner {record["winner"]}, {len(record["rows"])} decisions, error {record["error"]}, {int(time.monotonic() - started)} s', flush=True)
    summarise(out)


if __name__ == '__main__':
    main()

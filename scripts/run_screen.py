"""Paired game screen: a candidate engine against the current default, same budget for both.

  python3 scripts/run_screen.py --candidate matrix --budget-ms 2000 --pair-offset 840000 --output runs/eval/matrix_screen_v1

Each pair is two games on the same teams and battle seed with the sides swapped, so a pair scores
0, 1/4, 1/2, 3/4 or 1 for the candidate. A pentanomial sequential test (H0 50%, H1 55%, alpha =
beta = 0.05) stops the run as soon as the result is clear, or after 800 games. Both engines run
in the same process on one native thread each, through the same snapshot path as the real client.

The run is resumable (finished pairs are kept in pairs.jsonl) and always uses pairs in order, so
stopping does not depend on which games happened to finish first.
Validity, checked at the end: no crashes or illegal choices; the candidate's mean decision time at
most 1.05x the default's; at most 10% of candidate decisions starved of time; at most 2% of
decisions over the budget. A screen that fails validity says nothing about strength.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# The native engine build. Default: the pinned build. --engine-version selects another folder under
# runs/engine/versions/ (set through the environment so that worker processes pick it up too).
ENGINE_VERSION = os.environ.get('CYNTHIA_ENGINE_VERSION', 'struggle_pr29')
sys.path.insert(0, str(ROOT / 'runs/engine/versions' / ENGINE_VERSION))

OVERRUN_ALLOWANCE_MS = 250


def make_engine(kind, budget_ms, seed):
    if kind == 'default':
        from cynthia.engine.default_engine import DefaultEngine
        return DefaultEngine(budget_ms=budget_ms, worlds=4, seed=seed)
    if kind == 'matrix':
        from cynthia.engine.matrix_policy import MatrixEngine
        return MatrixEngine(budget_ms=budget_ms, worlds=4, seed=seed)
    if kind == 'pivot':
        from cynthia.engine.pivot_fix import PivotEngine
        return PivotEngine(budget_ms=budget_ms, worlds=4, seed=seed)
    raise ValueError('unknown engine: ' + kind)


def play(task):
    """One game. The candidate is player 1 unless ``swap``. Returns a JSON-ready record."""
    seed, swap, candidate, budget_ms, params = task
    from cynthia.client.worker import policy_snapshot, restore
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    from cynthia.eval.simulator import Simulator
    kinds = ['default', candidate] if swap else [candidate, 'default']
    # Engine numbers (tunable build only): the candidate side searches with ``params``, the other side with the
    # build's defaults. The numbers are process-wide, so they are set before every decision.
    side_params = [None, params] if swap else [params, None]
    if params is not None:
        import poke_engine
        model = os.environ.get('CYNTHIA_NET_MODEL')
        if model and not getattr(poke_engine, '_cynthia_net_loaded', False):     # learned leaf evaluator (engine v3): once per worker
            poke_engine.load_net(str(ROOT / model))
            poke_engine._cynthia_net_loaded = True
    engines = [make_engine(kind, budget_ms, seed * 2 + i) for i, kind in enumerate(kinds)]
    trackers = [AbilityMovesTracker('p1'), AbilityMovesTracker('p2')]
    offsets = [0, 0]
    stats = [{'decisions': 0, 'seconds': 0.0, 'over_budget': 0, 'matrix': {}} for _ in kinds]
    record = {'seed': seed, 'swap': swap, 'score': None, 'error': None}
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
                for i, view in enumerate(state['views']):
                    request, delta = view['request'], view['log'][offsets[i]:]
                    offsets[i] = len(view['log'])
                    tracker = trackers[i]
                    for line in delta.splitlines():                       # same bookkeeping as the client
                        if line.startswith('|turn|'):
                            tracker.turn_moves = []
                        elif line.startswith('|move|') and '[from]' not in line:
                            tracker.turn_moves = getattr(tracker, 'turn_moves', []) + [line.split('|')[2][:2]]
                    engines[i].observe_public(delta, tracker.own)
                    tracker.feed(delta)
                    tracker.update_request(request)
                    if not request or request.get('wait'):
                        continue
                    if params is not None:
                        poke_engine.reset_params()
                        if side_params[i]:
                            poke_engine.set_params(side_params[i])
                    started = time.perf_counter()
                    action = engines[i].choose(restore(policy_snapshot(tracker)), request)
                    elapsed = time.perf_counter() - started
                    s = stats[i]
                    s['decisions'] += 1
                    s['seconds'] += elapsed
                    s['over_budget'] += elapsed * 1000 > budget_ms + OVERRUN_ALLOWANCE_MS
                    reason = (engines[i].last_diagnostics.get('matrix') or {}).get('reason')
                    if reason:
                        key = reason.split(':')[0]
                        s['matrix'][key] = s['matrix'].get(key, 0) + 1
                    pending.append((i, action))
                if not pending:
                    raise RuntimeError('no requests before the battle ended')
                for i, action in pending:
                    state = sim.call(op='choose', side='p' + str(i + 1), choice=action.command)
                    choices += 1
            candidate_name = 'Cynthia 2' if swap else 'Cynthia 1'
            record['score'] = 0.5 if not state['winner'] else float(state['winner'] == candidate_name)
            record['turns'] = state['turn']
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    record['candidate'], record['default'] = (stats[1], stats[0]) if swap else (stats[0], stats[1])
    return record


def summarise(pairs, candidate, budget_ms, max_games):
    from cynthia.eval.pentanomial import pentanomial_sprt
    from cynthia.eval.statistics import paired_interval
    games = [g for pair in pairs for g in pair['games']]
    crashed = [g for g in games if g['error']]
    scores = [sum(g['score'] for g in pair['games']) / 2 for pair in pairs if not any(g['error'] for g in pair['games'])]
    total = lambda side, key: sum(g[side][key] for g in games)
    decisions = max(1, total('candidate', 'decisions'))
    matrix = {}
    for g in games:
        for key, count in g['candidate']['matrix'].items():
            matrix[key] = matrix.get(key, 0) + count
    ratio = (total('candidate', 'seconds') / decisions) / max(1e-9, total('default', 'seconds') / max(1, total('default', 'decisions')))
    starved = matrix.get('out of time', 0) / decisions
    over = (total('candidate', 'over_budget') + total('default', 'over_budget')) / max(1, decisions + total('default', 'decisions'))
    checks = {'no crashes': not crashed, 'compute ratio <= 1.05': ratio <= 1.05, 'starved <= 10%': starved <= 0.10, 'over budget <= 2%': over <= 0.02}
    wins = sum(g['score'] == 1 for g in games if not g['error'])
    losses = sum(g['score'] == 0 for g in games if not g['error'])
    return {'candidate': candidate, 'budget_ms': budget_ms, 'pairs': len(pairs), 'games': len(games), 'wins': wins, 'losses': losses,
            'ties': len(games) - len(crashed) - wins - losses, 'score': sum(scores) / len(scores) if scores else None,
            'ci95_paired': paired_interval(scores), 'sprt': pentanomial_sprt(scores, max_games=max_games) if scores else None,
            'valid': all(checks.values()), 'validity': checks, 'compute_ratio': ratio, 'starved_fraction': starved,
            'over_budget_fraction': over, 'crashes': [g['error'] for g in crashed][:10],
            'candidate_decisions': decisions, 'matrix_reasons': matrix,
            'override_rate': matrix.get('matrix override', 0) / decisions}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--candidate', default='matrix', choices=['matrix', 'pivot', 'default'])
    p.add_argument('--budget-ms', type=int, default=2000)
    p.add_argument('--pair-offset', type=int, required=True, help='first pair seed; use a fresh one for every screen')
    p.add_argument('--output', required=True, help='directory for pairs.jsonl and report.json')
    p.add_argument('--max-games', type=int, default=800)
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--net-model', default=None, help='model file (relative to the repo) for the learned leaf evaluator, engine v3 only; active where the candidate numbers set net_mix')
    p.add_argument('--fixed-length', action='store_true', help='play all --max-games even after the sequential test has decided (for measuring small effects)')
    p.add_argument('--engine-version', default='struggle_pr29', help='folder under runs/engine/versions/ used by BOTH sides')
    p.add_argument('--candidate-params', default=None,
                   help='JSON of engine numbers for the candidate side, e.g. \'{"exploration": 0.7}\'; needs a tunable engine build. '
                        'Use {} to run the tunable build with default numbers on both sides.')
    a = p.parse_args()
    if a.net_model:
        os.environ['CYNTHIA_NET_MODEL'] = a.net_model
    if a.engine_version != ENGINE_VERSION:                     # re-run with the engine path set before anything imports it
        os.environ['CYNTHIA_ENGINE_VERSION'] = a.engine_version
        os.execv(sys.executable, [sys.executable] + sys.argv)
    params = json.loads(a.candidate_params) if a.candidate_params is not None else None
    if params is not None:
        import poke_engine
        if not hasattr(poke_engine, 'set_params'):
            raise SystemExit('--candidate-params needs a tunable engine build; ' + a.engine_version + ' has no set_params.')
        poke_engine.set_params(params); poke_engine.reset_params()          # rejects unknown names before any game starts
        if a.net_model:
            poke_engine.load_net(str(ROOT / a.net_model)); poke_engine.unload_net()   # rejects a bad model file before any game starts
    out = ROOT / a.output
    out.mkdir(parents=True, exist_ok=True)
    journal = out / 'pairs.jsonl'
    pairs = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    settings = {'candidate': a.candidate, 'budget_ms': a.budget_ms, 'pair_offset': a.pair_offset}
    if a.engine_version != 'struggle_pr29' or params is not None:
        settings.update(engine_version=a.engine_version, candidate_params=params)
    if a.net_model:
        settings.update(net_model=a.net_model)
    if pairs and pairs[0]['settings'] != settings:
        raise SystemExit('This output directory holds a screen with different settings; use a new one.')
    report = summarise(pairs, a.candidate, a.budget_ms, a.max_games) if pairs else None
    with ProcessPoolExecutor(a.workers) as pool:
        while len(pairs) * 2 < a.max_games and not (not a.fixed_length and report and report['sprt'] and report['sprt']['decision'] != 'continue') and not (report and report['crashes']):
            batch = range(len(pairs), min(len(pairs) + a.workers, a.max_games // 2))
            tasks = [(a.pair_offset + k, swap, a.candidate, a.budget_ms, params) for k in batch for swap in (False, True)]
            results = list(pool.map(play, tasks))
            for n, k in enumerate(batch):
                pairs.append({'pair': k, 'settings': settings, 'games': results[2 * n:2 * n + 2]})
                with journal.open('a') as stream:
                    stream.write(json.dumps(pairs[-1]) + '\n')
            report = summarise(pairs, a.candidate, a.budget_ms, a.max_games)
            (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')
            sprt = report['sprt'] or {}
            print(f"{report['games']} games: {report['wins']}-{report['losses']}, score {report['score']}, "
                  f"LLR {sprt.get('log_likelihood_ratio', 0):+.2f} [{sprt.get('lower_bound', 0):.2f}, {sprt.get('upper_bound', 0):.2f}], "
                  f"overrides {report['override_rate']:.1%}, valid so far {report['valid']}", flush=True)
    if report:
        print(json.dumps({k: report[k] for k in ('games', 'wins', 'losses', 'score', 'ci95_paired', 'valid', 'validity', 'compute_ratio', 'override_rate', 'matrix_reasons', 'crashes')}, indent=1))
        print('decision:', (report['sprt'] or {}).get('decision'), '| a batch of pairs is tested together, so the stop can come up to', a.workers - 1, 'pairs late')


if __name__ == '__main__':
    main()

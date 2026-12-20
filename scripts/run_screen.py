"""Paired game screen: a candidate engine against the current default, same budget for both.

  python3 scripts/run_screen.py --candidate matrix --budget-ms 2000 --pair-offset 840000 --output runs/eval/matrix_screen_v1
  python3 scripts/run_screen.py --candidate pivot --iterations 20000 --h1 0.525 --seed-file runs/eval/seeds_v1.json --output runs/eval/pivot_iter_v1

Each pair is two games on the same teams and battle seed with the sides swapped, so a pair scores
0, 1/4, 1/2, 3/4 or 1 for the candidate. A pentanomial sequential test (default H0 50%, H1 55%, alpha =
beta = 0.05; set with --h0/--h1/--alpha/--beta) stops the run as soon as the result is clear, or after
--max-games (default 800), in which case the decision is reported as 'inconclusive'. Both engines run
in the same process on one native thread each, through the same snapshot path as the real client.

Budgets. --budget-ms (default) gives both sides the same wall-clock budget per decision. --iterations N
instead makes every native search run exactly N MCTS iterations per sampled world per decision, so both
sides get identical search compute regardless of machine load (the wall budget then only bounds the
pre-search work and is not a validity check). Engines at their default settings are unchanged by this
script: without --iterations every search is time-limited exactly as before.

Pairs. By default pair k uses seed --pair-offset + k. --seed-file runs pairs from a JSON list of pair
seeds instead (in list order), e.g. a balanced set built with scripts/build_seed_set.py.

Scheduling. Games run on a continuous pool (a new game starts as soon as a worker is free; default
workers = CPU count - 1). The sequential test only ever reads the finished prefix of pairs in pair
order (a pair counts once it and every earlier pair are finished), so the decision and the stopping
point do not depend on which games happened to finish first or on the number of workers. Games still
running after the stop are discarded (written to overflow.jsonl for reference, never to the report).

The run is resumable (finished pairs are kept in pairs.jsonl, in pair order).
Validity, checked at the end: no crashes or illegal choices; equal search compute, measured in native
MCTS iterations per searched decision: the candidate/default ratio must be exactly 1 with --iterations
and within [0.95, 1.05] with --budget-ms (wall-time ratio is still reported as an extra number; journals
from before iteration counts were recorded fall back to the old wall-time check); at most 10% of
candidate decisions starved of time; with --budget-ms, at most 2% of decisions over the budget.
A screen that fails validity says nothing about strength.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# The native engine build. Default: the pinned build. --engine-version selects another folder under
# runs/engine/versions/ (set through the environment so that worker processes pick it up too).
ENGINE_VERSION = os.environ.get('CYNTHIA_ENGINE_VERSION', 'struggle_pr29')
sys.path.insert(0, str(ROOT / 'runs/engine/versions' / ENGINE_VERSION))

OVERRUN_ALLOWANCE_MS = 250
ITERATION_RATIO_TOLERANCE = 0.05          # time budgets: candidate/default native iterations within [0.95, 1.05]


def make_engine(kind, budget_ms, seed, iterations=0):
    """``iterations`` > 0: iteration-limited native search (N per world per decision); 0: time-limited, unchanged."""
    extra = {'iterations': iterations} if iterations else {}
    if kind == 'default':
        from cynthia.engine.default_engine import DefaultEngine
        return DefaultEngine(budget_ms=budget_ms, worlds=4, seed=seed, **extra)
    if kind == 'matrix':
        from cynthia.engine.matrix_policy import MatrixEngine
        return MatrixEngine(budget_ms=budget_ms, worlds=4, seed=seed, **extra)
    if kind == 'pivot':
        from cynthia.engine.pivot_fix import PivotEngine
        return PivotEngine(budget_ms=budget_ms, worlds=4, seed=seed, **extra)
    raise ValueError('unknown engine: ' + kind)


def engine_seed(seed, index, salt=0):
    """Engine RNG seed for side ``index``; salt 0 is the historical seed, other salts give independent replays."""
    return seed * 2 + index if not salt else (seed * 2 + index) ^ (salt * 0x9E3779B97F4A7C15 & (2 ** 62 - 1))


def play(task):
    """One game. The candidate is player 1 unless ``swap``. Returns a JSON-ready record."""
    seed, swap, candidate, budget_ms, params = task[:5]
    iterations = task[5] if len(task) > 5 else 0       # native iterations per world per decision; 0 = time budget
    salt = task[6] if len(task) > 6 else 0             # engine RNG salt (scripts/build_seed_set.py replays); 0 = default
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
    engines = [make_engine(kind, budget_ms, engine_seed(seed, i, salt), iterations) for i, kind in enumerate(kinds)]
    trackers = [AbilityMovesTracker('p1'), AbilityMovesTracker('p2')]
    offsets = [0, 0]
    # iterations: native MCTS iterations (sum of total_visits over worlds) per decision, in decision order.
    stats = [{'decisions': 0, 'seconds': 0.0, 'over_budget': 0, 'matrix': {}, 'iterations': []} for _ in kinds]
    record = {'seed': seed, 'swap': swap, 'score': None, 'error': None}
    if salt:
        record['salt'] = salt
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
                    s['iterations'].append(int(engines[i].last_diagnostics.get('native_visits', 0) or 0))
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
            record['winner_seat'] = {'Cynthia 1': 'p1', 'Cynthia 2': 'p2'}.get(state['winner'])     # None for a tie
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    record['candidate'], record['default'] = (stats[1], stats[0]) if swap else (stats[0], stats[1])
    return record


def compute_audit(games, iterations=0):
    """Search compute per side: native iterations per searched decision (decisions that ran at least one search)."""
    audit = {}
    for side in ('candidate', 'default'):
        counts = [n for g in games for n in g[side].get('iterations') or []]
        searched = [n for n in counts if n > 0]
        decisions = sum(g[side]['decisions'] for g in games)
        audit[side] = {'decisions': decisions, 'recorded_decisions': len(counts), 'searched_decisions': len(searched),
                       'mean_iterations_per_decision': sum(counts) / len(counts) if counts else None,
                       'mean_iterations_per_searched_decision': sum(searched) / len(searched) if searched else None,
                       'min_iterations_searched': min(searched) if searched else None,
                       'max_iterations_searched': max(searched) if searched else None,
                       'wall_seconds_per_decision': sum(g[side]['seconds'] for g in games) / max(1, decisions)}
    c, d = audit['candidate']['mean_iterations_per_searched_decision'], audit['default']['mean_iterations_per_searched_decision']
    audit['iteration_ratio'] = c / d if c is not None and d else None
    # Iteration counts are complete only when every decision recorded one (journals from older versions have none).
    audit['complete'] = all(audit[side]['recorded_decisions'] == audit[side]['decisions'] for side in ('candidate', 'default'))
    if iterations:
        audit['expected_iterations_per_world'] = iterations
    return audit


def summarise(pairs, candidate, budget_ms, max_games, iterations=0, h0=0.5, h1=0.55, alpha=0.05, beta=0.05, cap_reached=False):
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
    audit = compute_audit(games, iterations)
    it_ratio = audit['iteration_ratio']
    checks = {'no crashes': not crashed}
    if audit['complete'] and it_ratio is not None:
        if iterations:
            checks['iteration ratio == 1'] = abs(it_ratio - 1) < 1e-12
        else:
            checks['0.95 <= iteration ratio <= 1.05'] = 1 - ITERATION_RATIO_TOLERANCE <= it_ratio <= 1 + ITERATION_RATIO_TOLERANCE
    elif games and not audit['complete']:
        checks['compute ratio <= 1.05'] = ratio <= 1.05          # legacy journals without iteration counts: wall time
    else:
        checks['iteration ratio measured'] = False if games else True
    checks['starved <= 10%'] = starved <= 0.10
    if not iterations:
        checks['over budget <= 2%'] = over <= 0.02
    wins = sum(g['score'] == 1 for g in games if not g['error'])
    losses = sum(g['score'] == 0 for g in games if not g['error'])
    sprt = pentanomial_sprt(scores, p0=h0, p1=h1, alpha=alpha, beta=beta, max_games=max_games) if scores else None
    if sprt and sprt['decision'] == 'continue' and cap_reached:
        sprt['decision'] = 'inconclusive'          # the game cap was reached before either bound
    return {'candidate': candidate, 'budget_ms': budget_ms, 'iterations': iterations or None,
            'budget_kind': 'iterations' if iterations else 'wall_ms', 'pairs': len(pairs), 'games': len(games), 'wins': wins, 'losses': losses,
            'ties': len(games) - len(crashed) - wins - losses, 'score': sum(scores) / len(scores) if scores else None,
            'ci95_paired': paired_interval(scores), 'sprt': sprt,
            'valid': all(checks.values()), 'validity': checks, 'iteration_ratio': it_ratio, 'compute_audit': audit,
            'compute_ratio': ratio, 'wall_ratio': ratio, 'starved_fraction': starved,
            'over_budget_fraction': over, 'crashes': [g['error'] for g in crashed][:10],
            'candidate_decisions': decisions, 'matrix_reasons': matrix,
            'override_rate': matrix.get('matrix override', 0) / decisions}


def load_seed_file(path):
    """Pair seeds from a JSON list (or an object with a 'seeds' list), as written by scripts/build_seed_set.py."""
    data = json.loads(Path(path).read_text())
    seeds = data['seeds'] if isinstance(data, dict) else data
    if not seeds or not all(isinstance(x, int) and x >= 0 for x in seeds):
        raise SystemExit('--seed-file must hold a non-empty JSON list of non-negative integer pair seeds')
    if len(set(seeds)) != len(seeds):
        raise SystemExit('--seed-file has repeated seeds')
    return seeds


def stop_reason(report, fixed_length):
    """Why the screen stops after this prefix of pairs (None: keep going)."""
    if report is None:
        return None
    if report['crashes']:
        return 'crash'
    if not fixed_length and report['sprt'] and report['sprt']['decision'] not in ('continue', 'inconclusive'):
        return 'sequential test'
    return None


def run_pairs(pool, workers, first, last, task_for, on_pair, should_stop):
    """Play pairs first..last-1 on a continuous pool and hand finished pairs to ``on_pair`` strictly in pair order.

    A new game is submitted whenever a worker frees up. ``on_pair(k, games)`` is called for pair k only after
    pairs first..k are all finished, and ``should_stop()`` is checked after each such call, so the stopping
    point depends only on pair order. Returns the games of pairs beyond the stopping point that finished anyway.
    """
    queue = [(k, swap) for k in range(first, last) for swap in (False, True)]
    running, finished, next_pair = {}, {}, first
    stopped = False
    while (queue or running) and not stopped:
        while queue and len(running) < workers:
            k, swap = queue.pop(0)
            running[pool.submit(play, task_for(k, swap))] = (k, swap)
        done, _ = wait(running, return_when=FIRST_COMPLETED)
        for future in done:
            k, swap = running.pop(future)
            finished.setdefault(k, {})[swap] = future.result()
        while not stopped and len(finished.get(next_pair, {})) == 2:
            games = finished.pop(next_pair)
            on_pair(next_pair, [games[False], games[True]])
            next_pair += 1
            stopped = should_stop()
    overflow = []
    if running:
        print(f'stopping: waiting for {len(running)} running game(s) to finish (discarded)', flush=True)
        for future in running:
            try:
                overflow.append(future.result())
            except Exception as error:
                overflow.append({'error': type(error).__name__ + ': ' + str(error)})
    for k in sorted(finished):
        overflow.extend(finished[k].values())
    return overflow


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--candidate', default='matrix', choices=['matrix', 'pivot', 'default'])
    p.add_argument('--budget-ms', type=int, default=2000, help='wall-clock budget per decision (both sides); the budget unless --iterations is given')
    p.add_argument('--iterations', type=int, default=0,
                   help='iteration-limited search: exactly N native MCTS iterations per sampled world per decision, both sides '
                        '(0 = time-limited search with --budget-ms, the default)')
    p.add_argument('--pair-offset', type=int, default=None, help='first pair seed; use a fresh one for every screen (required unless --seed-file)')
    p.add_argument('--seed-file', default=None, help='JSON list of pair seeds (scripts/build_seed_set.py); pairs are played in list order')
    p.add_argument('--output', required=True, help='directory for pairs.jsonl and report.json')
    p.add_argument('--max-games', type=int, default=800)
    p.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2) - 1), help='parallel games (default: CPU count - 1)')
    p.add_argument('--h0', type=float, default=0.50, help='sequential test null score (pair-score mean), default 0.50')
    p.add_argument('--h1', type=float, default=0.55, help='sequential test alternative score, default 0.55 (e.g. 0.525 for small effects)')
    p.add_argument('--alpha', type=float, default=0.05, help='false-positive rate of the sequential test')
    p.add_argument('--beta', type=float, default=0.05, help='false-negative rate of the sequential test')
    p.add_argument('--net-model', default=None, help='model file (relative to the repo) for the learned leaf evaluator, engine v3 only; active where the candidate numbers set net_mix')
    p.add_argument('--fixed-length', action='store_true', help='play all --max-games even after the sequential test has decided (for measuring small effects)')
    p.add_argument('--engine-version', default='struggle_pr29', help='folder under runs/engine/versions/ used by BOTH sides')
    p.add_argument('--candidate-params', default=None,
                   help='JSON of engine numbers for the candidate side, e.g. \'{"exploration": 0.7}\'; needs a tunable engine build. '
                        'Use {} to run the tunable build with default numbers on both sides.')
    a = p.parse_args()
    if a.pair_offset is None and a.seed_file is None:
        p.error('give --pair-offset or --seed-file')
    if a.pair_offset is not None and a.seed_file is not None:
        p.error('--pair-offset and --seed-file are alternatives')
    if a.iterations < 0 or a.workers < 1:
        p.error('--iterations must be >= 0 and --workers >= 1')
    if not 0 < a.h0 < a.h1 < 1 or not 0 < a.alpha < 1 or not 0 < a.beta < 1:
        p.error('need 0 < h0 < h1 < 1 and alpha, beta in (0, 1)')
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
    seeds = load_seed_file(a.seed_file) if a.seed_file else None
    pair_cap = a.max_games // 2 if seeds is None else min(a.max_games // 2, len(seeds))
    seed_of = (lambda k: a.pair_offset + k) if seeds is None else (lambda k: seeds[k])
    out = ROOT / a.output
    out.mkdir(parents=True, exist_ok=True)
    journal = out / 'pairs.jsonl'
    pairs = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    settings = {'candidate': a.candidate, 'budget_ms': a.budget_ms, 'pair_offset': a.pair_offset}
    if a.engine_version != 'struggle_pr29' or params is not None:
        settings.update(engine_version=a.engine_version, candidate_params=params)
    if a.net_model:
        settings.update(net_model=a.net_model)
    if a.iterations:
        settings.update(iterations=a.iterations)
    if seeds is not None:
        settings.update(seed_file=a.seed_file, seed_count=len(seeds), seed_list_head=seeds[:8])
    if pairs and pairs[0]['settings'] != settings:
        raise SystemExit('This output directory holds a screen with different settings; use a new one.')
    test = dict(iterations=a.iterations, h0=a.h0, h1=a.h1, alpha=a.alpha, beta=a.beta)
    summary = lambda: summarise(pairs, a.candidate, a.budget_ms, a.max_games, cap_reached=len(pairs) >= pair_cap, **test)
    report = summary() if pairs else None

    def on_pair(k, games):
        nonlocal report
        pairs.append({'pair': k, 'settings': settings, 'games': games})
        with journal.open('a') as stream:
            stream.write(json.dumps(pairs[-1]) + '\n')
        report = summary()
        (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')
        sprt = report['sprt'] or {}
        print(f"{report['games']} games: {report['wins']}-{report['losses']}, score {report['score']}, "
              f"LLR {sprt.get('log_likelihood_ratio', 0):+.2f} [{sprt.get('lower_bound', 0):.2f}, {sprt.get('upper_bound', 0):.2f}], "
              f"iteration ratio {report['iteration_ratio'] if report['iteration_ratio'] is None else round(report['iteration_ratio'], 4)}, "
              f"overrides {report['override_rate']:.1%}, valid so far {report['valid']}", flush=True)

    def task_for(k, swap):
        return (seed_of(k), swap, a.candidate, a.budget_ms, params, a.iterations)

    if len(pairs) < pair_cap and not stop_reason(report, a.fixed_length):
        with ProcessPoolExecutor(a.workers) as pool:
            overflow = run_pairs(pool, a.workers, len(pairs), pair_cap, task_for, on_pair, lambda: stop_reason(report, a.fixed_length))
        if overflow:
            with (out / 'overflow.jsonl').open('a') as stream:
                for game in overflow:
                    stream.write(json.dumps(game) + '\n')
    if report:
        (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')     # also after a resume that played nothing
        print(json.dumps({k: report[k] for k in ('games', 'wins', 'losses', 'score', 'ci95_paired', 'valid', 'validity', 'iteration_ratio',
                                                 'wall_ratio', 'override_rate', 'matrix_reasons', 'crashes')}, indent=1))
        audit = report['compute_audit']
        print('mean native iterations per searched decision: candidate', audit['candidate']['mean_iterations_per_searched_decision'],
              '| default', audit['default']['mean_iterations_per_searched_decision'])
        print('decision:', (report['sprt'] or {}).get('decision'),
              f"| H0 {a.h0} vs H1 {a.h1}, alpha {a.alpha}, beta {a.beta}; pairs are tested strictly in pair order")


if __name__ == '__main__':
    main()

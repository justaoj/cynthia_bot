"""Measuring-tool changes (harness v2): iteration budgets, compute audit, ordered continuous pool, test bounds,
seed sets and the Foul Play comparison guard. The default (time-limited) search path must be unchanged."""
import importlib.util
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('run_screen', ROOT / 'scripts/run_screen.py')
screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen)


# ----- default path unchanged ------------------------------------------------------------------
def _old_default_engine():
    """cynthia/engine/default_engine.py before harness v2 (frozen copy in tests/fixtures), loaded as a sibling module."""
    source = (ROOT / 'tests' / 'fixtures' / 'default_engine_pre_v2.py').read_text()
    module = types.ModuleType('cynthia.engine._default_engine_pre_v2')
    module.__package__ = 'cynthia.engine'
    exec(compile(source, 'default_engine_pre_v2.py', 'exec'), module.__dict__)
    return module


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def perf_counter(self):
        self.now += 0.003          # every clock read advances 3 ms: deterministic time-limited allocation
        return self.now


def _fake_search(calls):
    from poke_engine import monte_carlo_tree_search as real

    def fake(state, **kwargs):
        calls.append(dict(kwargs))             # the exact keyword arguments the engine passed
        result = real(state, duration_ms=1, iterations=1, threads=1)      # option names only
        side = lambda options: [types.SimpleNamespace(move_choice=x.move_choice, visits=10 * (i + 1), total_score=5.0 * (i + 1))
                                for i, x in enumerate(sorted(options, key=lambda x: x.move_choice))]
        one, two = side(result.side_one), side(result.side_two)
        return types.SimpleNamespace(side_one=one, side_two=two, total_visits=sum(x.visits for x in one))
    return fake


def _decide(engine_module, monkeypatch, **kwargs):
    from cynthia.client.worker import policy_snapshot, restore
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    from cynthia.eval.simulator import Simulator
    from cynthia.engine import floor
    calls, clock = [], FakeClock()
    monkeypatch.setattr(floor, 'monte_carlo_tree_search', _fake_search(calls))
    monkeypatch.setattr(floor, 'time', clock)
    monkeypatch.setattr(engine_module, 'time', clock)
    policy = engine_module.DefaultEngine(budget_ms=60, worlds=3, seed=11, **kwargs)
    policy.reset_episode()
    with Simulator() as sim:
        state = sim.call(op='init', seed=[9, 2, 3, 4], p1={'seed': [9, 2, 3, 5]}, p2={'seed': [9, 2, 3, 6]})
        view = state['views'][0]
        tracker = AbilityMovesTracker('p1')
        policy.observe_public(view['log'], tracker.own)
        tracker.feed(view['log']); tracker.update_request(view['request'])
        action = policy.choose(restore(policy_snapshot(tracker)), view['request'])      # the screen's snapshot path
    diag = {k: v for k, v in policy.last_diagnostics.items() if k not in ('wall_seconds', 'damage_preprocess_ms')}
    return action.command, calls, json.dumps(diag, sort_keys=True, default=str), policy


def test_default_time_limited_path_matches_pre_v2_engine(monkeypatch):
    from cynthia.engine import default_engine as new
    a = _decide(_old_default_engine(), monkeypatch)
    b = _decide(new, monkeypatch)
    assert a[:3] == b[:3]
    assert len(b[1]) == 3 and all(set(c) == {'duration_ms', 'threads'} and c['duration_ms'] > 1 for c in b[1])   # same time-limited calls


def test_iteration_mode_calls_native_search_with_fixed_iterations(monkeypatch):
    from cynthia.engine import default_engine, floor
    command, calls, diag, policy = _decide(default_engine, monkeypatch, iterations=500)
    assert len(calls) == 3 and all(c == {'duration_ms': 1, 'iterations': 500, 'threads': 1} for c in calls)
    diag = json.loads(diag)
    assert diag['native_ms_requested'] == 0 and diag['iterations_per_world'] == 500
    assert policy.iterations == 500 and policy.time.budget_ms == 60          # restored after the decision
    assert floor.monte_carlo_tree_search.__name__ == 'fake'                    # the patched search was put back


def test_engines_accept_iterations():
    eng = screen.make_engine('default', 2000, 1, 1234)
    assert eng.iterations == 1234
    assert screen.make_engine('pivot', 2000, 1, 77).iterations == 77
    assert getattr(screen.make_engine('default', 2000, 1), 'iterations', 0) == 0
    assert screen.engine_seed(5, 1) == 11 and screen.engine_seed(5, 1, 1) != 11
    with pytest.raises(ValueError):
        screen.make_engine('default', 2000, 1, -1)
    assert not hasattr(__import__('cynthia.engine.floor', fromlist=['x']).FloorPolicy(10, 1), 'iterations')   # floor.py untouched


# ----- compute audit and validity --------------------------------------------------------------
def game(score, c_iters, d_iters, seconds=(60.0, 60.0), over=0):
    side = lambda iters, s: {'decisions': len(iters), 'seconds': s, 'over_budget': over, 'matrix': {}, 'iterations': iters}
    return {'score': score, 'error': None, 'candidate': side(c_iters, seconds[0]), 'default': side(d_iters, seconds[1])}


def test_iteration_ratio_drives_validity_not_wall_time():
    equal = [{'pair': 0, 'games': [game(1, [8000, 0, 8000], [8000, 8000], seconds=(90.0, 60.0)), game(0, [8000], [8000, 0])]}]
    r = screen.summarise(equal, 'pivot', 2000, 800, iterations=2000)
    assert r['iteration_ratio'] == 1.0 and r['validity']['iteration ratio == 1'] and r['valid']
    assert r['wall_ratio'] > 1.05 and 'over budget <= 2%' not in r['validity']
    unequal = [{'pair': 0, 'games': [game(1, [8000, 7000], [8000]), game(0, [8000], [8000])]}]
    assert not screen.summarise(unequal, 'pivot', 2000, 800, iterations=2000)['valid']
    timed = [{'pair': 0, 'games': [game(1, [10400], [10000]), game(0, [10000], [10000])]}]
    r = screen.summarise(timed, 'pivot', 2000, 800)
    assert abs(r['iteration_ratio'] - 1.02) < 1e-9 and r['validity']['0.95 <= iteration ratio <= 1.05']
    starved = [{'pair': 0, 'games': [game(1, [9000], [10000]), game(0, [9000], [10000])]}]
    assert not screen.summarise(starved, 'pivot', 2000, 800)['valid']


def test_sequential_bounds_and_inconclusive_at_cap():
    pairs = [{'pair': i, 'games': [game(1, [1], [1]), game(0.5, [1], [1])]} for i in range(3)]
    r = screen.summarise(pairs, 'pivot', 2000, 800, h0=0.5, h1=0.525, alpha=0.1, beta=0.2)
    assert (r['sprt']['h0'], r['sprt']['h1'], r['sprt']['alpha'], r['sprt']['beta']) == (0.5, 0.525, 0.1, 0.2)
    assert r['sprt']['decision'] == 'continue'
    assert screen.summarise(pairs, 'pivot', 2000, 800, cap_reached=True)['sprt']['decision'] == 'inconclusive'
    assert screen.summarise(pairs, 'pivot', 2000, 6)['sprt']['decision'] == 'inconclusive'


# ----- continuous pool keeps pair order ------------------------------------------------------------
class ReversedPool:
    """Finishes submitted games in reverse order of submission, a batch at a time (worst case for ordering)."""
    def __init__(self):
        from concurrent.futures import Future
        self.Future = Future
        self.pending = []

    def submit(self, fn, task):
        future = self.Future()
        self.pending.append((future, task))
        return future


def test_run_pairs_hands_pairs_over_in_order_and_stops_deterministically(monkeypatch):
    pool = ReversedPool()
    import concurrent.futures as cf

    def fake_wait(futures, return_when=None):
        for future, task in reversed(pool.pending):
            if not future.done():
                future.set_result({'seed': task[0], 'swap': task[1]})
        pool.pending = []
        return {f for f in futures if f.done()}, set()
    monkeypatch.setattr(screen, 'wait', fake_wait)
    seen = []
    overflow = screen.run_pairs(pool, 5, 0, 20, lambda k, swap: (100 + k, swap), lambda k, games: seen.append((k, [g['swap'] for g in games])),
                                lambda: len(seen) >= 4)
    assert seen == [(k, [False, True]) for k in range(4)]
    assert overflow and all(g['seed'] >= 104 for g in overflow)


# ----- seed sets and the Foul Play comparison ---------------------------------------------------
def test_seed_file_loader(tmp_path):
    path = tmp_path / 's.json'
    path.write_text('[5, 9, 2]')
    assert screen.load_seed_file(path) == [5, 9, 2]
    path.write_text(json.dumps({'seeds': [1, 2]}))
    assert screen.load_seed_file(path) == [1, 2]
    path.write_text('[1, 1]')
    with pytest.raises(SystemExit):
        screen.load_seed_file(path)


def test_build_seed_set_keep_rule():
    spec = importlib.util.spec_from_file_location('build_seed_set', ROOT / 'scripts/build_seed_set.py')
    build = importlib.util.module_from_spec(spec); spec.loader.exec_module(build)
    assert not build.informative(['p1', 'p1'])          # same seat won both replays: decided by the teams
    assert build.informative(['p1', 'p2'])
    assert build.informative(['p1', None])              # a tie in one replay
    assert not build.informative([None, None])


def test_compare_fp_runs_refuses_without_schedule(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    for folder in (a, b):
        folder.mkdir()
        (folder / 'client.jsonl').write_text(json.dumps({'battle_id': 'battle-1', 'result': 'win',
                                                         'search_diagnostics': {'decisions': 2, 'native_visits': 100}}) + '\n')
    (a / 'schedule.jsonl').write_text(json.dumps({'room': 'battle-1', 'index': 0, 'pair': 0}) + '\n')
    run = lambda: subprocess.run([sys.executable, str(ROOT / 'scripts/compare_fp_runs.py'), str(a), str(b)], capture_output=True, text=True)
    result = run()
    assert result.returncode != 0 and 'schedule.jsonl' in (result.stderr + result.stdout)
    (b / 'schedule.jsonl').write_text(json.dumps({'room': 'battle-1', 'index': 0, 'pair': 0}) + '\n')
    result = run()
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['first']['native_iterations_per_decision'] == 50.0


def test_fp_probe_compute_summary(tmp_path):
    import gzip
    spec = importlib.util.spec_from_file_location('run_fp_probe', ROOT / 'scripts/run_fp_probe.py')
    probe = importlib.util.module_from_spec(spec); spec.loader.exec_module(probe)
    (tmp_path / 'client.jsonl').write_text(json.dumps({'search_diagnostics': {'decisions': 4, 'native_visits': 4000}}) + '\n')
    with gzip.open(tmp_path / 'decisions.jsonl.gz', 'wt') as stream:
        for n in (0, 2000, 1000):
            stream.write(json.dumps({'native_visits': n}) + '\n')
    summary = probe.compute_summary(tmp_path)
    assert summary['native_iterations_per_decision'] == 1000 and summary['native_iterations_per_searched_decision'] == 1500

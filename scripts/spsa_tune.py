"""SPSA tuning of engine numbers by self-play (Fishtest parametrisation).

  python3 scripts/spsa_tune.py --config spsa.json --output runs/spsa/run1 --workers 3
  python3 scripts/spsa_tune.py --config spsa.json --dry-run

Formulas (N iterations, t = 0..N-1; per parameter, c_end and r_end are per parameter):
  c_k   = c_end * N^gamma                 c_t = c_k / (t+1)^gamma           (perturbation size; ends at c_end)
  a_end = r_end * c_end^2
  a_k   = a_end * (A+N)^alpha             a_t = a_k / (A+t+1)^alpha         (a_t/c_t^2 = r_t, ends at r_end)
  A = 0.1 N by default, alpha 0.602, gamma 0.101.
Iteration t: draw Delta_i in {-1,+1}; theta+ = clip(theta + c_t Delta), theta- = clip(theta - c_t Delta).
One side-swapped pair on the fresh seed pair_seed_offset + t: theta+ is player 1 in game one and player 2 in
game two, same teams and battle seed. R = points(theta+) - points(theta-) over the two games, in [-2, 2]
(win 1, draw 0.5, loss 0).
Update:  theta_i <- clip( theta_i + a_t * (R/2) / c_t * Delta_i )
This is the SPSA step theta += a_t * (y+ - y-)/(2 c_t Delta_i) for a maximised score y (1/Delta_i = Delta_i),
and equals Fishtest's  theta += c_t * r_t * (R/2) * Delta_i  with r_t = a_t / c_t^2, R/2 in [-1, 1]. If theta+
wins, theta moves in the direction of Delta, i.e. towards the better side. With a one-sided clip the step is
still taken as written (Fishtest does the same). So a full +-1 result moves a parameter by r_t * c_t.
Main knobs: r_end (step size, Fishtest default 0.002) and c_end (probe size, roughly 5-10% of the range;
too small and the pair results are pure noise, too large and the probes play at different strength).
A batch of B pairs (--workers) is played at the same theta with independent Delta, then the B updates are
applied in order (t, t+1, ...).

Both sides use the tunable engine build (config engine_version, a folder under runs/engine/versions/),
default engine code, each with its own numbers (set before every decision; the numbers are process-global,
so one game runs per worker process at a time).
Outputs in --output: journal.jsonl (line 1 = config header; then one line per finished pair: t, delta,
theta_plus, theta_minus, result, seed, game scores, errors), progress.csv (theta after every iteration),
final.json (theta after the last iteration, its mean over the last 20% of iterations = the value to screen).
Resumable: theta is rebuilt by replaying the journal; a journal made with another config is refused.
A pair with a crashed game is logged (result null, 'errors') and gives no update.
"""
import argparse
import csv
import hashlib
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

OVERRUN_ALLOWANCE_MS = 250


# ---------------------------------------------------------------- schedule and update (pure functions)
class Schedule:
    def __init__(self, cfg):
        self.names = [p['name'] for p in cfg['params']]
        self.N = cfg['iterations']
        self.alpha, self.gamma = cfg.get('alpha', 0.602), cfg.get('gamma', 0.101)
        A = cfg.get('A')
        self.A = 0.1 * self.N if A is None else A
        self.lo = [p['min'] for p in cfg['params']]
        self.hi = [p['max'] for p in cfg['params']]
        self.start = [p['start'] for p in cfg['params']]
        self.c_end = [p['c_end'] for p in cfg['params']]
        self.r_end = [p['r_end'] for p in cfg['params']]
        self.a_end = [r * c * c for r, c in zip(self.r_end, self.c_end)]
        self.c_k = [c * self.N ** self.gamma for c in self.c_end]
        self.a_k = [a * (self.A + self.N) ** self.alpha for a in self.a_end]

    def c(self, t):
        return [ck / (t + 1) ** self.gamma for ck in self.c_k]

    def a(self, t):
        return [ak / (self.A + t + 1) ** self.alpha for ak in self.a_k]

    def clip(self, theta):
        return [min(max(x, lo), hi) for x, lo, hi in zip(theta, self.lo, self.hi)]

    def delta(self, seed_offset, t):
        rng = random.Random('spsa-delta-%d-%d' % (seed_offset, t))
        return [rng.choice((-1, 1)) for _ in self.names]

    def probes(self, theta, t, delta):
        c = self.c(t)
        return (self.clip([x + ci * d for x, ci, d in zip(theta, c, delta)]),
                self.clip([x - ci * d for x, ci, d in zip(theta, c, delta)]))

    def update(self, theta, t, delta, result):
        c, a = self.c(t), self.a(t)
        return self.clip([x + at * (result / 2.0) / ci * d for x, at, ci, d in zip(theta, a, c, delta)])


def validate(cfg):
    names = [p['name'] for p in cfg['params']]
    if len(set(names)) != len(names):
        raise SystemExit('duplicate parameter names')
    for p in cfg['params']:
        if not (p['min'] <= p['start'] <= p['max']):
            raise SystemExit('%s: start outside [min, max]' % p['name'])
        if p['c_end'] <= 0 or p['r_end'] <= 0:
            raise SystemExit('%s: c_end and r_end must be positive' % p['name'])
    if cfg['iterations'] < 1:
        raise SystemExit('iterations must be >= 1')


def config_hash(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


def rebuild(sched, entries):
    """theta after replaying the journal in iteration order, plus the theta after every iteration."""
    theta, history = list(sched.start), []
    for e in entries:
        if e['result'] is not None:
            theta = sched.update(theta, e['t'], e['delta'], e['result'])
        history.append((e['t'], list(theta), e['result']))
    return theta, history


def final_summary(sched, history):
    ok = history
    k = max(1, int(round(0.2 * sched.N)))
    tail = [h[1] for h in ok[-k:]]
    avg = [sum(col) / len(tail) for col in zip(*tail)] if tail else list(sched.start)
    theta = history[-1][1] if history else list(sched.start)
    return {'iterations_done': len(history), 'iterations_planned': sched.N, 'averaged_over_last_iterations': len(tail),
            'theta': dict(zip(sched.names, theta)), 'theta_average_last_20pct': dict(zip(sched.names, avg))}


# ---------------------------------------------------------------- playing
def init_worker(root, engine_version):
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(Path(root) / 'runs/engine/versions' / engine_version))


def play(task):
    """One game. ``params`` = [numbers of player 1, numbers of player 2]; both sides run the default engine.
    Returns the score of player 1 and of player 2 (win 1, draw 0.5) and per-side timing."""
    seed, params, budget_ms = task
    from cynthia.client.worker import policy_snapshot, restore
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    from cynthia.engine.default_engine import DefaultEngine
    from cynthia.eval.simulator import Simulator
    import poke_engine
    engines = [DefaultEngine(budget_ms=budget_ms, worlds=4, seed=seed * 2 + i) for i in range(2)]
    trackers = [AbilityMovesTracker('p1'), AbilityMovesTracker('p2')]
    offsets = [0, 0]
    stats = [{'decisions': 0, 'seconds': 0.0, 'over_budget': 0} for _ in range(2)]
    record = {'seed': seed, 'score_p1': None, 'error': None}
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
                    poke_engine.reset_params()                              # numbers are process-global
                    poke_engine.set_params(params[i])
                    started = time.perf_counter()
                    action = engines[i].choose(restore(policy_snapshot(tracker)), request)
                    elapsed = time.perf_counter() - started
                    s = stats[i]
                    s['decisions'] += 1
                    s['seconds'] += elapsed
                    s['over_budget'] += elapsed * 1000 > budget_ms + OVERRUN_ALLOWANCE_MS
                    pending.append((i, action))
                if not pending:
                    raise RuntimeError('no requests before the battle ended')
                for i, action in pending:
                    state = sim.call(op='choose', side='p' + str(i + 1), choice=action.command)
                    choices += 1
            record['score_p1'] = 0.5 if not state['winner'] else float(state['winner'] == 'Cynthia 1')
            record['turns'] = state['turn']
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        try:
            poke_engine.reset_params()
        except Exception:
            pass
    record['stats'] = stats
    return record


def pair_result(g1, g2):
    """theta+ is player 1 in game one and player 2 in game two. Returns (R, errors)."""
    errors = [g['error'] for g in (g1, g2) if g['error']]
    if errors:
        return None, errors
    plus = g1['score_p1'] + (1 - g2['score_p1'])
    minus = (1 - g1['score_p1']) + g2['score_p1']
    return plus - minus, []


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--config', required=True)
    p.add_argument('--output', help='directory for journal.jsonl, progress.csv, final.json')
    p.add_argument('--workers', type=int, default=3, help='pairs played at once (B); two games each run in parallel')
    p.add_argument('--dry-run', action='store_true', help='print derived a_k, c_k and the first c_t / a_t, then exit')
    p.add_argument('--repo', default=None, help='repo root (default: parent of scripts/)')
    p.add_argument('--stop-after', type=int, default=None, help='stop after this many pairs in total (testing)')
    a = p.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    validate(cfg)
    sched = Schedule(cfg)
    if a.dry_run:
        print('N=%d alpha=%g gamma=%g A=%g' % (sched.N, sched.alpha, sched.gamma, sched.A))
        print('%-14s %10s %10s %10s %10s %10s' % ('name', 'c_end', 'r_end', 'c_k', 'a_end', 'a_k'))
        for i, n in enumerate(sched.names):
            print('%-14s %10.5g %10.5g %10.5g %10.5g %10.5g' % (n, sched.c_end[i], sched.r_end[i], sched.c_k[i], sched.a_end[i], sched.a_k[i]))
        for t in sorted({0, 1, 2, 3, 4, sched.N // 2, sched.N - 1}):
            if 0 <= t < sched.N:
                print('t=%d' % t, 'c_t', ['%.5g' % x for x in sched.c(t)], 'a_t', ['%.5g' % x for x in sched.a(t)],
                      'r_t', ['%.5g' % (x / y ** 2) for x, y in zip(sched.a(t), sched.c(t))])
        return
    if not a.output:
        raise SystemExit('--output is required')
    root = Path(a.repo).resolve() if a.repo else Path(__file__).resolve().parents[1]
    init_worker(root, cfg['engine_version'])
    import poke_engine
    if not hasattr(poke_engine, 'set_params'):
        raise SystemExit(cfg['engine_version'] + ' has no set_params (not a tunable build).')
    known = poke_engine.get_params()
    for n in sched.names:
        if n not in known:
            raise SystemExit('unknown engine parameter: ' + n)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    journal = out / 'journal.jsonl'
    header = {'config_hash': config_hash(cfg), 'config': cfg}
    entries = []
    if journal.exists() and journal.read_text().strip():
        lines = journal.read_text().splitlines()
        if json.loads(lines[0]).get('config_hash') != header['config_hash']:
            raise SystemExit('This output directory holds a run with a different config; use a new one.')
        entries = [json.loads(x) for x in lines[1:] if x.strip()]
        for k, e in enumerate(entries):
            if e['t'] != k:
                raise SystemExit('journal is not in iteration order at line %d' % (k + 2))
    else:
        journal.write_text(json.dumps(header) + '\n')
    theta, history = rebuild(sched, entries)
    defaults_other = {n: known[n] for n in known}          # every side gets the full default dict plus its own numbers
    seed_offset = cfg['pair_seed_offset']
    limit = sched.N if a.stop_after is None else min(sched.N, a.stop_after)
    crashes = sum(1 for e in entries if e['result'] is None)
    if entries:
        print('resumed: %d pairs in journal, theta =' % len(entries), dict(zip(sched.names, [round(x, 5) for x in theta])), flush=True)
    started = time.time()
    games_done = 0
    csv_path = out / 'progress.csv'

    def write_outputs():
        with csv_path.open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['t', 'result'] + sched.names)
            for t, th, r in history:
                w.writerow([t, '' if r is None else r] + ['%.8g' % x for x in th])
        (out / 'final.json').write_text(json.dumps(final_summary(sched, history), indent=1) + '\n')

    with ProcessPoolExecutor(a.workers * 2, initializer=init_worker, initargs=(root, cfg['engine_version'])) as pool:
        while len(entries) < limit:
            ts = list(range(len(entries), min(len(entries) + a.workers, limit)))
            jobs = []
            for t in ts:
                delta = sched.delta(seed_offset, t)
                plus, minus = sched.probes(theta, t, delta)
                seed = seed_offset + t
                full = lambda v: {**defaults_other, **dict(zip(sched.names, v))}
                f1 = pool.submit(play, (seed, [full(plus), full(minus)], cfg['budget_ms']))   # theta+ is player 1
                f2 = pool.submit(play, (seed, [full(minus), full(plus)], cfg['budget_ms']))   # theta+ is player 2
                jobs.append((t, delta, plus, minus, seed, f1, f2))
            for t, delta, plus, minus, seed, f1, f2 in jobs:         # in order, so the journal is always a prefix
                try:
                    g1, g2 = f1.result(), f2.result()
                except Exception as error:                            # worker death
                    g1 = g2 = {'error': 'worker: ' + type(error).__name__ + ': ' + str(error), 'score_p1': None}
                result, errors = pair_result(g1, g2)
                entry = {'t': t, 'seed': seed, 'delta': delta, 'theta_plus': plus, 'theta_minus': minus, 'result': result,
                         'scores_p1': [g1.get('score_p1'), g2.get('score_p1')], 'turns': [g1.get('turns'), g2.get('turns')]}
                if errors:
                    entry['errors'] = errors
                    crashes += 1
                    print('CRASH in pair t=%d seed=%d: %s' % (t, seed, errors), flush=True)
                with journal.open('a') as f:
                    f.write(json.dumps(entry) + '\n')
                entries.append(entry)
                if result is not None:
                    theta = sched.update(theta, t, delta, result)
                history.append((t, list(theta), result))
                games_done += 2
            write_outputs()
            rate = games_done / max(1e-9, time.time() - started) * 3600
            print('t=%d/%d  R=%s  %.0f games/h  crashes=%d  theta=%s' % (
                len(entries), sched.N, [e['result'] for e in entries[-len(ts):]], rate, crashes,
                [round(x, 5) for x in theta]), flush=True)
    write_outputs()
    print('final:', json.dumps(final_summary(sched, history)['theta_average_last_20pct']))


if __name__ == '__main__':
    main()

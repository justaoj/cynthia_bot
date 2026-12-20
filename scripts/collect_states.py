"""Self-play collector of TRUE full-information engine states labelled with the game result.

  python3 scripts/collect_states.py --games 200 --budget-ms 200 --workers 3 --seed-offset 900000 \\
      --output runs/datasets/true_states_v1 --engine-version tunable_v1

Games are played exactly as in scripts/run_screen.py (same simulator, per-side engines, per-decision engine numbers); game
2k and 2k+1 share seed ``seed_offset+k`` with the sides swapped. Engine A is player 0 (p1) in even games and player 1 in odd
games; engine B is the other one. --candidate-a/-b choose the engine kind of each (default | pivot), --params-a/-b are
optional JSON engine numbers (tunable build only; absent = the build's defaults).

At every decision point where BOTH players are asked to move (no wait, no forced switch) each player's world is built from its
own tracker and private request, and the true state takes player 0's own side from player 0's world and player 1's own side
from player 1's world, with player 0's field (weather, terrain, trick room) - the same merge as the offline build in
stage5/build_true.py. Pairs whose public facts disagree (active species, active HP % within 1, weather/terrain/trick room) or whose world
fails to build are skipped and counted. The worlds are built by separate "shadow" DefaultEngine instances (own copies of the
evidence memories, own RNG), so the engines that choose the moves are untouched and play identically to run_screen.
The evaluation stored is poke_engine.evaluate at the build's DEFAULT numbers (reset_params before the call).

Output folder: one ``game_<seed>_<swap>.jsonl.gz`` per game (one line per state) and ``game_<seed>_<swap>.meta.json`` (counts,
result, timing; written last, so a game without meta is replayed on resume), plus ``settings.json``. Resume = rerun the same command;
extra games can be added by raising --games. Merge = concatenate the game_*.jsonl.gz files.
Record: set, game, seed, swap, a_is_p0, turn, state (side one = player 0), y (1 if player 0 won), eval, state_swapped, eval_swapped
(player 1 as side one; label 1-y), engine_a/engine_b kinds. ``y`` is only known after the game, so lines are written at the end.
"""
import argparse
import collections
import gzip
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(os.environ.get('CYNTHIA_ROOT') or Path(__file__).resolve().parents[1])   # CYNTHIA_ROOT only for testing outside the repo
sys.path.insert(0, str(ROOT))
ENGINE_VERSION = os.environ.get('CYNTHIA_ENGINE_VERSION', 'struggle_pr29')
sys.path.insert(0, str(ROOT / 'runs/engine/versions' / ENGINE_VERSION))

OVERRUN_ALLOWANCE_MS = 250


def make_engine(kind, budget_ms, seed):
    if kind == 'default':
        from cynthia.engine.default_engine import DefaultEngine
        return DefaultEngine(budget_ms=budget_ms, worlds=4, seed=seed)
    if kind == 'pivot':
        from cynthia.engine.pivot_fix import PivotEngine
        return PivotEngine(budget_ms=budget_ms, worlds=4, seed=seed)
    raise ValueError('unknown engine: ' + kind)


def merge_true_state(world0, world1):
    """(frame, None) or (None, reason). Player 0's own side + player 1's own side + player 0's field."""
    f0, f1 = world0.frame, world1.frame
    a0, b0 = f0['sides'][0], f1['sides'][0]
    active = lambda s: s['pokemon'][int(s['active_index'])]
    for own, foe in ((b0, f0['sides'][1]), (a0, f1['sides'][1])):
        o, f = active(own), active(foe)
        if o['id'] != f['id']:
            return None, 'active_species_mismatch'
        if abs(100 * o['hp'] / max(1, o['maxhp']) - 100 * f['hp'] / max(1, f['maxhp'])) > 1.01:
            return None, 'active_hp_mismatch'
    for key in ('weather', 'terrain', 'trickroom'):
        if f0.get(key) != f1.get(key):
            return None, 'field_mismatch_' + key
    keys = ('weather', 'weather_turns', 'terrain', 'terrain_turns', 'trickroom', 'trickroom_turns')
    return {'sides': [a0, b0], **{k: f0[k] for k in keys}}, None


def play(task):
    seed, swap, kind_a, kind_b, budget_ms, params_a, params_b, out_dir, engine_version = task
    out_dir = Path(out_dir)
    name = 'game_%d_%d' % (seed, int(swap))
    if (out_dir / (name + '.meta.json')).exists():
        return {'name': name, 'skipped_existing': True}
    import poke_engine
    from cynthia.client.worker import policy_snapshot, restore
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    from cynthia.engine.context_v4 import convert_context
    from cynthia.engine.default_engine import DefaultEngine
    from cynthia.eval.simulator import Simulator
    # engine A is player 0 (p1) unless swapped
    kinds = [kind_b, kind_a] if swap else [kind_a, kind_b]
    side_params = [params_b, params_a] if swap else [params_a, params_b]
    use_params = params_a is not None or params_b is not None
    engines = [make_engine(kind, budget_ms, seed * 2 + i) for i, kind in enumerate(kinds)]
    shadows = [DefaultEngine(budget_ms=budget_ms, worlds=1, seed=seed * 2 + i + 7919) for i in range(2)]
    trackers = [AbilityMovesTracker('p1'), AbilityMovesTracker('p2')]
    offsets = [0, 0]
    counts = collections.Counter()
    buffered = []
    stats = {'decisions': 0, 'choose_seconds': 0.0, 'state_seconds': 0.0, 'over_budget': 0}
    record = {'name': name, 'seed': seed, 'swap': swap, 'winner': None, 'error': None}
    teams = [{'seed': [seed & 65535, (seed >> 16) & 65535, 2026, n]} for n in (1, 2)]
    t_game = time.perf_counter()
    try:
        for engine in engines + shadows:
            engine.reset_episode()
        with Simulator() as sim:
            state = sim.call(op='init', seed=[seed & 65535, (seed >> 16) & 65535, 7, 6], p1=teams[0], p2=teams[1])
            choices = 0
            while not state['ended']:
                if choices > 5000:
                    raise TimeoutError('5000-choice limit')
                asked = []
                for i, view in enumerate(state['views']):           # bookkeeping for both players first
                    request, delta = view['request'], view['log'][offsets[i]:]
                    offsets[i] = len(view['log'])
                    tracker = trackers[i]
                    for line in delta.splitlines():
                        if line.startswith('|turn|'):
                            tracker.turn_moves = []
                        elif line.startswith('|move|') and '[from]' not in line:
                            tracker.turn_moves = getattr(tracker, 'turn_moves', []) + [line.split('|')[2][:2]]
                    engines[i].observe_public(delta, tracker.own)
                    shadows[i].observe_public(delta, tracker.own)
                    tracker.feed(delta)
                    tracker.update_request(request)
                    if not request or request.get('wait'):
                        continue
                    asked.append((i, request))
                # true state: only when both players move normally (no forced switch)
                if len(asked) == 2 and not any(any(r.get('forceSwitch', [])) for _, r in asked):
                    t0 = time.perf_counter()
                    try:
                        worlds = []
                        for i, request in asked:
                            snapshot = restore(policy_snapshot(trackers[i]))
                            shadows[i].damage_memory.start(snapshot, request)
                            shadows[i].speed_memory.start(snapshot, request)
                            shadows[i].item_memory.start(snapshot, request)
                            shadows[i]._identity_view_cache = None
                            shadows[i]._identity_cache_active = True
                            try:
                                worlds.append(shadows[i].build_world(snapshot, request, seed * 1000 + 17 * i + state['turn']))
                            finally:
                                shadows[i]._identity_view_cache = None
                                shadows[i]._identity_cache_active = False
                        frame, why = merge_true_state(worlds[0], worlds[1])
                        if why:
                            counts['skipped_' + why] += 1
                        else:
                            swapped = dict(frame, sides=[frame['sides'][1], frame['sides'][0]])
                            if use_params:
                                poke_engine.reset_params()               # evaluation at the build's default numbers
                            st, st2 = convert_context(frame), convert_context(swapped)
                            buffered.append((state['turn'], st.to_string(), float(poke_engine.evaluate(st)),
                                             st2.to_string(), float(poke_engine.evaluate(st2))))
                    except Exception as error:
                        counts['skipped_build_error:' + type(error).__name__ + ':' + str(error)[:60]] += 1
                    stats['state_seconds'] += time.perf_counter() - t0
                pending = []
                for i, request in asked:                                   # identical to run_screen from here
                    if use_params:
                        poke_engine.reset_params()
                        if side_params[i]:
                            poke_engine.set_params(side_params[i])
                    started = time.perf_counter()
                    action = engines[i].choose(restore(policy_snapshot(trackers[i])), request)
                    elapsed = time.perf_counter() - started
                    stats['decisions'] += 1
                    stats['choose_seconds'] += elapsed
                    stats['over_budget'] += elapsed * 1000 > budget_ms + OVERRUN_ALLOWANCE_MS
                    pending.append((i, action))
                if not pending:
                    raise RuntimeError('no requests before the battle ended')
                for i, action in pending:
                    state = sim.call(op='choose', side='p' + str(i + 1), choice=action.command)
                    choices += 1
            record['winner'] = 0 if state['winner'] == 'Cynthia 1' else 1 if state['winner'] == 'Cynthia 2' else None
            record['turns'] = state['turn']
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    record['wall_seconds'] = time.perf_counter() - t_game
    record.update(stats, counts=dict(counts), states=0)
    if record['error'] is None and record['winner'] is not None:        # a drawn / errored game has no label: nothing written
        y = int(record['winner'] == 0)
        tmp = out_dir / (name + '.jsonl.gz.tmp')
        with gzip.open(tmp, 'wt') as stream:
            for turn, s, e, s2, e2 in buffered:
                stream.write(json.dumps({'set': out_dir.name, 'game': name, 'seed': seed, 'swap': swap, 'a_is_p0': not swap,
                                         'engine_a': kind_a, 'engine_b': kind_b, 'turn': turn, 'state': s, 'y': y, 'eval': e,
                                         'state_swapped': s2, 'eval_swapped': e2}) + '\n')
        os.replace(tmp, out_dir / (name + '.jsonl.gz'))
        record['states'] = len(buffered)
    if record['error'] is None:                                          # errored games are retried on resume
        (out_dir / (name + '.meta.json')).write_text(json.dumps(record) + '\n')
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--games', type=int, required=True, help='total games (even: pairs on one seed, sides swapped)')
    p.add_argument('--budget-ms', type=int, default=200)
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--seed-offset', type=int, required=True, help='first pair seed; use a fresh range for every dataset')
    p.add_argument('--output', required=True, help='folder under runs/datasets/ (an absolute path is used as given)')
    p.add_argument('--engine-version', default='struggle_pr29', help='folder under runs/engine/versions/ used by both sides')
    p.add_argument('--params-a', default=None, help='JSON engine numbers for engine A (tunable build only)')
    p.add_argument('--params-b', default=None, help='JSON engine numbers for engine B (tunable build only)')
    p.add_argument('--candidate-a', default='default', choices=['default', 'pivot'])
    p.add_argument('--candidate-b', default='default', choices=['default', 'pivot'])
    a = p.parse_args()
    if a.engine_version != ENGINE_VERSION:                      # re-exec with the engine path set before anything imports it
        os.environ['CYNTHIA_ENGINE_VERSION'] = a.engine_version
        os.execv(sys.executable, [sys.executable] + sys.argv)
    params = [json.loads(x) if x is not None else None for x in (a.params_a, a.params_b)]
    if any(x is not None for x in params):
        import poke_engine
        if not hasattr(poke_engine, 'set_params'):
            raise SystemExit('--params-a/-b need a tunable engine build; ' + a.engine_version + ' has no set_params.')
        for x in params:
            if x is not None:
                poke_engine.set_params(x)
                poke_engine.reset_params()                      # rejects unknown names before any game starts
    out = Path(a.output) if os.path.isabs(a.output) else ROOT / (a.output if a.output.startswith('runs/') else 'runs/datasets/' + a.output)
    out.mkdir(parents=True, exist_ok=True)
    settings = {'budget_ms': a.budget_ms, 'seed_offset': a.seed_offset, 'engine_version': a.engine_version,
                'params_a': params[0], 'params_b': params[1], 'candidate_a': a.candidate_a, 'candidate_b': a.candidate_b}
    sfile = out / 'settings.json'
    if sfile.exists():
        if json.loads(sfile.read_text()) != settings:
            raise SystemExit('This folder holds a dataset with different settings; use a new one.')
    else:
        sfile.write_text(json.dumps(settings, indent=1) + '\n')
    tasks = [(a.seed_offset + g // 2, bool(g % 2), a.candidate_a, a.candidate_b, a.budget_ms, params[0], params[1], str(out), a.engine_version)
             for g in range(a.games)]
    total = collections.Counter()
    done = 0
    with ProcessPoolExecutor(a.workers) as pool:
        for r in pool.map(play, tasks):
            done += 1
            if r.get('skipped_existing'):
                print(r['name'], 'already done', flush=True)
                continue
            total['states'] += r['states']; total['games'] += 1; total['errors'] += r['error'] is not None
            total['wall'] += r['wall_seconds']
            for k, v in r['counts'].items():
                total[k] += v
            print('%s winner=%s turns=%s states=%d wall=%.1fs choose=%.1fs state_build=%.1fs skipped=%s%s' % (
                r['name'], r['winner'], r.get('turns'), r['states'], r['wall_seconds'], r['choose_seconds'], r['state_seconds'],
                r['counts'], ' ERROR ' + r['error'] if r['error'] else ''), flush=True)
    print('total', dict(total))


if __name__ == '__main__':
    main()

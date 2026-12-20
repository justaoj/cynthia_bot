"""Build a balanced set of pair seeds: seeds whose game is not decided by the teams alone.

  python3 scripts/build_seed_set.py --start 960000 --candidates 400 --iterations 20000 --output runs/eval/seeds_v1.json

BUILD THE SET WITH THE BASELINE ONLY. Every game here is the DEFAULT engine against itself; no candidate is
involved. Selecting seeds with a candidate in the loop (or with results of any screen) biases every later
screen run on the set. Build a set once, then use it unchanged for all candidates you want to compare, and
never reuse its seeds for tuning (pick --start ranges that tuning and other screens do not use).

For each candidate pair seed the default plays itself on that seed's teams (p1 team vs p2 team, exactly the
teams run_screen.py would use) --replays times (default 2) with different engine RNG seeds. A seed is kept when
the replays disagree on which seat won (or one is a tie): then the outcome depends on play, not only on the
teams. Seeds where the same seat won every replay ("fixed" results) are dropped; with identical engines they
can only add noise to a screen. Note the native search is not reproducible run to run, so "fixed" means
fixed in these replays, not provably fixed.

Output: --output is a JSON list of kept pair seeds in increasing order, the format run_screen.py --seed-file
reads. A sidecar <output>.meta.json records the settings and every replay result.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_screen  # noqa: E402  (sets up the engine path the same way as a screen)


def informative(winners):
    """True when the replays of one seed disagree on the winning seat ('p1', 'p2' or None for a tie)."""
    return len(set(winners)) > 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--start', type=int, required=True, help='first candidate pair seed')
    p.add_argument('--candidates', type=int, default=400, help='number of consecutive candidate seeds to try')
    p.add_argument('--replays', type=int, default=2, help='default-vs-default games per seed, each with different engine RNG')
    p.add_argument('--budget-ms', type=int, default=2000)
    p.add_argument('--iterations', type=int, default=0, help='iteration-limited search (recommended: the same setting as the screens)')
    p.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    p.add_argument('--engine-version', default='struggle_pr29')
    p.add_argument('--output', required=True, help='JSON file for the kept seed list')
    a = p.parse_args()
    if a.replays < 2:
        p.error('--replays must be at least 2')
    if a.engine_version != run_screen.ENGINE_VERSION:
        os.environ['CYNTHIA_ENGINE_VERSION'] = a.engine_version
        os.execv(sys.executable, [sys.executable] + sys.argv)
    seeds = list(range(a.start, a.start + a.candidates))
    # swap=False, candidate='default': both sides are the default engine; salt r gives replay r its own engine RNG.
    tasks = [(seed, False, 'default', a.budget_ms, None, a.iterations, r + 1) for seed in seeds for r in range(a.replays)]
    with ProcessPoolExecutor(a.workers) as pool:
        games = list(pool.map(play_one, tasks))
    rows, kept, errors = [], [], 0
    for i, seed in enumerate(seeds):
        replay = games[i * a.replays:(i + 1) * a.replays]
        failed = [g['error'] for g in replay if g['error']]
        winners = [g.get('winner_seat') for g in replay]
        keep = not failed and informative(winners)
        errors += bool(failed)
        rows.append({'seed': seed, 'winners': winners, 'turns': [g.get('turns') for g in replay], 'errors': failed, 'kept': keep})
        if keep:
            kept.append(seed)
    out = ROOT / a.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept) + '\n')
    meta = {'built_with': 'default engine vs itself only (no candidate)', 'start': a.start, 'candidates': a.candidates,
            'replays': a.replays, 'budget_ms': a.budget_ms, 'iterations': a.iterations or None, 'engine_version': a.engine_version,
            'kept': len(kept), 'dropped_fixed': len(seeds) - len(kept) - errors, 'dropped_errors': errors, 'rows': rows}
    Path(str(out) + '.meta.json').write_text(json.dumps(meta, indent=1) + '\n')
    print(f'kept {len(kept)} of {len(seeds)} seeds ({errors} with errors) -> {out}')


def play_one(task):
    return run_screen.play(task)


if __name__ == '__main__':
    main()

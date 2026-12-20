"""Check that an engine build behaves like the pinned build before it is used in any screen.

  python3 scripts/check_engine_variant.py --variant tunable_v1

Builds engine positions from logged decisions (runs/eval/fp_probe_v1) once with each build, in separate
processes, and compares everything that is deterministic: the position itself, damage rolls and turn
outcomes. Then compares search speed. Exits with an error if any deterministic output differs.
With default numbers a tunable build must be identical; this is the check that it is.
"""
import argparse
import gzip
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def dump(version, out, states):
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'runs/engine/versions' / version))
    import poke_engine
    assert Path(poke_engine.__file__).resolve().is_relative_to(ROOT / 'runs/engine/versions' / version), poke_engine.__file__
    from cynthia.client.worker import restore
    from cynthia.engine.default_engine import DefaultEngine
    engine = DefaultEngine(budget_ms=200, worlds=1, seed=1)
    records, errors, iterations = [], 0, []
    with gzip.open(ROOT / 'runs/eval/fp_probe_v1/decisions.jsonl.gz', 'rt') as stream:
        for index, line in enumerate(stream):
            if len(records) >= states:
                break
            d = json.loads(line)
            d['snapshot']['appearance_reveals'] = {s: set(v) for s, v in d['snapshot'].get('appearance_reveals', {}).items()}
            engine.reset_episode()
            try:
                state = engine.convert_world(engine.build_world(restore(d['snapshot']), d['request'], 7919 * index))
            except Exception:
                errors += 1
                continue
            options = []
            for side in (state.side_one, state.side_two):
                active = side.pokemon[int(side.active_index)]
                moves = [m.id.lower() for m in active.moves if m.id.lower() != 'none']
                bench = [p.id.lower() for k, p in enumerate(side.pokemon) if k != int(side.active_index) and p.hp > 0 and p.id.lower() != 'none']
                options.append((moves, bench[:1]))
            record = {'state': state.to_string(), 'damage': [], 'turns': []}
            for a in options[0][0][:4]:
                for b in options[1][0][:4]:
                    for first in (True, False):
                        try:
                            record['damage'].append([a, b, first, [list(x) for x in poke_engine.calculate_damage(state, a, b, first)]])
                        except Exception as error:
                            record['damage'].append([a, b, first, 'error ' + type(error).__name__])
            for a in options[0][0][:2] + options[0][1]:
                for b in options[1][0][:2] + options[1][1]:
                    try:
                        record['turns'].append([a, b, [repr(x) for x in poke_engine.generate_instructions(state, a, b)]])
                    except BaseException as error:
                        record['turns'].append([a, b, 'error ' + type(error).__name__])
            if len(iterations) < 40 and len(options[0][0]) > 1:
                iterations.append(poke_engine.mcts(state, 200, 0, 1).iteration_count)
            records.append(record)
    json.dump({'records': records, 'build_errors': errors, 'iterations_200ms': iterations,
               'tunable': hasattr(poke_engine, 'set_params')}, open(out, 'w'))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variant', required=True, help='folder under runs/engine/versions/')
    p.add_argument('--reference', default='struggle_pr29')
    p.add_argument('--states', type=int, default=300)
    p.add_argument('--dump', nargs=2, metavar=('VERSION', 'OUT'), help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.dump:
        return dump(a.dump[0], a.dump[1], a.states)
    out = ROOT / 'runs/engine' / ('variant_check_' + a.variant)
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for version in (a.reference, a.variant, a.reference):          # reference twice: the second run gives the speed noise
        path = out / (version + ('_repeat' if version in results else '') + '.json')
        subprocess.run([sys.executable, __file__, '--variant', a.variant, '--states', str(a.states), '--dump', version, str(path)], check=True)
        results[path.stem] = json.load(open(path))
    ref, var, rep = results[a.reference], results[a.variant], results[a.reference + '_repeat']
    same = {key: sum(x[key] == y[key] for x, y in zip(ref['records'], var['records'])) for key in ('state', 'damage', 'turns')}
    n = len(ref['records'])
    mean = lambda r: sum(r['iterations_200ms']) / max(1, len(r['iterations_200ms']))
    report = {'reference': a.reference, 'variant': a.variant, 'positions': n, 'variant_positions': len(var['records']),
              'identical': same, 'damage_calls': sum(len(r['damage']) for r in ref['records']), 'turn_calls': sum(len(r['turns']) for r in ref['records']),
              'iterations_per_200ms': {'reference': mean(ref), 'variant': mean(var), 'reference_repeat': mean(rep)},
              'speed_ratio_variant': mean(var) / mean(ref), 'speed_ratio_reference_repeat': mean(rep) / mean(ref), 'variant_is_tunable': var['tunable']}
    report['passes'] = n > 0 and len(var['records']) == n and all(count == n for count in same.values())
    (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report, indent=1))
    if not report['passes']:
        raise SystemExit('DIFFERENT from the reference build: do not use ' + a.variant)
    print('identical to', a.reference, 'on every deterministic output')


if __name__ == '__main__':
    main()

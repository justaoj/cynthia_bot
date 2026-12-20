"""Score a Foul Play-view predictor on a recorded probe run (scripts/run_fp_probe.py with public logs).

  python3 scripts/score_fp_predictor.py runs/eval/fp_probe_v2 --workers 4

For every turn where both bots chose at once, predict Foul Play's choice by running OUR default
engine from ITS point of view: its tracker is rebuilt from the public battle log only, and its own
team is taken from one of our sampled worlds. Compared with the prediction our normal search already
logged, and with Foul Play's actual choice from its own log. No games are played.
"""
import argparse
import collections
import gzip
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'runs/engine/versions/struggle_pr29'))


def to_id(text):
    return ''.join(c for c in str(text or '').lower() if c.isalnum())


def choice_name(command, request):
    """Our command ('move 2 terastallize', 'switch 3') in the names Foul Play's log uses."""
    parts = command.split()
    if parts[0] == 'switch':
        mon = request['side']['pokemon'][int(parts[1]) - 1]
        return 'switch ' + to_id(mon['details'].split(',')[0])
    move = request['active'][0]['moves'][int(parts[1]) - 1]
    return to_id(move.get('id') or move.get('move')) + ('-tera' if 'terastallize' in parts else '')


def feed(tracker, lines):
    for line in lines:                                   # same turn-order bookkeeping as the client
        if line.startswith('|turn|'):
            tracker.turn_moves = []
        elif line.startswith('|move|') and '[from]' not in line:
            tracker.turn_moves = getattr(tracker, 'turn_moves', []) + [line.split('|')[2][:2]]
    tracker.feed('\n'.join(lines))


def predict(task):
    record, lines, budget_ms, hypotheses, seed = task
    try:
        from cynthia.client.worker import policy_snapshot, restore
        from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
        from cynthia.engine.default_engine import DefaultEngine
        from cynthia.search.view import native_view

        class Capture(DefaultEngine):
            captured = None

            def convert_world(self, world):
                state = super().convert_world(world)
                if self.captured is not None:
                    self.captured.append(state)
                return state

        own = record['own']
        theirs = 'p2' if own == 'p1' else 'p1'
        text = '\n'.join(lines)
        us = Capture(budget_ms=80, worlds=max(2, hypotheses), seed=seed)
        us.reset_episode()
        us.observe_public(text, own)
        us.captured = []
        us.choose(restore(record['snapshot']), record['request'])
        states, us.captured = us.captured[:hypotheses], None
        shares, used, errors = collections.Counter(), 0, []
        for index, state in enumerate(states):
            try:
                request = native_view(state, 1, [{}, {}])[1]          # Foul Play's private request in this hypothesis
                for mon in request['side']['pokemon']:
                    mon['ident'] = theirs + ': ' + mon['details'].split(',')[0]
                tracker = AbilityMovesTracker(theirs)
                feed(tracker, lines)
                tracker.update_request(request)
                engine = DefaultEngine(budget_ms=budget_ms, worlds=2, seed=seed + 1 + index)
                engine.reset_episode()
                engine.observe_public(text, theirs)
                action = engine.choose(restore(policy_snapshot(tracker)), request)
                found = engine.last_diagnostics.get('shares') or {action.command: 1.0}
                for command, share in found.items():
                    shares[choice_name(command, request)] += share
                used += 1
            except Exception as error:
                errors.append(type(error).__name__ + ': ' + str(error)[:160])
        total = sum(shares.values())
        return {'prediction': {k: v / total for k, v in shares.items()} if total else {}, 'hypotheses': used, 'errors': errors}
    except Exception as error:
        return {'prediction': {}, 'hypotheses': 0, 'errors': ['outer ' + type(error).__name__ + ': ' + str(error)[:200]]}


def load(out):
    """Simultaneous, non-forced turns: (our record, its public lines, Foul Play's actual choice)."""
    events = [json.loads(line) for line in (out / 'decision_events.jsonl').read_text().splitlines()]
    theirs, room = collections.defaultdict(list), None
    for line in (out / 'foulplay.log').read_text(errors='ignore').splitlines():
        found = re.search(r'Initialized (\S+) against', line)
        if found:
            room = found.group(1)
            continue
        found = re.search(r'INFO\s+Choice: (\S.*)$', line)
        if found and room:
            theirs[room].append(found.group(1).strip())
    ours = collections.defaultdict(list)
    with gzip.open(out / 'decisions.jsonl.gz', 'rt') as stream:
        for line in stream:
            record = json.loads(line)
            ours[record['room']].append(record)
    requests, choices = collections.defaultdict(list), collections.defaultdict(list)
    for event in events:
        (requests if event['event'] == 'request' else choices)[(event['room'], event['player'])].append(event)
    rows = []
    for room, records in ours.items():
        mine, other = choices[(room, 'cynthiademo')], choices[(room, 'fpopponent')]
        if len(mine) != len(records) or len(other) != len(theirs[room]):
            continue                                              # cannot line this room up; skip it
        their_request = {e['rqid']: e for e in requests[(room, 'fpopponent')]}
        their_choice = {e['rqid']: theirs[room][i] for i, e in enumerate(other)}
        my_request = {e['rqid']: e for e in requests[(room, 'cynthiademo')]}
        lines = (out / 'logs' / (room + '.log')).read_text().splitlines()
        for record, event in zip(records, mine):
            at = my_request[event['rqid']]['at']
            together = [q for q in their_request.values() if abs(q['at'] - at) < 0.05]
            if together and not record['forced_switch'] and record.get('opponent_prediction') and together[0]['rqid'] in their_choice:
                rows.append((record, lines[:record['public_lines']], their_choice[together[0]['rqid']]))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('run')
    p.add_argument('--budget-ms', type=int, default=250)
    p.add_argument('--hypotheses', type=int, default=2)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--limit', type=int)
    a = p.parse_args()
    out = ROOT / a.run
    rows = load(out)[:a.limit]
    with ProcessPoolExecutor(a.workers) as pool:
        results = list(pool.map(predict, [(r, lines, a.budget_ms, a.hypotheses, 1000 + i) for i, (r, lines, _) in enumerate(rows)], chunksize=4))
    counts, errors, saved = collections.Counter(), collections.Counter(), []
    for (record, _, actual), result in zip(rows, results):
        base, new = record['opponent_prediction'], result['prediction']
        mixed = {k: 0.5 * base.get(k, 0) / max(1e-9, sum(base.values())) + 0.5 * new.get(k, 0) for k in set(base) | set(new)}
        kind = 'switch' if actual.startswith('switch') else 'attack'
        counts['n'] += 1
        counts[kind] += 1
        for name, prediction in (('logged', base), ('fp_view', new), ('mixed', mixed)):
            top = max(prediction, key=prediction.get) if prediction else None
            counts[name + ' top1'] += top == actual
            counts[f'{name} top1 {kind}'] += top == actual
            counts[name + ' missing'] += actual not in prediction
        counts['fp_view unavailable'] += not new
        for message in result['errors']:
            errors[message.split(':')[0] + ':' + message.split(':', 1)[1][:70]] += 1
        saved.append({'room': record['room'], 'turn': record['turn'], 'actual': actual, 'logged': base, 'fp_view': new})
    n = max(1, counts['n'])
    report = {'turns': counts['n'], 'budget_ms': a.budget_ms, 'hypotheses': a.hypotheses,
              'top1': {name: counts[name + ' top1'] / n for name in ('logged', 'fp_view', 'mixed')},
              'top1_when_it_attacks': {name: counts[f'{name} top1 attack'] / max(1, counts['attack']) for name in ('logged', 'fp_view', 'mixed')},
              'top1_when_it_switches': {name: counts[f'{name} top1 switch'] / max(1, counts['switch']) for name in ('logged', 'fp_view', 'mixed')},
              'actual_choice_missing': {name: counts[name + ' missing'] / n for name in ('logged', 'fp_view')},
              'fp_view_unavailable': counts['fp_view unavailable'] / n, 'attacks': counts['attack'], 'switches': counts['switch'],
              'errors': dict(errors.most_common(12))}
    (out / 'fp_view_report.json').write_text(json.dumps(report, indent=1) + '\n')
    with gzip.open(out / 'fp_view_predictions.jsonl.gz', 'wt') as stream:
        for row in saved:
            stream.write(json.dumps(row) + '\n')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()

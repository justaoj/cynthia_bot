"""How well does our search already predict Foul Play's move? Reads a scripts/run_fp_probe.py output directory.

  python3 scripts/analyse_fp_probe.py runs/eval/fp_probe_v1

Foul Play's own log gives its choice each turn; our decision record gives the opponent distribution
our search produced at the same turn. Only our normal turn decisions are scored (not forced switches).
Pure text processing: needs no engine.
"""
import collections
import gzip
import json
import re
import sys
from pathlib import Path


def foul_play_choices(path):
    """(room, turn) -> Foul Play's first choice after it announced that turn, with how many options it considered."""
    choices, room, turn, considered = {}, None, None, 0
    for line in path.read_text(errors='ignore').splitlines():
        found = re.search(r'Initialized (\S+) against', line)
        if found:
            room, turn = found.group(1), None
            continue
        found = re.search(r'INFO\s+Turn: (\d+)', line)
        if found:
            turn, considered = int(found.group(1)), 0
            continue
        if re.search(r'\t[\d.]+%: \S', line):
            considered += 1
            continue
        found = re.search(r'INFO\s+Choice: (\S.*)$', line)
        if found and room and turn is not None and (room, turn) not in choices:
            choices[(room, turn)] = (found.group(1).strip(), considered)
    return choices


def main():
    out = Path(sys.argv[1])
    actual = foul_play_choices(out / 'foulplay.log')
    counts, probability, kinds = collections.Counter(), [], collections.Counter()
    with gzip.open(out / 'decisions.jsonl.gz', 'rt') as stream:
        for line in stream:
            r = json.loads(line)
            prediction = r.get('opponent_prediction') or {}
            key = (r['room'], r['turn'])
            if r['forced_switch'] or not prediction or key not in actual:
                counts['skipped'] += 1
                continue
            move, considered = actual[key]
            ranked = sorted(prediction, key=prediction.get, reverse=True)
            kind = 'switch' if move.startswith('switch') else 'move'
            counts['scored'] += 1
            counts['top1'] += ranked[0] == move
            counts['top2'] += move in ranked[:2]
            counts['not predicted at all'] += move not in prediction
            kinds[kind] += 1
            kinds[kind + ' top1'] += ranked[0] == move
            kinds['one considered'] += considered <= 1
            kinds['one considered top1'] += considered <= 1 and ranked[0] == move
            probability.append(prediction.get(move, 0.0))
    n = max(1, counts['scored'])
    report = {'decisions_scored': counts['scored'], 'skipped': counts['skipped'],
              'top1_accuracy': counts['top1'] / n, 'top2_accuracy': counts['top2'] / n,
              'mean_probability_on_actual_move': sum(probability) / n,
              'actual_move_missing_from_prediction': counts['not predicted at all'] / n,
              'when_foul_play_attacks': {'n': kinds['move'], 'top1': kinds['move top1'] / max(1, kinds['move'])},
              'when_foul_play_switches': {'n': kinds['switch'], 'top1': kinds['switch top1'] / max(1, kinds['switch'])},
              'when_foul_play_had_one_option': {'n': kinds['one considered'], 'top1': kinds['one considered top1'] / max(1, kinds['one considered'])}}
    (out / 'prediction_report.json').write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()

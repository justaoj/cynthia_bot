"""Train and test the win-probability ensemble (cynthia/learn/value.py) on human replays.

  python3 scripts/train_value.py                  # train 5 members, calibrate, write the report
  python3 scripts/train_value.py --max-shards 3   # quick smoke run

Splits (see assign_splits): no calibration or test player appears in training. The temperature
and the choice of training epoch use the calibration battles only. The pass marks are judged on
fresh_test; old_test is reported for comparison with earlier runs. Each member trains on a bootstrap sample of training battles with its
own random start; that is what makes their disagreement informative.
The run is resumable: finished members are kept and skipped.
Report (runs/models/<name>/report.json): Brier score, calibration error and reliability bins on
unseen players, the same for a constant 0.5 guess, results by game phase, and how accuracy
changes when high-disagreement positions are dropped (the abstention rule).
"""
import argparse
import gzip
import hashlib
import json
import multiprocessing
import os
import re
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cynthia.learn.value import ValueEnsemble, ValueNet, ValueSlotNet, brier, fit_curve, fit_temperature, reliability  # noqa: E402

SPLITS = {'train': 0, 'calibration': 1, 'old_test': 2, 'fresh_test': 3}
PHASES = [(1, 5), (6, 15), (16, 30), (31, 10 ** 6)]


def userid(name):
    return re.sub('[^a-z0-9]', '', name.lower())


def player_bucket(name):
    """Same rule as the player-disjoint manifest: 80% of players train, 10% validation, 10% test."""
    bucket = int(hashlib.sha256(('cynthia-player-heldout-v1:' + userid(name)).encode()).hexdigest()[:16], 16) % 100
    return 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'


def assign_splits(manifest, sources):
    """battle id -> split. No calibration or test player ever appears in a training battle.

    train        both players in the train bucket (the manifest's train battles)
    calibration  both in the validation bucket, plus half of the validation-vs-test battles
    fresh_test   the other half of the validation-vs-test battles (the manifest dropped these as mixed)
    old_test     both in the test bucket; already inspected several times while developing
    """
    names = {'train': 'train', 'validation': 'calibration', 'test': 'old_test'}
    split_of = {r['battle_id']: names[r['split']] for r in json.loads(manifest.read_text())['records']}
    for record in json.loads(sources.read_text())['records']:
        players = sorted({userid(p) for p in record.get('players', []) if userid(p)})
        if record['id'] in split_of or len(players) != 2 or set(players) & {userid(x) for x in os.environ.get('CYNTHIA_EXCLUDED_USERIDS', '').split(',') if userid(x)}:
            continue
        if {player_bucket(p) for p in players} == {'validation', 'test'}:
            odd = int(hashlib.sha256(record['id'].encode()).hexdigest(), 16) % 2
            split_of[record['id']] = 'fresh_test' if odd else 'calibration'
    return split_of


def read_shard(job):
    """One shard's rows for the manifest's battles, including per-Pokemon slot inputs."""
    path, split_of = job
    from cynthia.learn.value_features import encode, encode_field
    with np.load(path) as z:
        ids = z['battle_id']
        keep = np.array([b in split_of for b in ids])
        if not keep.any():
            return None
        part = {'state': z['state'][keep].astype(np.float16), 'value': z['value'][keep].astype(np.float32),
                'turn': z['turn'][keep].astype(np.int32), 'battle_id': ids[keep],
                'split': np.array([SPLITS[split_of[b]] for b in ids[keep]], dtype=np.int8)}
    slots, species, moves, field = [], [], [], []
    with gzip.open(str(path).replace('.npz', '.public.jsonl.gz'), 'rt') as stream:
        for wanted, line in zip(keep, stream):
            if wanted:
                state = json.loads(line)['state']
                n, sp, mv = encode(state)
                field.append(encode_field(state).astype(np.float16))
                slots.append(np.clip(np.rint(n * 100), -127, 127).astype(np.int8)); species.append(sp); moves.append(mv)
    if len(slots) != int(keep.sum()):
        raise ValueError(f'{path.name}: public rows do not line up with the encoded shard')
    part.update(slots=np.stack(slots), species=np.stack(species), moves=np.stack(moves), field=np.stack(field))
    return part


def load(dataset, manifest, cache, max_shards=None, workers=4):
    """Return dict of arrays for the manifest's battles; cached as one .npz after the first read."""
    if cache.exists():
        with np.load(cache) as z:
            return {k: z[k] for k in z.files}
    split_of = assign_splits(manifest, dataset / 'sources.json')
    paths = sorted(p for p in dataset.glob('shard_*.npz') if re.fullmatch(r'shard_\d+\.npz', p.name))[:max_shards]
    with multiprocessing.Pool(workers) as pool:
        parts = [part for part in pool.imap(read_shard, [(path, split_of) for path in paths]) if part is not None]
    data = {k: np.concatenate([part.pop(k) for part in parts]) for k in list(parts[0])}   # one key at a time keeps peak memory low
    _, data['battle'] = np.unique(data.pop('battle_id'), return_inverse=True)
    data['battle'] = data['battle'].astype(np.int32)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, **data)
    return data


def batch_of(data, rows, kind):
    keys = ('field', 'slots', 'species', 'moves') if kind == 'slots' else ('state',)
    out = {k: torch.from_numpy(data[k][rows].astype(np.float32 if k in ('state', 'slots', 'field') else np.int64)) for k in keys}
    if 'slots' in out:
        out['slots'] /= 100                                       # stored as int8 hundredths
    return out


def train_member(data, seed, kind, width, epochs, batch, pairs=False):
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    rows = np.flatnonzero((data['split'] == 0) & (data['value'] != 0.5))
    battles = np.unique(data['battle'][rows])
    counts = np.bincount(rng.choice(battles, size=len(battles), replace=True), minlength=data['battle'].max() + 1)
    rows = np.repeat(rows, counts[data['battle'][rows]])          # bootstrap over battles, not positions
    net = ValueSlotNet(width, pairs=pairs) if kind == 'slots' else ValueNet(width)
    optimiser = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = torch.nn.BCEWithLogitsLoss()
    held_out = np.flatnonzero((data['split'] == 1) & (data['value'] != 0.5))
    best, best_loss = None, float('inf')
    for _ in range(epochs):
        net.train()
        rng.shuffle(rows)
        for start in range(0, len(rows), batch):
            chunk = np.sort(rows[start:start + batch])
            optimiser.zero_grad()
            loss_fn(net(batch_of(data, chunk, kind)), torch.from_numpy(data['value'][chunk])).backward()
            optimiser.step()
        net.eval()
        with torch.inference_mode():                               # keep the epoch that predicts held-out games best
            loss = float(loss_fn(net(batch_of(data, held_out, kind)), torch.from_numpy(data['value'][held_out])))
        if loss < best_loss:
            best, best_loss = {k: v.clone() for k, v in net.state_dict().items()}, loss
    net.load_state_dict(best)
    return net.eval()


def chunked_logits(ensemble, data, rows, kind, size=32768):
    return np.concatenate([ensemble.logits(batch_of(data, rows[i:i + size], kind)) for i in range(0, len(rows), size)], axis=1)


def scores(predicted, outcome):
    bins, ece = reliability(predicted, outcome)
    decisive = outcome != 0.5
    return {'positions': int(len(outcome)), 'brier': brier(predicted, outcome), 'ece_10bins': ece,
            'accuracy': float(((predicted[decisive] >= 0.5) == (outcome[decisive] == 1)).mean()), 'reliability': bins}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dataset', default='runs/datasets/replays_full_pool_v2')
    p.add_argument('--manifest', default='runs/datasets/opponent_player_heldout/manifest.json')
    p.add_argument('--output', default='runs/models/value_ensemble_v4')
    p.add_argument('--pairs', action='store_true', help='add the matchup stage (every own Pokemon against every opposing one)')
    p.add_argument('--kind', choices=['slots', 'state'], default='slots', help='slots: per-Pokemon inputs; state: the 256-number vector only')
    p.add_argument('--members', type=int, default=5)
    p.add_argument('--width', type=int, default=128)
    p.add_argument('--epochs', type=int, default=3)
    p.add_argument('--batch', type=int, default=4096)
    p.add_argument('--seed', type=int, default=20261217)
    p.add_argument('--no-curve', dest='curve', action='store_false', help='temperature only, no monotone correction')
    p.add_argument('--max-shards', type=int)
    p.add_argument('--max-new-members', type=int, help='train at most this many members in this call, then stop')
    a = p.parse_args()
    out = ROOT / a.output
    out.mkdir(parents=True, exist_ok=True)
    data = load(ROOT / a.dataset, ROOT / a.manifest, out / 'cache.npz', a.max_shards)
    trained = 0
    for i in range(a.members):
        path = out / f'member_{i}.pt'
        if path.exists():
            continue
        if a.max_new_members is not None and trained >= a.max_new_members:
            print(f'stopped after {trained} new members; run again to continue')
            return
        torch.save(train_member(data, a.seed + i, a.kind, a.width, a.epochs, a.batch, a.pairs).state_dict(), path)
        trained += 1
        print(f'member {i} trained', flush=True)
    members = []
    for i in range(a.members):
        net = ValueSlotNet(a.width, pairs=a.pairs) if a.kind == 'slots' else ValueNet(a.width)
        net.load_state_dict(torch.load(out / f'member_{i}.pt', weights_only=True))
        members.append(net)
    ensemble = ValueEnsemble(members)
    calibration = np.flatnonzero(data['split'] == 1)
    held = chunked_logits(ensemble, data, calibration, a.kind)
    ensemble.temperature = fit_temperature(held.mean(0), data['value'][calibration])
    if a.curve:
        ensemble.curve = fit_curve(ensemble.calibrated(held)[0], data['value'][calibration])
    ensemble.save(out / 'ensemble.pt', seed=a.seed)
    report = {'kind': a.kind, 'calibration_method': 'temperature + monotone curve' if a.curve else 'temperature', 'members': a.members, 'width': a.width, 'epochs': a.epochs, 'temperature': ensemble.temperature,
              'battles': {name: int(len(np.unique(data['battle'][data['split'] == k]))) for name, k in SPLITS.items()},
              'splits': assign_splits.__doc__.split('\n\n', 1)[1].strip()}
    for name in ('calibration', 'fresh_test', 'old_test'):
        test = np.flatnonzero(data['split'] == SPLITS[name])
        logits = chunked_logits(ensemble, data, test, a.kind)
        predicted, spread = ensemble.calibrated(logits)
        each = 1 / (1 + np.exp(-logits / ensemble.temperature))
        outcome, turn = data['value'][test], data['turn'][test]
        report[name] = {'ensemble': scores(predicted, outcome),
                        'constant_half': {'brier': brier(np.full(len(outcome), 0.5), outcome)},
                        'single_members_brier': [brier(m, outcome) for m in each],
                        'by_turn': {f'{lo}-{hi if hi < 10 ** 6 else "end"}': {k: v for k, v in scores(predicted[(turn >= lo) & (turn <= hi)], outcome[(turn >= lo) & (turn <= hi)]).items() if k != 'reliability'}
                                    for lo, hi in PHASES if ((turn >= lo) & (turn <= hi)).any()},
                        'abstention': [{'keep_fraction': f, 'max_disagreement': float(np.quantile(spread, f)),
                                        **{k: v for k, v in scores(predicted[spread <= np.quantile(spread, f)], outcome[spread <= np.quantile(spread, f)]).items() if k != 'reliability'}}
                                       for f in (1.0, 0.9, 0.75, 0.5)]}
    (out / 'report.json').write_text(json.dumps(report, indent=1) + '\n')
    for name in ('calibration', 'fresh_test', 'old_test'):
        e = report[name]['ensemble']
        print(f"{name}: {e['positions']} positions, Brier {e['brier']:.4f} (0.5 guess {report[name]['constant_half']['brier']:.4f}), "
              f"calibration error {e['ece_10bins']:.4f}, accuracy {e['accuracy']:.3f}, turns 16-30 accuracy {report[name]['by_turn']['16-30']['accuracy']:.3f}")
    print(f'temperature {ensemble.temperature:.3f}')


if __name__ == '__main__':
    main()

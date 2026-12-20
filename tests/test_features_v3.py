import copy, gzip, json
from pathlib import Path
import numpy as np
import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'runs/positions/native_assistance/positions.jsonl.gz'
pytestmark = pytest.mark.skipif(not CORPUS.exists() or not (ROOT / 'data/dex_gen9.json').exists(),
                                reason='needs data/ and the generated position corpus')


def positions(n=40):
    with gzip.open(CORPUS, 'rt') as f:
        return [json.loads(line) for _, line in zip(range(n), f)]


def encode(row, mutate=None):
    from cynthia.battle.actions import legal_actions
    from cynthia.client.worker import restore
    from cynthia.eval.policies import DEX_PATH
    from cynthia.learn.features_v3 import features
    tracker = restore(row['snapshot'])
    if mutate:
        mutate(tracker)
    return features(tracker, row['request'], legal_actions(row['request']), json.loads(DEX_PATH.read_text()))


def test_shapes_finite_and_v2_unchanged():
    from cynthia.battle.actions import legal_actions
    from cynthia.client.worker import restore
    from cynthia.eval.policies import DEX_PATH
    from cynthia.learn.features_v2 import features as v2
    from cynthia.learn.features_v3 import SLOTS, SLOT_DIM
    dex = json.loads(DEX_PATH.read_text())
    for row in positions():
        f = encode(row)
        assert f['slots'].shape == (SLOTS, SLOT_DIM) and f['slot_moves'].shape == (SLOTS, 4)
        assert all(np.isfinite(v).all() for v in f.values() if v.dtype.kind == 'f')
        state, actions, mask = v2(restore(row['snapshot']), row['request'], legal_actions(row['request']), dex)
        assert (f['state'] == state).all() and (f['actions'] == actions).all() and (f['mask'] == mask).all()
        assert f['slots'][:6, 0].sum() >= 1 and f['slot_species'][0] > 0


def test_revealed_opponent_move_reaches_its_own_slot():
    """A move revealed on an earlier turn must stay attached to the Pokemon that used it."""
    row = next(r for r in positions(200) if encode(r)['slot_moves'][6:].any())
    full = encode(row)
    slot = 6 + int(np.flatnonzero(full['slot_moves'][6:].any(1))[0])
    def forget(tracker):
        from cynthia.learn.features_v2 import ordered
        foe = tracker.sides['p2' if tracker.own == 'p1' else 'p1']
        ordered(foe)[slot - 6].moves.clear()
    blind = encode(row, forget)
    assert blind['slot_moves'][slot].sum() == 0 and full['slot_moves'][slot].sum() > 0
    others = [i for i in range(12) if i != slot]
    assert (blind['slot_moves'][others] == full['slot_moves'][others]).all()


def test_model_trains_and_ignores_bench_order():
    from cynthia.learn.model_v3 import SlotPolicyValue, batch
    torch.manual_seed(0)
    rows = [encode(r) for r in positions(16)]
    x = batch(rows)
    model = SlotPolicyValue()
    logits, value = model(x)
    assert logits.shape == x['mask'].shape and value.shape == (16,)
    assert torch.isfinite(logits[x['mask']]).all() and (logits[~x['mask']] < -1e8).all()
    target = torch.zeros_like(logits); target[torch.arange(16), x['mask'].float().argmax(1)] = 1
    optim = torch.optim.AdamW(model.parameters(), lr=3e-3)
    first = None
    for _ in range(30):
        loss = -(target * model(x)[0].log_softmax(-1)).sum(-1).mean()
        first = first if first is not None else float(loss.detach())
        optim.zero_grad(); loss.backward(); optim.step()
    assert float(loss) < first
    model.eval()
    with torch.no_grad():
        swapped = {k: v.clone() for k, v in x.items()}
        for key in ('slots', 'slot_species', 'slot_moves', 'slot_items', 'slot_abilities'):
            swapped[key][:, [8, 9]] = x[key][:, [9, 8]]   # swap two opponent bench slots
        a, b = model(x), model(swapped)
        assert torch.allclose(a[0], b[0], atol=1e-4) and torch.allclose(a[1], b[1], atol=1e-4)

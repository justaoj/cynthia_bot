"""Train the per-Pokemon slot network (v3) and the current v2 network on the same expert data.

Both models see the same battles in the same order and are selected on the same validation split,
so the comparison isolates the input encoding and architecture. The test split is reported once,
after selection. Usage:

  python3 -m scripts.train_slot_model --dataset runs/datasets/expert_iteration --output runs/models/slot_v3
"""
import argparse, json, time
from pathlib import Path
import numpy as np
import torch
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT
from cynthia.learn.expert_model import ExpertPolicyValue
from cynthia.learn.model_v3 import SlotPolicyValue, INPUTS

def load(root):
    files = sorted((ROOT / root).glob('*/labels.npz'))
    parts = []
    for path in files:
        with np.load(path, allow_pickle=False) as d:
            if 'slots' not in d.files:
                continue
            parts.append({k: d[k] for k in (*INPUTS, 'target', 'value', 'split')})
    if not parts:
        raise ValueError('No battles with v3 slot features under ' + str(root))
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}

def run_model(kind, model, x):
    if kind == 'v2':
        return model(x['state'], x['actions'], x['mask'])
    return model(x)

def evaluate(kind, model, data, split, device):
    model.eval(); ix = np.flatnonzero(data['split'] == split); n = correct = 0; nll = brier = 0.
    with torch.inference_mode():
        for at in range(0, len(ix), 1024):
            sel = ix[at:at + 1024]; x = {k: torch.from_numpy(data[k][sel]).to(device) for k in (*INPUTS, 'target', 'value')}
            logits, value = run_model(kind, model, x); logp = logits.log_softmax(-1)
            n += len(sel); correct += int((logits.argmax(1) == x['target'].argmax(1)).sum())
            nll += float(-(x['target'] * logp).sum()); brier += float(((value.sigmoid() - x['value']) ** 2).sum())
    return {'positions': n, 'agreement': correct / max(1, n), 'soft_target_nll': nll / max(1, n), 'value_brier': brier / max(1, n)}

def train(kind, data, out, epochs, seed, device):
    torch.manual_seed(seed); model = (ExpertPolicyValue() if kind == 'v2' else SlotPolicyValue()).to(device)
    optim = torch.optim.AdamW(model.parameters(), lr=3e-4); train_ix = np.flatnonzero(data['split'] == 'train')
    rng = np.random.default_rng(seed); best = float('inf'); history = []
    for epoch in range(epochs):
        started = time.time(); model.train(); rng.shuffle(train_ix)
        for at in range(0, len(train_ix), 512):
            sel = train_ix[at:at + 512]; x = {k: torch.from_numpy(data[k][sel]).to(device) for k in (*INPUTS, 'target', 'value')}
            logits, value = run_model(kind, model, x)
            loss = -(x['target'] * logits.log_softmax(-1)).sum(-1).mean() + .25 * torch.nn.functional.binary_cross_entropy_with_logits(value, x['value'])
            optim.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 5); optim.step()
        metrics = {'epoch': epoch + 1, 'seconds': time.time() - started, 'validation': evaluate(kind, model, data, 'validation', device)}
        history.append(metrics); print(kind, json.dumps(metrics), flush=True)
        if metrics['validation']['soft_target_nll'] < best:
            best = metrics['validation']['soft_target_nll']
            torch.save({'model': {k: v.cpu() for k, v in model.state_dict().items()}, 'kind': kind, 'epoch': epoch + 1}, out / f'best_{kind}.pt')
    saved = torch.load(out / f'best_{kind}.pt', map_location=device, weights_only=True); model.load_state_dict(saved['model'])
    return {'history': history, 'selected_epoch': saved['epoch'], 'test': evaluate(kind, model, data, 'test', device),
            'parameters': sum(p.numel() for p in model.parameters())}

def main():
    p = argparse.ArgumentParser(); p.add_argument('--dataset', default='runs/datasets/expert_iteration')
    p.add_argument('--output', default='runs/models/slot_v3'); p.add_argument('--epochs', type=int, default=10)
    p.add_argument('--seed', type=int, default=20261210); a = p.parse_args()
    out = ROOT / a.output; out.mkdir(parents=True, exist_ok=True); data = load(a.dataset)
    device = 'mps' if torch.backends.mps.is_available() else 'cpu'; torch.set_num_threads(2)
    report = {'dataset': a.dataset, 'positions': {s: int((data['split'] == s).sum()) for s in ('train', 'validation', 'test')}, 'device': device}
    for kind in ('v2', 'v3'):
        report[kind] = train(kind, data, out, a.epochs, a.seed, device)
    atomic(out / 'report.json', report); print(json.dumps({k: report[k]['test'] for k in ('v2', 'v3')}), flush=True)

if __name__ == '__main__':
    main()

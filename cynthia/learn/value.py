"""Win-probability ensemble: several small value networks plus the checks that decide when to trust them.

Two member types. ``ValueNet`` maps the 256-number state vector (features_v2) to one logit.
``ValueSlotNet`` also reads one row per Pokemon (value_features.py), so it knows species, HP and
fainted status of both benches. Inputs are a dict of arrays: ``state`` for ValueNet; ``field``,
``slots``, ``species`` and ``moves`` (all from value_features.py) for ValueSlotNet.
The ensemble answer is sigmoid(mean logit / temperature); the spread of the members' own
probabilities is the disagreement used to abstain. Nothing here is imported by the playing code.
"""
import numpy as np
import torch
from torch import nn

from .features_v2 import STATE_DIM


class ValueNet(nn.Module):
    kind = 'state'

    def __init__(self, width=128, inputs=STATE_DIM):
        super().__init__()
        self.sizes = dict(width=width, inputs=inputs)
        self.body = nn.Sequential(nn.Linear(inputs, width), nn.ReLU(), nn.Linear(width, width), nn.ReLU(), nn.Linear(width, 1))

    def forward(self, batch):
        return self.body(batch['state']).squeeze(-1)


class ValueSlotNet(nn.Module):
    """Each Pokemon -> one vector; each team -> (active, mean of bench, max of bench); both teams + field -> logit.

    Every position of a battle has the same label, so a network can cheat by memorising which teams
    won. Three guards: small embeddings, hiding species and moves at random while training
    (``id_dropout``), and material totals (Pokemon left and HP left on each side) fed in directly.
    """

    kind = 'slots'

    def __init__(self, width=128, slot_inputs=47, species=1519, moves=939, field=27, id_dropout=0.5, pairs=False):
        super().__init__()
        self.sizes = dict(width=width, slot_inputs=slot_inputs, species=species, moves=moves, field=field, id_dropout=id_dropout, pairs=pairs)
        self.pairs = pairs
        self.id_dropout = id_dropout
        self.species = nn.Embedding(species, 16, padding_idx=0)
        self.moves = nn.Embedding(moves, 8, padding_idx=0)
        self.slot = nn.Sequential(nn.Linear(slot_inputs + 16 + 8, width), nn.ReLU(), nn.Linear(width, width), nn.ReLU())
        if pairs:
            # Matchup stage: every one of our Pokemon against every one of theirs, then pooled.
            self.pair = nn.Sequential(nn.Linear(2 * width, width), nn.ReLU(), nn.Linear(width, width), nn.ReLU())
        self.head = nn.Sequential(nn.Linear((8 if pairs else 6) * width + field + 4, 2 * width), nn.ReLU(), nn.Dropout(0.2),
                                  nn.Linear(2 * width, width), nn.ReLU(), nn.Linear(width, 1))

    @staticmethod
    def material(slots):
        """Pokemon left and total HP fraction left, ours then theirs. Unseen opponents count as full."""
        seen, alive, hp = slots[..., 0], slots[..., 1], slots[..., 3]
        unseen = 6 - seen[:, 6:].sum(1)
        return torch.stack([(seen[:, :6] * alive[:, :6]).sum(1), (seen[:, 6:] * alive[:, 6:]).sum(1) + unseen,
                            (hp[:, :6] * alive[:, :6] * seen[:, :6]).sum(1), (hp[:, 6:] * alive[:, 6:] * seen[:, 6:]).sum(1) + unseen], dim=1) / 6

    def forward(self, batch):
        slots, species, moves = batch['slots'], batch['species'].long(), batch['moves'].long()
        if self.training and self.id_dropout:
            species = species * (torch.rand(species.shape) >= self.id_dropout)
            moves = moves * (torch.rand(moves.shape) >= self.id_dropout)
        known = (moves > 0).unsqueeze(-1).float()
        move_mean = (self.moves(moves) * known).sum(2) / known.sum(2).clamp(min=1)
        rows = self.slot(torch.cat([slots, self.species(species), move_mean], dim=-1))
        rows = rows * slots[..., :1]                                  # unseen Pokemon contribute nothing
        teams = []
        for start in (0, 6):
            team, seen = rows[:, start:start + 6], slots[:, start + 1:start + 6, :1]
            bench = team[:, 1:]
            teams += [team[:, 0], bench.sum(1) / seen.sum(1).clamp(min=1), bench.max(1).values]
        if self.pairs:
            ours, theirs = rows[:, :6], rows[:, 6:]
            grid = self.pair(torch.cat([ours[:, :, None, :].expand(-1, -1, 6, -1), theirs[:, None, :, :].expand(-1, 6, -1, -1)], dim=-1))
            both = slots[:, :6, None, :1] * slots[:, None, 6:, :1] * slots[:, :6, None, 1:2] * slots[:, None, 6:, 1:2]   # both seen and alive
            grid = grid * both
            teams += [grid.sum((1, 2)) / both.sum((1, 2)).clamp(min=1), grid.amax((1, 2))]
        return self.head(torch.cat(teams + [batch['field'], self.material(slots)], dim=-1)).squeeze(-1)


def build_member(kind, sizes):
    return ValueSlotNet(**sizes) if kind == 'slots' else ValueNet(**sizes)


class ValueEnsemble:
    def __init__(self, members, temperature=1.0, curve=None):
        if not members or temperature <= 0:
            raise ValueError('Need at least one member and a positive temperature')
        self.members = [m.eval() for m in members]
        self.temperature = float(temperature)
        self.curve = curve                      # optional (xs, ys) from fit_curve, applied after the temperature

    @classmethod
    def load(cls, path):
        saved = torch.load(path, map_location='cpu', weights_only=True)
        members = []
        for weights in saved['members']:
            net = build_member(saved['kind'], saved['sizes'])
            net.load_state_dict(weights)
            members.append(net)
        return cls(members, saved['temperature'], saved.get('curve'))

    def save(self, path, **extra):
        first = self.members[0]
        torch.save({'members': [m.state_dict() for m in self.members], 'temperature': self.temperature, 'curve': self.curve,
                    'kind': first.kind, 'sizes': first.sizes, **extra}, path)

    @torch.inference_mode()
    def logits(self, inputs):
        """Member logits, shape (members, positions). ``inputs`` is a dict of arrays (a bare array means ``state``)."""
        if not isinstance(inputs, dict):
            inputs = {'state': inputs}
        batch = {k: torch.as_tensor(np.asarray(v), dtype=torch.float32 if k in ('state', 'slots', 'field') else torch.long) for k, v in inputs.items()}
        return torch.stack([m(batch) for m in self.members]).numpy()

    def predict(self, states):
        """Return (win probability, disagreement) per position.

        Disagreement is the standard deviation of the members' calibrated probabilities.
        """
        return self.calibrated(self.logits(states))

    def calibrated(self, logits):
        """(win probability, disagreement) from member logits."""
        scaled = np.asarray(logits) / self.temperature
        probability = 1 / (1 + np.exp(-scaled.mean(0)))
        if self.curve is not None:
            probability = np.interp(probability, self.curve[0], self.curve[1])
        return probability, (1 / (1 + np.exp(-scaled))).std(0)


def brier(predicted, outcome):
    return float(np.mean((np.asarray(predicted) - np.asarray(outcome)) ** 2))


def reliability(predicted, outcome, bins=10):
    """Per-bin counts, mean prediction and observed win rate, plus expected calibration error."""
    predicted, outcome = np.asarray(predicted, dtype=float), np.asarray(outcome, dtype=float)
    index = np.minimum((predicted * bins).astype(int), bins - 1)
    rows, error = [], 0.0
    for b in range(bins):
        keep = index == b
        count = int(keep.sum())
        row = {'low': b / bins, 'high': (b + 1) / bins, 'count': count, 'mean_prediction': None, 'observed': None}
        if count:
            row['mean_prediction'] = float(predicted[keep].mean())
            row['observed'] = float(outcome[keep].mean())
            error += count / len(predicted) * abs(row['mean_prediction'] - row['observed'])
        rows.append(row)
    return rows, float(error)


def fit_temperature(mean_logits, outcome, low=0.25, high=8.0, steps=60):
    """Temperature that minimises log loss of sigmoid(logit / T) on held-out positions (golden-section search)."""
    z, y = np.asarray(mean_logits, dtype=float), np.asarray(outcome, dtype=float)

    def loss(t):
        s = z / t
        return float(np.mean(np.logaddexp(0, s) - y * s))
    ratio = (5 ** 0.5 - 1) / 2
    a, b = np.log(low), np.log(high)
    c, d = b - ratio * (b - a), a + ratio * (b - a)
    for _ in range(steps):
        if loss(np.exp(c)) < loss(np.exp(d)):
            b, d = d, c
            c = b - ratio * (b - a)
        else:
            a, c = c, d
            d = a + ratio * (b - a)
    return float(np.exp((a + b) / 2))


def fit_curve(predicted, outcome, bins=20):
    """Monotone correction for miscalibration a single temperature cannot fix.

    Sort held-out predictions into equal-count bins, take each bin's mean prediction and observed
    win rate, force the win rates to be non-decreasing (pool adjacent violators), and return the
    points (xs, ys) for linear interpolation. Symmetric by construction of the data: every battle
    appears once from each side.
    """
    predicted, outcome = np.asarray(predicted, dtype=float), np.asarray(outcome, dtype=float)
    order = np.argsort(predicted)
    groups = [[float(predicted[i].mean()), float(outcome[i].mean()), len(i)] for i in np.array_split(order, bins) if len(i)]
    merged = []
    for x, y, n in groups:
        merged.append([x, y, n])
        while len(merged) > 1 and merged[-2][1] > merged[-1][1]:
            (x1, y1, n1), (x2, y2, n2) = merged[-2], merged[-1]
            merged[-2:] = [[(x1 * n1 + x2 * n2) / (n1 + n2), (y1 * n1 + y2 * n2) / (n1 + n2), n1 + n2]]
    xs = [0.0] + [m[0] for m in merged] + [1.0]
    ys = [0.0] + [m[1] for m in merged] + [1.0]
    return xs, ys

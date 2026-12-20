"""Policy/value network over per-Pokemon slots (features_v3).

Each of the twelve Pokemon becomes one token: its numeric row plus learned embeddings of species,
known moves, item and ability. A field token carries the v2 global vector. A small Transformer
encoder lets every token attend to every other, so the network can relate, for example, a move
revealed by the opponent's benched Pokemon to our active's type. There is no positional encoding
inside a team, so the output does not depend on the order of the benched Pokemon.

Action scoring: each legal action (v2 action vector plus an embedding of its move or switch-in)
attends over the twelve slot tokens, then is scored against the field token.
"""
import torch
from torch import nn
from .features_v2 import STATE_DIM, ACTION_DIM
from .features_v3 import SLOT_DIM, SLOTS, MOVES, SPECIES_VOCAB, MOVE_VOCAB, HASH_BUCKETS

INPUTS = ('state', 'actions', 'mask', 'slots', 'slot_species', 'slot_moves', 'slot_items', 'slot_abilities',
          'action_moves', 'action_species')


class SlotPolicyValue(nn.Module):
    def __init__(self, width=128, layers=2, heads=4, species_dim=48, move_dim=32, tag_dim=16):
        super().__init__()
        self.species = nn.Embedding(SPECIES_VOCAB, species_dim, padding_idx=0)
        self.moves = nn.Embedding(MOVE_VOCAB, move_dim, padding_idx=0)
        self.items = nn.Embedding(HASH_BUCKETS, tag_dim, padding_idx=0)
        self.abilities = nn.Embedding(HASH_BUCKETS, tag_dim, padding_idx=0)
        self.team = nn.Embedding(3, width)  # 0 field, 1 ours, 2 theirs
        self.slot_in = nn.Sequential(nn.Linear(SLOT_DIM + species_dim + move_dim + 2 * tag_dim, width), nn.ReLU(),
                                     nn.Linear(width, width))
        self.field_in = nn.Sequential(nn.Linear(STATE_DIM, width), nn.ReLU(), nn.Linear(width, width))
        layer = nn.TransformerEncoderLayer(width, heads, 2 * width, dropout=0., batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.action_in = nn.Sequential(nn.Linear(ACTION_DIM + move_dim + species_dim, width), nn.ReLU(),
                                       nn.Linear(width, width))
        self.action_attention = nn.MultiheadAttention(width, heads, batch_first=True)
        self.score = nn.Sequential(nn.Linear(2 * width, width), nn.ReLU(), nn.Linear(width, 1))
        self.value = nn.Sequential(nn.Linear(width, width), nn.ReLU(), nn.Linear(width, 1))
        self.register_buffer('teams', torch.tensor([0] + [1] * 6 + [2] * 6), persistent=False)

    def tokens(self, x):
        known = (x['slot_moves'] > 0).unsqueeze(-1)
        moves = (self.moves(x['slot_moves']) * known).sum(-2) / known.sum(-2).clamp(min=1)
        slot = torch.cat([x['slots'], self.species(x['slot_species']), moves,
                          self.items(x['slot_items']), self.abilities(x['slot_abilities'])], -1)
        tokens = torch.cat([self.field_in(x['state']).unsqueeze(1), self.slot_in(slot)], 1) + self.team(self.teams)
        absent = torch.cat([torch.zeros_like(x['slots'][:, :1, 0], dtype=torch.bool), x['slots'][..., 0] == 0], 1)
        return self.encoder(tokens, src_key_padding_mask=absent), absent

    def forward(self, x):
        encoded, absent = self.tokens(x)
        field = encoded[:, 0]
        actions = self.action_in(torch.cat([x['actions'], self.moves(x['action_moves']),
                                            self.species(x['action_species'])], -1))
        context, _ = self.action_attention(actions, encoded, encoded, key_padding_mask=absent)
        logits = self.score(torch.cat([actions + context, field.unsqueeze(1).expand_as(actions)], -1)).squeeze(-1)
        return logits.masked_fill(~x['mask'], -1e9), self.value(field).squeeze(-1)


def batch(rows):
    """Stack a list of features_v3 dicts into tensors."""
    import numpy as np
    return {k: torch.from_numpy(np.stack([r[k] for r in rows])) for k in INPUTS}

"""Per-Pokemon inputs for the value network, built from a tracker snapshot (``Tracker.snapshot()``).

Why this exists: when an opposing Pokemon switches out and its identity is not yet confirmed
(it could be an Illusion), the tracker moves what it saw into ``identity_history`` and resets the
entry in ``side.pokemon``. The search reads the history through ``inference_view``; the v1/v2/v3
learned features read ``side.pokemon`` directly, so they see the opponent's bench as "HP unknown"
and never see that a benched opponent has fainted. ``resolved`` puts the last observation back.
It does not resolve real Illusion cases: there the last observation may belong to Zoroark.
"""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SLOTS = 12                       # rows 0-5 ours (active first), rows 6-11 theirs (active first)
STATUSES = ('brn', 'par', 'slp', 'frz', 'psn', 'tox')
BOOSTS = ('atk', 'def', 'spa', 'spd', 'spe', 'accuracy', 'evasion')
STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')
WEATHERS = ('sunnyday', 'raindance', 'sandstorm', 'snowscape', 'hail')
HAZARDS = (('stealthrock', 1), ('spikes', 3), ('toxicspikes', 2), ('stickyweb', 1))
SCREENS = ('reflect', 'lightscreen', 'auroraveil', 'tailwind')
FIELD_DIM = 4 + len(WEATHERS) + 2 * (1 + len(HAZARDS) + len(SCREENS))


def to_id(text):
    return ''.join(c for c in str(text or '').lower() if c.isalnum())


@lru_cache(maxsize=1)
def tables():
    dex = json.loads((ROOT / 'data/dex_gen9.json').read_text())
    species = {name: i + 1 for i, name in enumerate(sorted(dex['species']))}
    moves = {name: i + 1 for i, name in enumerate(sorted(dex['moves']))}
    types = {name: i for i, name in enumerate(sorted(dex['types']))}
    return dex['species'], species, moves, types


def dimensions():
    _, species, moves, types = tables()
    numeric = 5 + len(STATUSES) + 1 + len(BOOSTS) + 3 + len(STATS) + len(types)
    return numeric, len(species) + 1, len(moves) + 1


def resolved(side, own):
    """The side's Pokemon as plain dicts, active first, with switched-out opponents' last observation restored."""
    mons = dict(side['pokemon'])
    if not own:
        for record in side.get('identity_history', []):
            name = record['apparent_name']
            if name != side.get('active') and name in mons:
                mons[name] = record['observations']
    active = side.get('active')
    return ([mons[active]] if active in mons else []) + [m for name, m in mons.items() if name != active]


def encode_field(state):
    """Turn, weather, terrain, Trick Room, then per side (ours first): Tera used, hazards, screens."""
    out = np.zeros(FIELD_DIM, dtype=np.float32)
    out[0] = min(state.get('turn') or 0, 100) / 100
    weather = to_id(state.get('weather'))
    out[1] = bool(weather)
    if weather in WEATHERS:
        out[2 + WEATHERS.index(weather)] = 1
    at = 2 + len(WEATHERS)
    out[at] = bool(state.get('terrain'))
    out[at + 1] = 'trickroom' in (state.get('field') or {})
    at += 2
    own_id = state['own']
    for side_id in (own_id, 'p2' if own_id == 'p1' else 'p1'):
        side = state['sides'][side_id]
        conditions = {to_id(k): v for k, v in (side.get('conditions') or {}).items()}
        out[at] = bool(side.get('tera_used'))
        for i, (name, most) in enumerate(HAZARDS):
            level = conditions.get(name, 0)
            out[at + 1 + i] = min(float(level) if isinstance(level, (int, float)) else 1.0, most) / most
        for i, name in enumerate(SCREENS):
            out[at + 1 + len(HAZARDS) + i] = name in conditions
        at += 1 + len(HAZARDS) + len(SCREENS)
    return out


def encode(state):
    """Return (numeric [12, D] float32, species ids [12] int16, move ids [12, 4] int16) for one snapshot."""
    dex, species_ids, move_ids, type_ids = tables()
    width = dimensions()[0]
    numeric = np.zeros((SLOTS, width), dtype=np.float32)
    species = np.zeros(SLOTS, dtype=np.int16)
    moves = np.zeros((SLOTS, 4), dtype=np.int16)
    own_id = state['own']
    for team, side_id in enumerate((own_id, 'p2' if own_id == 'p1' else 'p1')):
        side = state['sides'][side_id]
        for position, mon in enumerate(resolved(side, team == 0)[:6]):
            row, out = team * 6 + position, numeric[team * 6 + position]
            fainted = mon.get('status') == 'fnt' or mon.get('hp') == 0
            known = mon.get('hp') is not None
            out[0] = 1                                              # this Pokemon has been seen
            out[1] = not fainted
            out[2] = position == 0 and mon.get('name') == side.get('active')
            out[3] = (mon['hp'] / max(1, mon.get('maxhp') or 100)) if known else 1.0
            out[4] = known
            if mon.get('status') in STATUSES:
                out[5 + STATUSES.index(mon['status'])] = 1
            at = 5 + len(STATUSES)
            out[at] = (mon.get('level') or 100) / 100
            for i, name in enumerate(BOOSTS):
                out[at + 1 + i] = (mon.get('boosts') or {}).get(name, 0) / 6
            at += 1 + len(BOOSTS)
            out[at] = bool(mon.get('tera'))
            out[at + 1] = bool(mon.get('item'))
            out[at + 2] = len(mon.get('moves') or {}) / 4
            at += 3
            key = to_id(mon.get('species'))
            entry = dex.get(key, {})
            for i, name in enumerate(STATS):
                out[at + i] = entry.get('baseStats', {}).get(name, 0) / 200
            at += len(STATS)
            for name in ([mon['tera']] if mon.get('tera') else entry.get('types', [])):
                if name in type_ids:
                    out[at + type_ids[name]] = 1
            species[row] = species_ids.get(key, 0)
            for i, move in enumerate(list(mon.get('moves') or {})[:4]):
                moves[row, i] = move_ids.get(to_id(move), 0)
    return np.round(numeric, 2), species, moves      # two decimals: stored as int8 hundredths in training caches

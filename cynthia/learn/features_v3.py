"""Per-Pokemon slot features: everything revealed so far, for all twelve Pokemon.

The v1/v2 encoders squeeze each team into one vector. Species are hashed into 16 shared buckets,
the opponent's revealed moves appear only through a set-posterior summary, and benched Pokemon
carry little more than HP. A network on top of them cannot tell which opponent revealed which move,
or what our bench can do.

This encoder keeps one row per Pokemon (six of ours, six of theirs). Each row holds the identity
and every fact the tracker has accumulated over the battle: species, types, base stats, HP,
status, revealed or known moves, item, ability, Tera, boosts, the generated-set posterior and
type matchups against the opposing active Pokemon. Unrevealed opponent slots are marked absent. The
tracker is the memory: it already carries these facts from earlier turns, so the network sees the
whole battle so far without needing a recurrent layer.

Only public information and our own request are used; opponent hidden truth is never read.
"""
from functools import lru_cache
import hashlib
import json
import numpy as np
from cynthia.battle.tracker import to_id
from .features_v2 import (ROOT, MAX_ACTIONS, features as features_v2, ordered, posterior, effectiveness,
                          hp as hp_fraction, stage)

SLOTS = 12          # rows 0-5: our Pokemon (active first); rows 6-11: opponent (active first)
MOVES = 4
HASH_BUCKETS = 512  # items and abilities have no dex catalog; hashed ids feed small embeddings
STATUSES = ('brn', 'par', 'slp', 'frz', 'psn', 'tox')
BOOSTS = ('atk', 'def', 'spa', 'spd', 'spe', 'accuracy', 'evasion')
STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')


@lru_cache(maxsize=1)
def dex():
    return json.loads((ROOT / 'data/dex_gen9.json').read_text())


@lru_cache(maxsize=1)
def vocab():
    """Stable integer ids; 0 means empty or unknown."""
    d = dex()
    return ({k: i + 1 for i, k in enumerate(sorted(d['species']))},
            {k: i + 1 for i, k in enumerate(sorted(d['moves']))},
            sorted(d['types']))


def hashed(value):
    if not value:
        return 0
    return 1 + int.from_bytes(hashlib.sha256(value.encode()).digest()[:4], 'big') % (HASH_BUCKETS - 1)


TYPES = len(vocab()[2])
POSTERIOR = 12
SLOT_DIM = 4 + 1 + len(STATUSES) + 1 + 4 + 2 + 1 + len(STATS) + TYPES + TYPES + len(BOOSTS) + POSTERIOR + 4
SPECIES_VOCAB = len(vocab()[0]) + 1
MOVE_VOCAB = len(vocab()[1]) + 1


def species_entry(species):
    d = dex()['species']
    key = to_id(species)
    if key in d:
        return key, d[key]
    base = key.split('mega')[0] if 'mega' in key else key
    return (base, d[base]) if base in d else (key, {})


def _request_mons(request):
    out = {}
    for mon in (request.get('side') or {}).get('pokemon', []):
        name = mon.get('ident', '').split(': ', 1)[-1]
        out[name] = mon
    return out


def _matchup(moves, types):
    """Best type multiplier among known damaging moves against ``types`` (0 when none known)."""
    best = 0.
    for move_id in moves:
        move = dex()['moves'].get(move_id, {})
        if move.get('category', 'Status') == 'Status':
            continue
        best = max(best, effectiveness(move.get('type', 'Normal'), types, dex()))
    return best


def _types(mon, entry):
    return [mon.tera] if mon.tera else entry.get('types', [])


def encode_side(tracker, side_id, own, request, opposing_active, opposing_moves):
    """Rows for one team: numeric features, species id, move ids, item hash, ability hash."""
    numeric = np.zeros((6, SLOT_DIM), dtype=np.float32)
    species_ids = np.zeros(6, dtype=np.int64)
    move_ids = np.zeros((6, MOVES), dtype=np.int64)
    items = np.zeros(6, dtype=np.int64)
    abilities = np.zeros(6, dtype=np.int64)
    species_vocab, move_vocab, type_names = vocab()
    side = tracker.sides[side_id]
    requested = _request_mons(request) if own else {}
    opposing_types = []
    if opposing_active is not None:
        opposing_types = _types(opposing_active, species_entry(opposing_active.original_species if opposing_active.transformed and opposing_active.original_species else opposing_active.species)[1])
    for row, mon in enumerate(ordered(side)):
        key, entry = species_entry(mon.original_species if mon.transformed and mon.original_species else mon.species)
        info = requested.get(mon.name, {})
        moves = [to_id(m) for m in info.get('moves', [])] if info else list(mon.moves)
        item = to_id(info.get('item', '')) if info else (mon.item or '')
        ability = to_id(info.get('ability', info.get('baseAbility', ''))) if info else (mon.ability or '')
        tera_type = info.get('teraType', '') if info else mon.tera_type
        v = numeric[row]
        at = 0
        fainted = mon.hp == 0 or mon.status == 'fnt'
        v[at:at + 4] = (1., float(mon.name == side.active), float(fainted), hp_fraction(mon)); at += 4
        v[at] = mon.level / 100; at += 1
        for i, status in enumerate(STATUSES):
            v[at + i] = mon.status == status
        at += len(STATUSES)
        v[at] = len(moves) / MOVES; at += 1
        v[at:at + 4] = (bool(item), bool(mon.last_item and not mon.item), bool(ability), mon.transformed); at += 4
        v[at:at + 2] = (bool(mon.tera), bool(tera_type)); at += 2
        v[at] = own; at += 1
        stats = entry.get('baseStats', {})
        for i, stat in enumerate(STATS):
            v[at + i] = stats.get(stat, 0) / 255
        at += len(STATS)
        for name in _types(mon, entry):
            if name in type_names:
                v[at + type_names.index(name)] = 1.
        at += TYPES
        if tera_type in type_names:
            v[at + type_names.index(tera_type)] = 1.
        at += TYPES
        if mon.name == side.active:
            for i, stat in enumerate(BOOSTS):
                v[at + i] = mon.boosts.get(stat, 0) / 6
        at += len(BOOSTS)
        if not own:
            rows, contradiction = posterior(key, tuple(sorted(moves)), mon.item, mon.ability, mon.tera_type or None)
            if rows:
                weights = np.array([w for _, w in rows], dtype=np.float64)
                v[at] = min(len(rows), 64) / 64
                v[at + 1] = float(-(weights * np.log(np.maximum(weights, 1e-12))).sum() / max(1, np.log(max(2, len(rows)))))
                v[at + 2] = weights.max()
                groups = [{'choicescarf'}, {'lifeorb'}, {'leftovers', 'blacksludge'}, {'assaultvest'}, {'eviolite'},
                          {'choiceband', 'choicespecs'}, {'heavydutyboots'}]
                for j, names in enumerate(groups, 3):
                    v[at + j] = sum(w for c, w in rows if c['item'] in names)
                v[at + 10] = sum(w * c.get('speed', 200) for c, w in rows) / 500
            v[at + 11] = contradiction
        at += POSTERIOR
        mine = _matchup(moves, opposing_types) if opposing_types else 0.
        theirs = _matchup(opposing_moves, _types(mon, entry)) if opposing_moves else 0.
        speed = stats.get('spe', 0) * stage(mon.boosts.get('spe', 0) if mon.name == side.active else 0)
        v[at:at + 4] = (mine / 4, theirs / 4, speed / 255, sum(1 for m in moves if m in move_vocab and dex()['moves'][m].get('category') == 'Status') / MOVES)
        at += 4
        assert at == SLOT_DIM
        species_ids[row] = species_vocab.get(key, 0)
        for i, move in enumerate(moves[:MOVES]):
            move_ids[row, i] = move_vocab.get(move, 0)
        items[row] = hashed(item)
        abilities[row] = hashed(ability)
    return numeric, species_ids, move_ids, items, abilities


def action_targets(actions, request):
    """Move id for move actions, species id for switches (embedded next to the v2 action vector)."""
    species_vocab, move_vocab, _ = vocab()
    move_ids = np.zeros(MAX_ACTIONS, dtype=np.int64)
    species_ids = np.zeros(MAX_ACTIONS, dtype=np.int64)
    bench = (request.get('side') or {}).get('pokemon', [])
    for i, action in enumerate(actions):
        if action.move_id:
            move_ids[i] = move_vocab.get(action.move_id, 0)
        elif action.command.startswith('switch '):
            mon = bench[int(action.command.split()[1]) - 1]
            species_ids[i] = species_vocab.get(species_entry(mon['details'].split(',')[0])[0], 0)
    return move_ids, species_ids


def features(tracker, request, actions, dex_catalog):
    """Return a dict of arrays; ``state``/``actions``/``mask`` are the unchanged v2 vectors."""
    state, candidate, mask = features_v2(tracker, request, actions, dex_catalog)
    foe_id = 'p2' if tracker.own == 'p1' else 'p1'
    ours, theirs = tracker.sides[tracker.own], tracker.sides[foe_id]
    own_active, foe_active = ours.pokemon.get(ours.active), theirs.pokemon.get(theirs.active)
    request_mons = _request_mons(request)
    own_active_moves = [to_id(m) for m in request_mons.get(ours.active, {}).get('moves', [])] if own_active else []
    foe_active_moves = list(foe_active.moves) if foe_active else []
    own_rows = encode_side(tracker, tracker.own, True, request, foe_active, foe_active_moves)
    foe_rows = encode_side(tracker, foe_id, False, request, own_active, own_active_moves)
    numeric, species_ids, move_ids, items, abilities = (np.concatenate(parts) for parts in zip(own_rows, foe_rows))
    action_moves, action_species = action_targets(actions, request)
    out = dict(state=state, actions=candidate, mask=mask, slots=numeric, slot_species=species_ids,
               slot_moves=move_ids, slot_items=items, slot_abilities=abilities,
               action_moves=action_moves, action_species=action_species)
    for name, value in out.items():
        if value.dtype.kind == 'f' and not np.isfinite(value).all():
            raise ValueError('Nonfinite v3 features: ' + name)
    return out

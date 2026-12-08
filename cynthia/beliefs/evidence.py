"""Conservative evidence about original sets, distinct from current battle state."""
from .model import Evidence

TRANSFER_MOVES={'trick','switcheroo','thief','covet','bestow'}
TRANSFER_ABILITIES={'magician','pickpocket','pickup','symbiosis'}


def original_set_evidence(tracker,side_id,name):
    side=tracker.sides[side_id];mon=side.pokemon[name]
    # A displayed identity can still be a disguise. During that appearance, only
    # observations predating it can be attached unconditionally to this species.
    if side.active==name and not tracker.appearance_confirmed.get(side_id,False):
        previous=tracker.appearance_before.get(side_id)
        if not previous or previous[0]!=name:return Evidence()
        mon=previous[1]
    moves=mon.original_moves if mon.transformed else mon.moves
    ability=mon.base_ability if mon.temporary_ability or mon.transformed else mon.ability
    # The tracker correctly stores CURRENT items. After any revealed transfer,
    # their origin is uncertain, so omit item constraints rather than infer an
    # original held item from an acquired one. This loses some information safely.
    transfers=any(TRANSFER_MOVES.intersection(p.moves) for s in tracker.sides.values() for p in s.pokemon.values())
    natural_changes={'embodyaspect':'defiant','embodyaspectteal':'defiant','embodyaspectwellspring':'waterabsorb','embodyaspecthearthflame':'moldbreaker','embodyaspectcornerstone':'sturdy','terashell':'terashift','teraformzero':'terashift'}
    ability=natural_changes.get(ability,ability)
    item=None if transfers or ability in TRANSFER_ABILITIES else mon.item or None
    return Evidence(moves=set(moves)-{'struggle'},item=item,ability=ability,tera_type=mon.tera_type or None)

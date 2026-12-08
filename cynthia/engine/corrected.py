"""Versioned adapter corrections, evaluated separately from the frozen floor.

The pivot knockout correction asks native search for simultaneous replacements;
this avoids an unsupported slow-pivot/dead-opponent combination. Showdown's
replacement order remains an explicitly documented approximation.
"""
from cynthia.battle.tracker import to_id
from cynthia.client.worker import policy_snapshot,restore
from .floor import FloorPolicy
from .worlds import sample_world


def normalize_pivot(frame):
    own,foe=frame['sides']
    active=foe['pokemon'][foe['active_index']]
    if own['force_switch'] and foe['force_switch'] and active['hp']==0:
        own['slow_uturn_move']=False
    return frame


class CorrectedFloor(FloorPolicy):
    def build_world(self,tracker,request,seed):
        foe='p2' if tracker.own=='p1' else 'p1'
        aliases=[m for m in tracker.sides[foe].pokemon.values() if to_id(m.species)=='greninja' and 'battlebond' in (m.ability,m.base_ability)]
        if aliases:
            tracker=restore(policy_snapshot(tracker)) if hasattr(tracker,'snapshot') else tracker
            for mon in tracker.sides[foe].pokemon.values():
                if to_id(mon.species)=='greninja' and 'battlebond' in (mon.ability,mon.base_ability):mon.species='Greninja-Bond'
        world=sample_world(tracker,request,seed);normalize_pivot(world.frame);return world

"""Conservative evidence that an original set did not hold Heavy-Duty Boots.

A public entry-hazard damage message proves effective Boots were absent. Use
that observation only for confirmed identities, before any public item change
or item-transfer move in the episode, and outside item-suppression histories.
Existing facts survive later item changes because they concern the original set.
"""
from cynthia.battle.tracker import to_id
from .worlds import canonical


def hazard_likelihood(candidate, observations):
    if candidate.get('ability') == 'klutz':
        return 1.
    return .05 if candidate.get('item') == 'heavydutyboots' and observations else 1.


class HazardMemory:
    def __init__(self):
        self.history = {}
        self.entries = {}
        self.unsafe = False

    def reset(self):
        self.__init__()

    def feed(self, text):
        for line in text.splitlines():
            parts = line.split('|')[1:]
            if not parts:
                continue
            event, args = parts[0], parts[1:]
            if event in {'-item', '-enditem'}:
                self.unsafe = True
            if event == 'move' and len(args) > 1 and to_id(args[1]) in {'trick','switcheroo','thief','covet','bestow','fling','recycle','corrosivegas'}:
                self.unsafe = True
            if event in {'-fieldstart','-start','-activate'} and any(to_id(a).removeprefix('move') in {'magicroom','embargo','corrosivegas'} for a in args):
                self.unsafe = True
            if not args or args[0][:2] not in {'p1','p2'}:
                continue
            side = args[0][:2]
            name = args[0].split(': ',1)[-1]
            if event in {'switch','drag','replace'}:
                self.entries[side] = {'name':name,'not_boots':False}
            if event == '-damage' and not self.unsafe and any(a in {'[from] Stealth Rock','[from] Spikes'} for a in args[2:]):
                entry = self.entries.get(side)
                if entry and entry['name'] == name:
                    entry['not_boots'] = True

    def start(self, tracker, request):
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        entry = self.entries.get(foe)
        if not entry or not entry['not_boots'] or not tracker.appearance_confirmed.get(foe,False):
            return
        side = tracker.sides[foe]
        mon = side.pokemon.get(side.active)
        if not mon or mon.name != entry['name'] or mon.transformed:
            return
        if 'magicroom' in tracker.field or 'embargo' in mon.volatiles:
            return
        species = canonical(mon.species)
        self.history.setdefault(species,[{'not_original_item':'heavydutyboots','reason':'public entry-hazard damage before any item change'}])

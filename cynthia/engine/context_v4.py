"""Versioned public lifecycle memory for native root volatile states.

This extends the separately audited adapter; it never changes core Tracker
fields or consumes a hidden simulator frame. Unknown activation histories remain
unknown. Native damage parity is still a separate, failed gate.
"""
import inspect
from poke_engine import Side, State
from cynthia.battle.tracker import to_id
from .mechanics import MechanicsTracker, MechanicsFloor, convert_mechanics
from .bayes_evidence import BayesFloor


class ContextTracker(MechanicsTracker):
    def line(self, line):
        old_active = {sid: side.active for sid, side in self.sides.items()}
        old_ability = {}
        for sid, side in self.sides.items():
            mon = side.pokemon.get(side.active)
            old_ability[sid] = mon.ability if mon else None
        super().line(line)
        if not line.startswith('|'):
            return
        parts = line.split('|')[1:]
        event, args = parts[0], parts[1:]
        if not args or args[0][:2] not in self.sides:
            return
        sid = args[0][:2]
        name = self.aliases.get((sid, args[0].split(': ', 1)[-1]), args[0].split(': ', 1)[-1])
        context = self.public_mechanics.setdefault('native_context', {})
        key = sid + ':' + name
        if event in {'switch', 'drag'}:
            if old_active[sid]:
                context.pop(sid + ':' + old_active[sid], None)
            context[key] = {}
        if event == 'replace' and old_active[sid] != name:
            context.setdefault(key, {}).update(context.pop(sid + ':' + str(old_active[sid]), {}))
        memo = context.setdefault(key, {})
        if event == '-status' and len(args) > 1 and args[1] == 'slp':
            self.public_mechanics['pokemon'].setdefault(key, {})['rest'] = '[from] move: Rest' in args
        if event == '-enditem':
            mon = self.sides[sid].pokemon.get(name)
            suppressed = mon and ('abilitysuppressed' in mon.volatiles or 'gastroacid' in mon.volatiles)
            gas = any(side.pokemon.get(side.active) and side.pokemon[side.active].ability == 'neutralizinggas' for side in self.sides.values())
            if not suppressed and not gas:
                memo['item_lost_this_entry'] = True
        if event == 'faint':
            memo.clear()
        if event == '-mustrecharge':
            memo['mustrecharge'] = True
        if event == 'move' and '[from]' not in line:
            memo['truant'] = True
            memo['acted_turn'] = self.turn
        if event == 'cant' and len(args) > 1:
            reason = to_id(args[1])
            if reason in {'abilitytruant', 'truant', 'recharge'}:
                memo['truant'] = False
                if reason == 'recharge':
                    memo['mustrecharge'] = False
            elif reason not in {'slp', 'frz'}:
                # Truant runs before flinch/paralysis/attract, after sleep/freeze.
                memo['truant'] = True
        if event == '-activate' and len(args) > 1 and to_id(args[1]) == 'confusion':
            memo['truant'] = True
        if event in {'-endability', '-transform'} or (event == '-start' and len(args) > 1 and to_id(args[1]) in {'gastroacid', 'abilitysuppressed'}):
            memo.pop('item_lost_this_entry', None)
            memo.pop('truant', None)
        if event == '-ability' and len(args) > 1:
            ability = to_id(args[1])
            if ability != old_ability[sid]:
                memo.pop('item_lost_this_entry', None)
                memo.pop('truant', None)
                if ability == 'truant' and memo.get('acted_turn') == self.turn:
                    memo['truant'] = True
            if ability == 'neutralizinggas':
                for side_id, side in self.sides.items():
                    active_memo = context.get(side_id + ':' + str(side.active), {})
                    active_memo.pop('item_lost_this_entry', None)
                    active_memo.pop('truant', None)


def correct_context(world, tracker):
    foe = 'p2' if tracker.own == 'p1' else 'p1'
    context = getattr(tracker, 'public_mechanics', {}).get('native_context', {})
    gas = any(side['pokemon'][side['active_index']].get('ability') == 'neutralizinggas' for side in world.frame['sides'])
    for sid, side in zip((tracker.own, foe), world.frame['sides']):
        active = side['pokemon'][side['active_index']]
        memo = context.get(sid + ':' + str(active.get('name')), {})
        volatiles = active.setdefault('volatiles', {})
        suppressed = gas or 'abilitysuppressed' in volatiles or 'gastroacid' in volatiles
        ability = active.get('ability')
        if ability == 'unburden' and memo.get('item_lost_this_entry') and not active.get('item') and not suppressed:
            volatiles['unburden'] = {'public_lifecycle': True}
        flags = set()
        if ability == 'truant' and memo.get('truant') and not suppressed:
            flags.add('truant')
        if memo.get('mustrecharge'):
            flags.add('mustrecharge')
        side['native_context_volatiles'] = sorted(flags)
    return world


def convert_context(frame):
    state = convert_mechanics(frame)
    sides = []
    for base, raw in zip((state.side_one, state.side_two), frame['sides']):
        values = {key: getattr(base, key) for key in inspect.signature(Side).parameters}
        values['volatile_statuses'] = set(base.volatile_statuses) | set(raw.get('native_context_volatiles', []))
        sides.append(Side(**values))
    values = {key: getattr(state, key) for key in inspect.signature(State).parameters}
    values.update(side_one=sides[0], side_two=sides[1])
    return State(**values)


class ContextMixin:
    def build_world(self, tracker, request, seed):
        return correct_context(super().build_world(tracker, request, seed), tracker)

    def convert_world(self, world):
        return convert_context(world.frame)


class ContextFloor(ContextMixin, MechanicsFloor):
    pass


class ContextBayesFloor(ContextMixin, BayesFloor):
    pass

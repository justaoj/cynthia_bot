"""Public Choice-item root locking, kept separate from frozen V4 trials.

The native API does not derive a Choice lock from last_used_move alone. For an
opponent hypothesized to hold a Choice item, disable other moves only when the
public entry history supports a single unsuppressed selected move since the
last item change. Unknown/ambiguous histories stay explicitly unsupported.
"""
from cynthia.battle.tracker import to_id
from .context_v4 import ContextTracker,ContextFloor,ContextBayesFloor

CHOICE_ITEMS={'choiceband','choicespecs','choicescarf'}


class ChoiceTracker(ContextTracker):
    def line(self,line):
        super().line(line)
        if not line.startswith('|'):return
        parts=line.split('|')[1:];event,args=parts[0],parts[1:]
        if not args or args[0][:2] not in self.sides:return
        sid=args[0][:2];name=self.aliases.get((sid,args[0].split(': ',1)[-1]),args[0].split(': ',1)[-1])
        memo=self.public_mechanics.setdefault('native_context',{}).setdefault(sid+':'+name,{})
        if event in {'-item','-enditem'}:
            memo.pop('choice_move',None);memo.pop('choice_ambiguous',None)
        if event=='move' and len(args)>1 and '[from]' not in line:
            mon=self.sides[sid].pokemon.get(name)
            if not mon or mon.ability=='klutz' or 'embargo' in mon.volatiles or 'magicroom' in self.field:return
            move=to_id(args[1])
            if move=='struggle':return
            if memo.get('choice_move',move)!=move:memo['choice_ambiguous']=True
            memo.setdefault('choice_move',move)


def correct_choice(world,tracker):
    foe='p2' if tracker.own=='p1' else 'p1';side=world.frame['sides'][1]
    mon=side['pokemon'][side['active_index']]
    source=tracker.sides[foe].pokemon.get(mon.get('name'))
    memo=getattr(tracker,'public_mechanics',{}).get('native_context',{}).get(foe+':'+str(mon.get('name')), {})
    move=memo.get('choice_move')
    if not source or source.transformed or source.temporary_ability or mon.get('ability')=='klutz':return world
    if mon.get('item') not in CHOICE_ITEMS or 'magicroom' in tracker.field or 'embargo' in mon.get('volatiles',{}):return world
    if not move or memo.get('choice_ambiguous') or move not in {m['id'] for m in mon['moves']}:return world
    for entry in mon['moves']:
        if entry['id']!=move:entry['disabled']=True
    mon['choice_lock_projected']={'move':move,'source':'public single-move history since item event'}
    return world


class ChoiceMixin:
    def build_world(self,tracker,request,seed):
        return correct_choice(super().build_world(tracker,request,seed),tracker)


class ChoiceFloor(ChoiceMixin,ContextFloor):pass
class ChoiceBayesFloor(ChoiceMixin,ContextBayesFloor):pass

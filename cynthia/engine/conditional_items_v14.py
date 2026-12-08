"""Conditional current-item history, used only in sampled no-Illusion teams.

This is a hypothesis, not a public identity proof. The ordinary tracker and
its conservative identity state remain unchanged. Copied abilities/Transform
and public Illusion refutations disable the additional projection.
"""
import copy
from cynthia.battle.tracker import Tracker,to_id
from .tera_return_v11 import TeraReturnTracker,TeraReturnFloor,correct_public_tera
from .identity_history_v7 import inference_view
from .context_v4 import ContextBayesFloor,correct_context
from .choice_context_v5 import correct_choice
from .bench_recovery_v9 import correct_bench_recovery
from .original_item_evidence import species_key
from .worlds import canonical

ABILITY_CHANGES={'skillswap','roleplay','entrainment','worryseed','simplebeam','doodle','transform'}


def family(species):
    key=canonical(species)
    return 'greninja' if key=='greninjabond' else key


class ConditionalItemTracker(TeraReturnTracker):
    def __init__(self,side):
        super().__init__(side);self.no_illusion=Tracker(side);self.conditional_items_disabled=False;self.conditional_items_reason='';self.item_versions={};self.item_serial=0

    def update_request(self,request):
        super().update_request(request)
        if hasattr(self,'no_illusion'):self.no_illusion.update_request(request)

    def line(self,line):
        super().line(line)
        parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
        if event=='start':
            self.no_illusion=Tracker(self.own);self.conditional_items_disabled=False;self.conditional_items_reason='';self.item_versions={};self.item_serial=0
        foe='p2' if self.own=='p1' else 'p1';before={name:mon.item for name,mon in self.no_illusion.sides[foe].pokemon.items()}
        if not line.startswith('|request|'):self.no_illusion.line(line)
        if event in {'switch','drag'} and args and args[0][:2]==foe:self.no_illusion.appearance_confirmed[foe]=True
        unsupported=(event=='-transform' or (event=='replace' and args and args[0][:2]==foe)
                     or (event=='-ability' and any(a.startswith('[from]') for a in args[2:]))
                     or (event=='move' and len(args)>1 and to_id(args[1]) in ABILITY_CHANGES))
        if unsupported:self.conditional_items_disabled=True;self.conditional_items_reason='Public identity or ability modification outside the no-Illusion history hypothesis'
        for name,mon in self.no_illusion.sides[foe].pokemon.items():
            if mon.item is not None and mon.item!=before.get(name):self.item_serial+=1;self.item_versions[name]=self.item_serial

    def conditional_items(self):
        foe='p2' if self.own=='p1' else 'p1'
        return {name:{'species':species_key(mon),'item':mon.item,'version':self.item_versions.get(name,0),'unsupported_body':mon.transformed or mon.temporary_ability} for name,mon in self.no_illusion.sides[foe].pokemon.items()}

    def snapshot(self):
        result=super().snapshot();memo=result['public_mechanics'];memo['conditional_current_items']=copy.deepcopy(self.conditional_items());memo['conditional_items_disabled']=self.conditional_items_disabled;memo['conditional_items_reason']=self.conditional_items_reason
        return result


def project_current_items(world,tracker):
    team=world.sampled_sets
    if not team or len(team)!=6 or any(to_id(c.get('ability',''))=='illusion' for c in team):return world
    memo=getattr(tracker,'public_mechanics',{})
    if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)):return world
    facts=tracker.conditional_items() if hasattr(tracker,'conditional_items') else memo.get('conditional_current_items',{})
    for mon in world.frame['sides'][1]['pokemon']:
        fact=facts.get(mon.get('name'))
        if not fact or fact['item'] is None or fact['unsupported_body'] or family(fact['species'])!=family(mon['id']):continue
        previous=mon.get('item');mon['item']=fact['item']
        mon['conditional_item_projection']={'previous':previous,'current':fact['item'],'version':fact['version'],'changed':previous!=fact['item'],'hypothesis':'Sampled opposing team has no Illusion ability; no public ability/identity refutation'}
    return world


def finish_conditional_world(world,tracker,view):
    project_current_items(world,tracker)
    for side in world.frame['sides']:
        raw=side['pokemon'][side['active_index']].get('volatiles',{})
        if raw.get('unburden',{}).get('public_lifecycle'):raw.pop('unburden')
    world=correct_choice(correct_context(world,view),view)
    return correct_public_tera(correct_bench_recovery(world,tracker),tracker)


class ConditionalItemFloor(TeraReturnFloor):
    def build_world(self,tracker,request,seed):
        active=getattr(self,'_identity_cache_active',False);view=getattr(self,'_identity_view_cache',None) if active else None
        if view is None:
            view=inference_view(tracker)
            if active:self._identity_view_cache=view
        # Apply current items before Choice restrictions, avoiding a ghost lock.
        world=ContextBayesFloor.build_world(self,view,request,seed)
        return finish_conditional_world(world,tracker,view)

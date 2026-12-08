"""Retained original items conditional on a sampled no-Illusion opposing team.

Current items remain separate. Any public item receipt stops new origin facts;
previous facts survive receipts. Truth labels are never accepted here.
"""
import copy
import random
from cynthia.battle.tracker import to_id
from cynthia.beliefs.evidence import original_set_evidence
from .conditional_items_v14 import ConditionalItemTracker,ConditionalItemFloor,finish_conditional_world,family
from .identity_history_v7 import inference_view
from .context_v4 import ContextBayesFloor
from .mechanics import prepare_tracker,build_world
from .original_item_evidence import species_key,item_likelihood
from .speed_evidence import constraint_likelihood
from .worlds import priors,canonical,effective_mon


class ConditionalOriginTracker(ConditionalItemTracker):
    def __init__(self,side):
        super().__init__(side);self.origin_receipt_seen=False;self.conditional_origins={}

    def line(self,line):
        super().line(line)
        parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
        if event=='start':self.origin_receipt_seen=False;self.conditional_origins={}
        if event=='-item':self.origin_receipt_seen=True
        foe='p2' if self.own=='p1' else 'p1'
        if event!='-enditem' or len(args)<2 or args[0][:2]!=foe or self.origin_receipt_seen or self.conditional_items_disabled:return
        name=self.no_illusion.aliases.get((foe,args[0].split(': ',1)[-1]),args[0].split(': ',1)[-1]);mon=self.no_illusion.sides[foe].pokemon.get(name)
        if not mon or mon.transformed or mon.temporary_ability:return
        fact={'name':name,'species':species_key(mon),'item':to_id(args[1]),'turn':self.turn,'hypothesis':'Sampled opposing team has no Illusion; no preceding public item receipt'}
        previous=self.conditional_origins.get(name)
        if previous and previous['item']!=fact['item']:
            self.conditional_items_disabled=True;self.conditional_items_reason='Conflicting conditional original-item facts';return
        self.conditional_origins.setdefault(name,fact)

    def snapshot(self):
        result=super().snapshot();result['public_mechanics']['conditional_original_items']=copy.deepcopy(self.conditional_origins)
        return result


def origin_facts(tracker,team):
    memo=getattr(tracker,'public_mechanics',{})
    if len(team or [])!=6 or any(to_id(c.get('ability',''))=='illusion' for c in team):return {}
    if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)):return {}
    return getattr(tracker,'conditional_origins',memo.get('conditional_original_items',{}))


def origin_entries(key,evidence,speed,items,fact):
    """The same baseline evidence/factors, then one conditional original item."""
    base=priors().posterior(key,evidence)
    weighted=[(c,w*item_likelihood(c,items)*constraint_likelihood(c,speed)) for c,w in base]
    weighted=[(c,w) for c,w in weighted if w>0]
    selected=[(c,w) for c,w in weighted if c['item']==fact['item']]
    total=sum(w for c,w in selected)
    return weighted,[(c,w/total) for c,w in selected] if total else []


class ConditionalOriginFloor(ConditionalItemFloor):
    def build_world(self,tracker,request,seed):
        active=getattr(self,'_identity_cache_active',False);view=getattr(self,'_identity_view_cache',None) if active else None
        if view is None:
            view=inference_view(tracker)
            if active:self._identity_view_cache=view
        world=ContextBayesFloor.build_world(self,view,request,seed);facts=origin_facts(tracker,world.sampled_sets)
        if not facts:return finish_conditional_world(world,tracker,view)
        prepared,_=prepare_tracker(view,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];team=copy.deepcopy(world.sampled_sets);changed=False;rng=random.Random(seed^0xC15A)
        for index,candidate in enumerate(team):
            key=canonical(candidate['species']);match=next(((name,fact) for name,fact in facts.items() if family(fact['species'])==family(key) and name in side.pokemon),None)
            if not match:continue
            name,fact=match;mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
            if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            base,entries=origin_entries(key,original_set_evidence(conditional,foe,name),self.speed_memory.history.get(key,[]),self.item_memory.history.get(key,[]),fact)
            if not entries:raise ValueError('Conditional original item has no supported set for '+key)
            if len(base)==len(entries):continue
            team[index]=rng.choices([c for c,w in entries],weights=[w for c,w in entries],k=1)[0];changed=True
        if changed:world=build_world(view,request,seed,team)
        world.conditional_original_item_resampled=changed
        return finish_conditional_world(world,tracker,view)

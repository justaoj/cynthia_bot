"""Compose independently audited public speed and original-item evidence."""
import copy
from .mechanics import MechanicsFloor,prepare_tracker,build_world
from .worlds import priors,canonical,effective_mon
from .speed_evidence import SpeedMemory,constraint_likelihood
from .original_item_evidence import OriginalItemMemory,item_likelihood,species_key
from cynthia.beliefs.evidence import original_set_evidence


class BayesFloor(MechanicsFloor):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.speed_memory=SpeedMemory();self.item_memory=OriginalItemMemory()

    def reset_episode(self):self.speed_memory=SpeedMemory();self.item_memory.reset();self.turn_moves=[]

    def observe_public(self,text,own_side=None):
        super().observe_public(text,own_side);self.speed_memory.feed(text);self.item_memory.feed(text)

    def choose(self,tracker,request):
        self.speed_memory.start(tracker,request);self.item_memory.start(tracker,request)
        action=super().choose(tracker,request)
        self.last_diagnostics.update(speed_observations=sum(map(len,self.speed_memory.history.values())),original_item_facts=sum(map(len,self.item_memory.history.values())))
        return action

    def build_world(self,tracker,request,seed):
        world=build_world(tracker,request,seed)
        if not self.speed_memory.history and not self.item_memory.history:return world
        prepared,_=prepare_tracker(tracker,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];profiles={species_key(effective_mon(side,name)):name for name in side.pokemon}
        team=copy.deepcopy(world.sampled_sets);changed=False
        for index,candidate in enumerate(team):
            key=canonical(candidate['species']);speed=self.speed_memory.history.get(key,[]);items=self.item_memory.history.get(key,[])
            if not (speed or items) or key not in profiles:continue
            name=profiles[key];mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
            if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            entries=priors().posterior(key,original_set_evidence(conditional,foe,name))
            factors=[item_likelihood(c,items)*constraint_likelihood(c,speed) for c,w in entries]
            if not factors or max(factors)<=0:raise ValueError('Public original-item/speed evidence has no supported set for '+key)
            if max(factors)==min(factors):continue
            team[index]=self.rng.choices([c for c,w in entries],weights=[w*f for (c,w),f in zip(entries,factors)],k=1)[0];changed=True
        return build_world(tracker,request,seed,team) if changed else world

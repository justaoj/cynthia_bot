"""Retain verified original held items after public consumption/removal.

The current item remains empty. Receipt/reveal events conservatively stop new
origin deductions; previously verified original facts remain valid. Identity
must be protocol-confirmed or proved by a public Protosynthesis/Quark Drive
activation. No hidden simulator labels are accepted here.
"""
import copy
from cynthia.battle.tracker import to_id
from cynthia.beliefs.evidence import original_set_evidence
from .mechanics import MechanicsFloor,prepare_tracker,build_world
from .worlds import canonical,priors,effective_mon


def species_key(mon):
    species=mon.original_species if mon.transformed and mon.original_species else mon.species
    if to_id(species)=='greninja' and 'battlebond' in (mon.ability,mon.base_ability):return 'greninjabond'
    return canonical(species)


def item_likelihood(candidate,observations):
    return float(all(candidate['item']==obs['item'] for obs in observations))


class OriginalItemMemory:
    def __init__(self):self.reset()

    def reset(self):self.receipt_seen=False;self.proofs={};self.history={}

    def feed(self,text):
        for line in text.splitlines():
            parts=line.split('|')[1:]
            if not parts:continue
            event=parts[0];a=parts[1:]
            if event=='start':self.reset()
            elif event=='-item':self.receipt_seen=True
            elif event in {'switch','drag'} and a:self.proofs[a[0][:2]]=set()
            elif event=='-start' and len(a)>1 and to_id(a[1]) in {ability+stat for ability in ('protosynthesis','quarkdrive') for stat in ('','atk','def','spa','spd','spe')}:
                self.proofs.setdefault(a[0][:2],set()).add(a[0].split(': ',1)[-1])

    def start(self,tracker,request):
        if self.receipt_seen:return
        foe='p2' if tracker.own=='p1' else 'p1';side=tracker.sides[foe]
        for name,mon in side.pokemon.items():
            if mon.item!='' or not mon.last_item:continue
            known=(tracker.appearance_confirmed.get(foe,False) or name in self.proofs.get(foe,set())) if name==side.active else mon.hp is not None
            if not known:continue
            key=species_key(mon)
            if key not in self.history:self.history[key]=[{'name':name,'species':key,'item':mon.last_item,'identity':'protocol or exclusive public ability activation'}]


class OriginalItemFloor(MechanicsFloor):
    def __init__(self,*args,**kwargs):super().__init__(*args,**kwargs);self.item_memory=OriginalItemMemory()

    def reset_episode(self):self.item_memory.reset();self.turn_moves=[]

    def observe_public(self,text,own_side=None):
        super().observe_public(text,own_side);self.item_memory.feed(text)

    def choose(self,tracker,request):
        self.item_memory.start(tracker,request)
        action=super().choose(tracker,request)
        self.last_diagnostics['original_item_facts']=sum(len(x) for x in self.item_memory.history.values())
        return action

    def build_world(self,tracker,request,seed):
        world=build_world(tracker,request,seed)
        if not self.item_memory.history:return world
        prepared,_=prepare_tracker(tracker,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];names={species_key(effective_mon(side,name)):name for name in side.pokemon}
        team=copy.deepcopy(world.sampled_sets);changed=False
        for index,candidate in enumerate(team):
            key=canonical(candidate['species']);observations=self.item_memory.history.get(key)
            if not observations or key not in names:continue
            name=names[key];mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
            if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            evidence=original_set_evidence(conditional,foe,name);base=priors().posterior(key,evidence)
            filtered=[(c,w) for c,w in base if item_likelihood(c,observations)]
            if not filtered:raise ValueError('Verified original item has no supported set for '+key)
            if len(filtered)==len(base):continue
            team[index]=self.rng.choices([c for c,w in filtered],weights=[w for c,w in filtered],k=1)[0];changed=True
        return build_world(tracker,request,seed,team) if changed else world

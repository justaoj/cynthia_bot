"""Conservative speed evidence from public same-priority attacking moves.

Exclude weather, terrain, boosts, Tailwind, transformed identities, uncertain
identity, conditional priority and within-turn state changes. Bounds are soft
likelihoods until independently calibrated; no confirmed set is eliminated.
"""
import copy
import math
from .mechanics import MechanicsFloor,prepare_tracker,build_world
from .worlds import canonical,priors,effective_mon,stats_for
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.battle.tracker import move_catalog,to_id

UNCERTAIN_ABILITIES={'unburden','quickfeet','slowstart','protosynthesis','quarkdrive','surgesurfer','galeWings'.lower(),'triage','quickdraw','stall'}
SLOW_ITEMS={'ironball','machobrace','powerweight','powerbracer','powerbelt','powerlens','powerband','poweranklet'}
ORDER_ITEMS={'laggingtail','fullincense','quickclaw','custapberry'}


def item_speed(speed,item):
    if item=='choicescarf':return speed*3//2
    if item in SLOW_ITEMS:return speed//2
    if item=='quickpowder':return speed*2
    return speed


def constraint_likelihood(candidate,observations):
    value=1.;base_speed=stats_for(candidate)['spe']
    for obs in observations:
        item=candidate['item'] if obs['foe_item'] is None else obs['foe_item']
        ability=obs['foe_ability'] or candidate['ability']
        if ability in UNCERTAIN_ABILITIES or item in ORDER_ITEMS:continue
        speed=item_speed(base_speed,item);ours=obs['own_speed']
        # Two speed points of slack avoid treating rounding boundaries as proof.
        consistent=(speed>=ours-2 if obs['own_first']==obs['trickroom'] else speed<=ours+2)
        if not consistent:value*=.02
    return value


class SpeedMemory:
    def __init__(self):self.pending=None;self.history={}

    def start(self,tracker,request):
        self.pending=None
        if not request.get('active') or any(request.get('forceSwitch',[])) or tracker.weather or tracker.terrain:return
        foe='p2' if tracker.own=='p1' else 'p1';own_side=tracker.sides[tracker.own];foe_side=tracker.sides[foe]
        own=own_side.pokemon.get(own_side.active);enemy=foe_side.pokemon.get(foe_side.active)
        if not own or not enemy or not tracker.appearance_confirmed.get(foe,False):return
        if canonical(enemy.species)!=to_id(enemy.species):return
        if own.transformed or enemy.transformed or own.boosts.get('spe',0) or enemy.boosts.get('spe',0):return
        if own.status=='par' or enemy.status=='par' or own.ability in UNCERTAIN_ABILITIES or enemy.ability in UNCERTAIN_ABILITIES:return
        if 'tailwind' in own_side.conditions or 'tailwind' in foe_side.conditions or own.item in ORDER_ITEMS:return
        if not own.stats.get('spe'):return
        self.pending={'own':tracker.own,'foe':foe,'name':enemy.name,'species':canonical(enemy.species),'own_speed':item_speed(own.stats['spe'],own.item),'foe_item':enemy.item,'foe_ability':enemy.ability,'trickroom':'trickroom' in tracker.field,'moves':[],'invalid':False}

    def feed(self,text):
        for line in text.splitlines():
            parts=line.split('|')[1:]
            if not parts:continue
            event=parts[0];a=parts[1:];pending=self.pending
            if pending is None:continue
            if event in {'turn','win','tie'}:
                moves=pending['moves']
                if not pending['invalid'] and len(moves)==2 and {s for s,m in moves}=={pending['own'],pending['foe']}:
                    dex=move_catalog();records=[dex.get(move,{}) for _,move in moves]
                    if all(m.get('category') in {'Physical','Special'} for m in records) and records[0].get('priority',0)==records[1].get('priority',0):
                        obs={k:v for k,v in pending.items() if k not in {'moves','invalid','own','foe'}};obs['own_first']=moves[0][0]==pending['own'];self.history.setdefault(pending['species'],[]).append(obs)
                self.pending=None
            elif event=='move' and len(a)>1 and not any(v.startswith('[from]') for v in a[3:]):pending['moves'].append((a[0][:2],to_id(a[1])))
            elif event in {'switch','drag','replace','-transform','-terastallize','detailschange','-formechange','-item','-enditem','-ability','-endability','-activate','-fieldstart','-fieldend','-sidestart','-sideend','-status','-curestatus','-boost','-unboost','-setboost','-swapboost','-clearboost','-clearallboost'}:pending['invalid']=True


class SpeedFloor(MechanicsFloor):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.speed_memory=SpeedMemory()

    def observe_public(self,text,own_side=None):
        super().observe_public(text,own_side);self.speed_memory.feed(text)

    def choose(self,tracker,request):
        self.speed_memory.start(tracker,request)
        action=super().choose(tracker,request)
        self.last_diagnostics['speed_observations']=sum(len(x) for x in self.speed_memory.history.values())
        return action

    def build_world(self,tracker,request,seed):
        world=build_world(tracker,request,seed)
        if not self.speed_memory.history:return world
        prepared,_=prepare_tracker(tracker,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];profiles={canonical(effective_mon(side,name).species):name for name in side.pokemon}
        team=copy.deepcopy(world.sampled_sets);changed=False
        for index,candidate in enumerate(team):
            key=canonical(candidate['species']);observations=self.speed_memory.history.get(key)
            if not observations or key not in profiles:continue
            name=profiles[key];mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
            if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            entries=priors().posterior(key,original_set_evidence(conditional,foe,name))
            if not entries:continue
            weights=[weight*constraint_likelihood(c,observations) for c,weight in entries]
            if sum(weights)>0:
                team[index]=self.rng.choices([c for c,w in entries],weights=weights,k=1)[0];changed=True
        return build_world(tracker,request,seed,team) if changed else world

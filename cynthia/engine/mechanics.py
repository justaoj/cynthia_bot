"""Public-only mechanics memory and versioned native-state corrections.

Hidden simulator state is never accepted. Substitute HP and opponent percentage
HP remain estimates; their uncertainty is explicit in the projected frame.
"""
import copy
import inspect
import random
from types import SimpleNamespace
from poke_engine import Side,State,SideConditions
from cynthia.battle.tracker import Tracker,to_id
from .floor import FloorPolicy
from .worlds import sample_world,effective_mon,canonical,priors
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.beliefs.model import Evidence
from .convert import convert


class MechanicsTracker(Tracker):
    def __init__(self,side):
        super().__init__(side)
        self.public_mechanics={'pokemon':{},'wish':{},'future_sight':{},'protect':{}}

    def line(self,line):
        if not line.startswith('|'):return super().line(line)
        parts=line.split('|')[1:];event=parts[0];a=parts[1:]
        old_active={sid:s.active for sid,s in self.sides.items()}
        super().line(line)
        ctx=self.public_mechanics
        if event=='upkeep':
            for sid,side in self.sides.items():
                active=side.pokemon.get(side.active)
                if active and active.status=='tox' and active.hp!=0:
                    memo=ctx['pokemon'].setdefault(sid+':'+active.name,{})
                    if memo.get('late_toxic_turn')!=self.turn:memo['toxic_ticks']=min(15,memo.get('toxic_ticks',0)+1)
            for field in ('wish','future_sight'):
                ctx[field]={sid:m for sid,m in ctx[field].items() if m['due']>self.turn+1}
        if not a:return
        if event in {'switch','drag','replace','-status','-curestatus','cant','-damage','move','-singleturn'} and a[0][:2] in self.sides:
            sid=a[0][:2];name=self.aliases.get((sid,a[0].split(': ',1)[-1]),a[0].split(': ',1)[-1]);key=sid+':'+name
            mon=self.sides[sid].pokemon.get(name)
            if event=='replace' and old_active[sid]!=name:
                old=ctx['pokemon'].pop(sid+':'+str(old_active[sid]),{})
                ctx['pokemon'].setdefault(key,{}).update(old)
            memo=ctx['pokemon'].setdefault(key,{})
            if event in {'switch','drag'}:
                memo['toxic_ticks']=0
                ctx['protect'].pop(sid,None)
            elif event=='-status':
                memo.update(sleep_actions=0,toxic_ticks=0,rest=a[1]=='slp' and self.last_move.get(sid)=='rest' and memo.get('last_move_turn')==self.turn)
                if a[1]=='tox' and '[from] item: Toxic Orb' in a:memo['late_toxic_turn']=self.turn
            elif event=='-curestatus':memo.update(sleep_actions=0,toxic_ticks=0,rest=False)
            elif event=='cant' and len(a)>1 and a[1]=='slp':memo['sleep_actions']=memo.get('sleep_actions',0)+1
            elif event=='move':
                move=to_id(a[1]);memo['last_move_turn']=self.turn
                if move in {'trick','switcheroo','thief','covet','bestow'}:ctx['transfers_seen']=True
                if move=='wish':ctx['wish'].setdefault(sid,{'due':self.turn+2,'source':name})
                elif move in {'futuresight','doomdesire'}:
                    target=a[2][:2] if len(a)>2 and a[2][:2] in self.sides else ('p2' if sid=='p1' else 'p1')
                    ctx['future_sight'].setdefault(target,{'due':self.turn+3,'source':name,'source_side':sid,'move':move})
            elif event=='-singleturn' and len(a)>1 and to_id(a[1]) in {'protect','detect','spikyshield','banefulbunker','silktrap','burningbulwark'}:
                previous=ctx['protect'].get(sid,{})
                ctx['protect'][sid]={'turn':self.turn,'count':previous.get('count',0)+1 if previous.get('turn')==self.turn-1 else 1}
        if event=='turn':
            for field in ('wish','future_sight'):
                ctx[field]={sid:m for sid,m in ctx[field].items() if m['due']>self.turn}

    def snapshot(self):
        return {**super().snapshot(),'public_mechanics':copy.deepcopy(self.public_mechanics)}


def correct_frame(world,tracker,request):
    frame=world.frame;foe_id='p2' if tracker.own=='p1' else 'p1'
    for side_index,sid in enumerate((tracker.own,foe_id)):
        source=tracker.sides[sid];target=frame['sides'][side_index];active_index=target['active_index']
        for index,mon_frame in enumerate(target['pokemon']):
            name=mon_frame.get('name')
            if name not in source.pokemon:continue
            mon=effective_mon(source,name)
            # The tracker's inactive identity is either confirmed or explicitly
            # conditional history. Both belong to this sampled-world hypothesis.
            if sid==foe_id and (index!=active_index or tracker.appearance_confirmed.get(sid,False) or 'item' in tracker.appearance_reveals.get(sid,set())):
                if mon.item is not None:mon_frame['item']=mon.item
                if mon.ability is not None:mon_frame['ability']=mon.ability
            if sid==foe_id and mon.hp is not None and mon.maxhp and mon.hp>0:
                # Showdown displays ceil(100 * hp / maxhp). Never round that
                # display upward again; choose the midpoint of its integer bin.
                maximum=mon_frame['maxhp'];low=(max(0,mon.hp-1)*maximum)//mon.maxhp+1;high=(mon.hp*maximum)//mon.maxhp
                mon_frame['hp']=maximum if mon.hp==mon.maxhp else max(1,min(maximum,(low+high)//2))
                mon_frame['hp_interval']=[low,min(maximum,high)]
            raw=mon_frame.setdefault('volatiles',{})
            if 'taunt' in raw:raw['taunt']['duration']=min(2,max(1,tracker.turn-raw['taunt'].get('since',tracker.turn)))
            if 'abilitysuppressed' in raw:raw['gastroacid']=copy.deepcopy(raw['abilitysuppressed'])
            if 'substitute' in raw and not raw['substitute'].get('hp'):
                raw['substitute']['hp']=max(1,mon_frame['maxhp']//4)
                mon_frame['substitute_hp_estimated']=True
            if mon_frame['id']=='greninja' and 'battlebond' in (mon_frame.get('ability'),mon_frame.get('base_ability')):mon_frame['id']='greninjabond'
            memo=getattr(tracker,'public_mechanics',{}).get('pokemon',{}).get(sid+':'+name,{})
            if mon_frame.get('status')=='slp':
                count=memo.get('sleep_actions',0)
                if memo.get('rest'):mon_frame['rest_turns']=max(1,3-count)
                else:mon_frame['sleep_turns']=min(3,count)
            if index==active_index:
                target['toxic_count']=memo.get('toxic_ticks',0) if mon_frame.get('status')=='tox' else 0
        own_active=target['pokemon'][active_index]
        ctx=getattr(tracker,'public_mechanics',{})
        wish=ctx.get('wish',{}).get(sid)
        if wish:
            caster=next((m for m in target['pokemon'] if m.get('name')==wish['source']),None)
            if caster:target['wish']=(wish['due']-tracker.turn,caster['maxhp']//2)
        future=ctx.get('future_sight',{}).get(sid)
        if future and future['move']=='futuresight':
            opposing=frame['sides'][1-side_index]
            caster=next((i for i,m in enumerate(opposing['pokemon']) if m.get('name')==future['source']),None)
            if caster is not None:target['future_sight']=(future['due']-tracker.turn,str(caster))
        protect=ctx.get('protect',{}).get(sid,{})
        if protect.get('turn')==tracker.turn-1:target['protect_count']=protect['count']
    # Transform copies the target's current non-HP stats, typing and ability.
    # Own private requests retain the original species' stats/base ability.
    for side_index,sid in enumerate((tracker.own,foe_id)):
        target=frame['sides'][side_index];opposing=frame['sides'][1-side_index]
        for projected in target['pokemon']:
            mon=tracker.sides[sid].pokemon.get(projected.get('name'))
            if not mon or not mon.transformed:continue
            copied=next((p for p in opposing['pokemon'] if p['id']==to_id(mon.species)),None)
            if copied:
                projected['stats']=dict(copied['stats']);projected['types']=list(copied['types']);projected['base_types']=list(copied['types'])
                projected['ability']=copied['ability'];projected['weightkg']=copied['weightkg']
                projected['transformed_stats_sampled']=sid==tracker.own
    own,foe=frame['sides']
    if own.get('force_switch') and foe.get('force_switch') and foe['pokemon'][foe['active_index']]['hp']==0:
        own['slow_uturn_move']=False
    return world


_SIDE_FIELDS=tuple(inspect.signature(Side).parameters)
_CONDITION_FIELDS=tuple(inspect.signature(SideConditions).parameters)
_STATE_FIELDS=tuple(inspect.signature(State).parameters)


def convert_mechanics(frame):
    state=convert(frame);sides=[]
    for base,raw in zip((state.side_one,state.side_two),frame['sides']):
        values={k:getattr(base,k) for k in _SIDE_FIELDS}
        conditions={k:getattr(base.side_conditions,k) for k in _CONDITION_FIELDS}
        conditions['toxic_count']=raw.get('toxic_count',0)
        conditions['protect']=raw.get('protect_count',conditions['protect'])
        values['side_conditions']=SideConditions(**conditions)
        for key in ('wish','future_sight'):
            if key in raw:values[key]=tuple(raw[key])
        sides.append(Side(**values))
    values={k:getattr(state,k) for k in _STATE_FIELDS};values.update(side_one=sides[0],side_two=sides[1])
    return State(**values)


def prepare_tracker(tracker,seed):
    """Choose a feasible identity branch for conditional inactive appearances.

    Impossible observations are removed only from their rejected identity
    hypothesis and attached to a supported Illusion candidate. Confirmed public
    observations are never relaxed.
    """
    foe_id='p2' if tracker.own=='p1' else 'p1';source=tracker.sides[foe_id]
    prepared=copy.copy(tracker);prepared.sides=dict(tracker.sides);side=copy.copy(source)
    side.pokemon={name:copy.copy(mon) for name,mon in source.pokemon.items()}
    side.identity_history=copy.deepcopy(source.identity_history);prepared.sides[foe_id]=side
    for mon in side.pokemon.values():
        if to_id(mon.species)=='greninja' and 'battlebond' in (mon.ability,mon.base_ability):mon.species='Greninja-Bond'
    for history in side.identity_history:
        mon=history['observations']
        if to_id(mon['species'])=='greninja' and 'battlebond' in (mon.get('ability'),mon.get('base_ability')):mon['species']='Greninja-Bond'
    if getattr(tracker,'public_mechanics',{}).get('transfers_seen'):
        for mon in side.pokemon.values():mon.item=None
        for history in side.identity_history:history['observations']['item']=None
    b=priors();rng=random.Random(seed);resolved=[]
    for name in list(side.pokemon):
        if name==side.active or side.pokemon[name].hp is not None:continue
        mon=effective_mon(side,name);key=canonical(mon.original_species if mon.transformed and mon.original_species else mon.species)
        conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe_id]=branch
        evidence=original_set_evidence(conditional,foe_id,name)
        if b.posterior(key,evidence):continue
        possible=[species for species in ('zoroark','zoroarkhisui') if b.posterior(species,evidence)]
        if not possible:continue  # Keep unsupported evidence explicit; caller records failure.
        species=rng.choices(possible,weights=[b.data['species'][k]['count'] for k in possible],k=1)[0]
        existing=next((n for n,m in side.pokemon.items() if canonical(m.species)==species),None)
        if existing:
            current=side.pokemon[existing]
            if current.hp==0:continue
            merged={**current.moves,**mon.moves}
            if not b.posterior(species,Evidence(moves=set(merged)-{'struggle'})):continue
            current.moves=merged
        else:
            inferred=copy.copy(mon);inferred.name='inferred:'+species;inferred.species=species;inferred.original_species='';inferred.ability='illusion';inferred.base_ability='illusion';inferred.temporary_ability=False
            side.pokemon[inferred.name]=inferred
        side.identity_history=[h for h in side.identity_history if h['apparent_name']!=name]
        resolved.append({'apparent':name,'identity':species,'reason':'conditional appearance has zero support for displayed species'})
    return prepared,resolved


def build_world(tracker,request,seed,opponent_team=None):
    prepared,resolved=prepare_tracker(tracker,seed)
    world=sample_world(prepared,request,seed,opponent_team)
    world.identity_resolutions=resolved
    return correct_frame(world,tracker,request)


class MechanicsFloor(FloorPolicy):
    def build_world(self,tracker,request,seed):
        return build_world(tracker,request,seed)

    def convert_world(self,world):return convert_mechanics(world.frame)

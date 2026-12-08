"""Soft public damage likelihoods in a deliberately narrow stable context.

Accept a confirmed opponent's first, noncritical single hit against our exact
private HP. Switches, field changes, boosts, statuses, variable-power moves and
censored KOs are unsupported. Native rounding is tolerated; no set is removed.
This prototype is uncalibrated and never selected by an active policy.
"""
import copy,math
from poke_engine import calculate_damage
from cynthia.battle.tracker import to_id,condition,move_catalog
from .worlds import sample_world,stats_for,priors,canonical
from .context_v4 import convert_context

HAZARDS={'spikes','toxicspikes','stealthrock','stickyweb'}
VARIABLE={'ragefist','lastrespects','foulplay','bodypress','storedpower','powertrip','acrobatics','eruption','waterspout','dragonenergy','electroball','gyroball','grassknot','lowkick','heavyslam','heatcrash','flail','reversal','facade','hex','venoshock','retaliate','avalanche','revenge','payback','pursuit','assurance','fishiousrend','boltbeak','expandingforce','risingvoltage','terrainpulse','weatherball','naturalgift','present','magnitude','knockoff','brine','hardpress','crushgrip','wringout','stompingtantrum','lashout','temperflare'}
UNSUPPORTED_ABILITIES={'supremeoverlord','parentalbond','disguise','iceface','stancechange','schooling','powerconstruct','zenmode','battlebond','hunger_switch','hungerswitch'}
CHANGES={'switch','drag','replace','-transform','-terastallize','detailschange','-formechange','-item','-enditem','-ability','-endability','-activate','-fieldstart','-fieldend','-sidestart','-sideend','-weather','-status','-curestatus','-boost','-unboost','-setboost','-swapboost','-clearboost','-clearallboost','-start','-end','-heal'}


def candidate_key(candidate):
    return '|'.join([candidate['species'],candidate['item'],candidate['ability'],','.join(sorted(candidate['moves'])),to_id(candidate['tera_type'])])


def predicted_max(candidate,pending,move):
    frame=copy.deepcopy(pending['frame']);foe=frame['sides'][1];mon=foe['pokemon'][foe['active_index']]
    values=stats_for(candidate);maximum=values['hp'];mon.update(stats={k:v for k,v in values.items() if k!='hp'},maxhp=maximum,hp=max(1,math.ceil(pending['foe_fraction']*maximum)),ability=pending['foe_ability'] or candidate['ability'],base_ability=candidate['ability'],item=candidate['item'] if pending['foe_item'] is None else pending['foe_item'],level=candidate['level'],nature=candidate.get('nature','Serious'),evs=candidate.get('evs',{}))
    # calculate_damage exposes normal and critical maxima, not random rolls.
    _,damage=calculate_damage(convert_context(frame),'splash',move,False)
    return damage[0] if damage else None


def damage_likelihood(candidate,observations):
    value=1.;key=candidate_key(candidate)
    for obs in observations:value*=obs['factors'].get(key,1.)
    return value


class DamageMemory:
    def __init__(self):self.pending=None;self.history={}

    def start(self,tracker,request):
        self.pending=None
        if not request.get('active') or any(request.get('forceSwitch',[])) or tracker.weather or tracker.terrain or tracker.field:return
        if getattr(tracker,'public_mechanics',{}).get('transfers_seen'):return
        foe='p2' if tracker.own=='p1' else 'p1';ours=tracker.sides[tracker.own];enemy=tracker.sides[foe]
        own=ours.pokemon.get(ours.active);mon=enemy.pokemon.get(enemy.active)
        if not own or not mon or not tracker.appearance_confirmed.get(foe,False):return
        if canonical(mon.species)!=to_id(mon.species):return
        if any(set(s.conditions)-HAZARDS for s in (ours,enemy)):return
        if any(p.transformed or p.temporary_ability or p.status or p.tera or p.volatiles or any(p.boosts.values()) or p.ability in UNSUPPORTED_ABILITIES for p in (own,mon)):return
        if not own.exact_hp or not own.stats or not own.hp or not mon.hp or not mon.maxhp:return
        try:world=sample_world(tracker,request,0)
        except ValueError:return
        self.pending={'own':tracker.own,'foe':foe,'name':mon.name,'species':canonical(mon.species),'turn':tracker.turn,'own_hp':own.hp,'frame':world.frame,'foe_ability':mon.ability,'foe_item':mon.item,'foe_fraction':mon.hp/mon.maxhp,'move':None,'damage':None,'invalid':False}

    def _finish(self):
        pending=self.pending;self.pending=None
        if not pending or pending['invalid'] or pending['damage'] is None:return
        factors={};predictions={}
        for candidate in priors().data['species'][pending['species']]['sets']:
            key=candidate_key(candidate)
            try:maximum=predicted_max(candidate,pending,pending['move'])
            except (ValueError,TypeError,IndexError):maximum=None
            if not maximum or maximum<1:continue
            # Two HP of slack for the documented native rounding gap. Soft only.
            consistent=math.floor(.85*maximum)-2<=pending['damage']<=maximum+2
            factors[key]=1. if consistent else .02;predictions[key]=maximum
        if not factors or min(factors.values())==max(factors.values()):return
        self.history.setdefault(pending['species'],[]).append({'name':pending['name'],'turn':pending['turn'],'move':pending['move'],'damage':pending['damage'],'factors':factors,'predicted_normal_maxima':predictions,'scope':'Stable-context first single noncritical hit; exact own HP; soft native damage interval'})

    def feed(self,text):
        for line in text.splitlines():
            parts=line.split('|')[1:] if line.startswith('|') else []
            if not parts or self.pending is None:continue
            event,args=parts[0],parts[1:];p=self.pending
            if event in {'turn','win','tie'}:self._finish();continue
            if event=='move':
                if p['move'] is not None:self._finish();continue
                if len(args)<3 or args[0][:2]!=p['foe'] or args[2][:2]!=p['own'] or '[from]' in line:self.pending=None;continue
                move=to_id(args[1]);entry=move_catalog().get(move,{})
                if move in VARIABLE or entry.get('category') not in {'Physical','Special'} or not entry.get('basePower') or entry.get('multihit'):self.pending=None;continue
                p['move']=move
            elif event in {'-crit','-hitcount'}:p['invalid']=True
            elif event=='-damage' and args and args[0][:2]==p['own']:
                if p['damage'] is not None or not p['move'] or '[from]' in line:p['invalid']=True;continue
                hp,maximum,status=condition(args[1])
                if hp<=1 or status or '/' not in args[1]:p['invalid']=True;continue
                p['damage']=p['own_hp']-hp
                if p['damage']<=0:p['invalid']=True
            elif event in CHANGES and p['damage'] is None:p['invalid']=True

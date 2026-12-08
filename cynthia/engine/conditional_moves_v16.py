"""Retain original moves/PP only inside sampled no-Illusion team hypotheses.

Only move identities and public PP cross this boundary. Other current-state
fields keep the independently audited parent projection. Copied/modified moves,
PP resets and identity/ability refutations disable this extra history.
"""
import copy
import random
from .conditional_origins_v15 import ConditionalOriginTracker,ConditionalOriginFloor,origin_facts
from .conditional_items_v14 import family,finish_conditional_world
from .identity_history_v7 import inference_view
from .original_item_evidence import species_key,item_likelihood
from .speed_evidence import constraint_likelihood
from .worlds import priors,canonical,effective_mon
from .mechanics import prepare_tracker,build_world
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.battle.tracker import to_id


class ConditionalMovesTracker(ConditionalOriginTracker):
    def conditional_moves(self):
        foe='p2' if self.own=='p1' else 'p1'
        return {name:{'species':species_key(mon),'moves':{m:{'pp':e.get('pp')} for m,e in mon.moves.items() if m!='struggle'},'unsupported_body':mon.transformed or mon.temporary_ability} for name,mon in self.no_illusion.sides[foe].pokemon.items()}

    def snapshot(self):
        result=super().snapshot();result['public_mechanics']['conditional_move_history']=copy.deepcopy(self.conditional_moves())
        return result


def move_facts(tracker,team):
    memo=getattr(tracker,'public_mechanics',{})
    if len(team or [])!=6 or any(to_id(c.get('ability',''))=='illusion' for c in team):return {}
    if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)) or getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)):return {}
    return tracker.conditional_moves() if hasattr(tracker,'conditional_moves') else memo.get('conditional_move_history',{})


def move_entries(key,evidence,fact,speed,items,origin=None):
    def weighted(e):
        return [(c,w*item_likelihood(c,items)*constraint_likelihood(c,speed)) for c,w in priors().posterior(key,e) if (not origin or c['item']==origin['item']) and item_likelihood(c,items)*constraint_likelihood(c,speed)>0]
    before=weighted(evidence);extra=copy.deepcopy(evidence);extra.moves|=set(fact['moves']);after=weighted(extra);total=sum(w for c,w in after)
    return before,[(c,w/total) for c,w in after] if total else []


def project_move_pp(world,tracker):
    facts=move_facts(tracker,world.sampled_sets)
    for mon in world.frame['sides'][1]['pokemon']:
        fact=facts.get(mon.get('name'))
        if not fact or fact['unsupported_body'] or family(fact['species'])!=family(mon['id']):continue
        moves={m['id']:m for m in mon['moves']}
        if not set(fact['moves']).issubset(moves):raise ValueError('Conditional move history is inconsistent with sampled original role: '+mon['id'])
        corrections=[]
        for move,entry in fact['moves'].items():
            if entry['pp'] is None:continue
            before=moves[move]['pp'];moves[move]['pp']=entry['pp']
            if before!=entry['pp']:corrections.append({'move':move,'before':before,'after':entry['pp']})
        if corrections:mon['conditional_pp_projection']=corrections
    return world


class ConditionalMovesFloor(ConditionalOriginFloor):
    def build_world(self,tracker,request,seed):
        world=super().build_world(tracker,request,seed);facts=move_facts(tracker,world.sampled_sets)
        if not facts:return world
        view=getattr(self,'_identity_view_cache',None) or inference_view(tracker);prepared,_=prepare_tracker(view,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];team=copy.deepcopy(world.sampled_sets);origins=origin_facts(tracker,team);rng=random.Random(seed^0xC16A);changed=False
        for index,candidate in enumerate(team):
            key=canonical(candidate['species']);match=next(((name,f) for name,f in facts.items() if not f['unsupported_body'] and f['moves'] and family(f['species'])==family(key) and name in side.pokemon),None)
            if not match:continue
            name,fact=match;mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
            if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            before,entries=move_entries(key,original_set_evidence(conditional,foe,name),fact,self.speed_memory.history.get(key,[]),self.item_memory.history.get(key,[]),origins.get(name))
            if not entries:raise ValueError('Conditional original moves have no supported role for '+key)
            if len(before)==len(entries):continue
            team[index]=rng.choices([c for c,w in entries],weights=[w for c,w in entries],k=1)[0];changed=True
        if changed:world=finish_conditional_world(build_world(view,request,seed,team),tracker,view)
        return project_move_pp(world,tracker)

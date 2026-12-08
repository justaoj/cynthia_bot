"""Original network assistance to the corrected, unchanged native search.

No Python rollout search is used. Native payoff matrices retain their native
scale; nonfinite/pruned cells are never interpreted as zero or imputed.
"""
import collections
import copy
import math
import time
from types import SimpleNamespace
import numpy as np
import torch
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker, to_id
from cynthia.engine.floor import project_option
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.engine.time_manager import TimeManager
from cynthia.engine.expectimax import iterative_deepening_expectiminimax
from cynthia.learn.inference import NeuralPolicy
from cynthia.search.view import native_view, public_knowledge


def probabilities(neural, tracker, request):
    actions = legal_actions(request)
    if not actions:
        raise ValueError('No legal network actions')
    state,candidates,mask = neural.encode(tracker,request,actions,neural.dex)
    active=(request.get('active') or [{}])[0] or {}
    if active.get('maybeTrapped') and not any(request.get('forceSwitch',[])):
        for i,action in enumerate(actions):
            if action.command.startswith('switch '): mask[i]=False
        if not mask.any(): mask[:len(actions)]=True
    with torch.inference_mode():
        logits,value=neural.model(torch.from_numpy(state)[None],torch.from_numpy(candidates)[None],torch.from_numpy(mask)[None])
        probs=logits.softmax(-1)[0].numpy()
    return {a.command:float(probs[i]) for i,a in enumerate(actions) if mask[i]},float(value.sigmoid()[0])


def opponent_prediction_view(state, known, public_context):
    view,request=native_view(state,1,known)
    # Native State has no absolute turn, and native weather spellings need not
    # match the frozen encoder's protocol input. These facts are shared public
    # context; copying them discloses no private team/item/move information.
    for name in ('turn','weather','terrain'):
        setattr(view,name,copy.deepcopy(getattr(public_context,name)))
    view.field=copy.deepcopy(public_context.field)
    return view,request


def blend_scores(shares, prior, mu):
    if not 0<=mu<=1: raise ValueError('Invalid root blend')
    keys=sorted(set(shares)|set(prior))
    return {a:(1-mu)*shares.get(a,0.)+mu*prior.get(a,0.) for a in keys}


def matrix_response(matrix, rows, columns, prior, weight, top=3):
    if not rows or not columns or len(matrix)!=rows*columns: return None
    complete=[i for i in range(rows) if all(matrix[i*columns+j] is not None and math.isfinite(matrix[i*columns+j]) for j in range(columns))]
    if not complete: return None
    # Opponent top moves minimize our best available response (native scale).
    ranked=sorted(range(columns),key=lambda j:max(matrix[i*columns+j] for i in complete))[:min(top,columns)]
    uniform=[float(j in ranked)/len(ranked) for j in range(columns)]
    mass=sum(max(0.,p) for p in prior)
    learned=[max(0.,p)/mass for p in prior] if mass else uniform
    prediction=[weight*learned[j]+(1-weight)*uniform[j] for j in range(columns)]
    values={i:sum(prediction[j]*matrix[i*columns+j] for j in range(columns)) for i in complete}
    return dict(values=values,opponent_prediction=prediction,complete_rows=len(complete),pruned_rows=rows-len(complete),top_columns=ranked)


class NetworkOnly:
    def __init__(self,checkpoint,budget_ms=500,worlds=4,seed=0):
        self.neural=NeuralPolicy(checkpoint,seed);self.last_diagnostics={};self.budget_ms=budget_ms
    def observe_public(self,*args): pass
    def choose(self,tracker,request):
        start=time.perf_counter();prior,value=probabilities(self.neural,tracker,request)
        best=max(prior,key=prior.get)
        self.last_diagnostics=dict(engine='network_only',network_calls=1,network_ms=(time.perf_counter()-start)*1000,value=value,native_ms_requested=0)
        return next(a for a in legal_actions(request) if a.command==best)


class RootBlendFloor(SnowAbilityDamageFloor):
    def __init__(self,checkpoint,mu=.1,**kwargs):
        super().__init__(**kwargs);self.neural=NeuralPolicy(checkpoint);self.mu=mu
    def choose(self,tracker,request):
        start=time.perf_counter();prior,value=probabilities(self.neural,tracker,request)
        spent=(time.perf_counter()-start)*1000;original=self.time
        self.time=TimeManager(max(1,original.budget_ms-math.ceil(spent)),original.adaptive)
        try: action=super().choose(tracker,request)
        finally:self.time=original
        d=self.last_diagnostics; shares=d.get('shares',{})
        if shares:
            scores=blend_scores(shares,prior,self.mu);best=max(scores,key=scores.get)
            action=next(a for a in legal_actions(request) if a.command==best)
            d['blended_scores']=scores
        d.update(engine='network_root_blend_native_mcts',mu=self.mu,network_prior=prior,network_calls=1,network_ms=spent,value=value,configured_aggregate_budget_ms=original.budget_ms)
        return action


class PredictedResponseFloor(SnowAbilityDamageFloor):
    def __init__(self,checkpoint,weight=0.,**kwargs):
        super().__init__(**kwargs);self.neural=NeuralPolicy(checkpoint);self.weight=weight;self.public=None
    def reset_episode(self):
        super().reset_episode();self.public=None
    def observe_public(self,text,own_side=None):
        before=self.damage_preprocess_ms;started=time.perf_counter()
        super().observe_public(text,own_side)
        if self.public is None:self.public=Tracker(own_side or 'p1')
        self.public.feed(text)
        self.damage_preprocess_ms+=max(0.,(time.perf_counter()-started)*1000-(self.damage_preprocess_ms-before))
    def choose(self,tracker,request):
        started=time.perf_counter();budget=self.time.available(getattr(tracker,'remaining_seconds',None));actions=legal_actions(request)
        if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            actions=[a for a in actions if a.command.startswith('move ')] or actions
        if not actions:raise ValueError('No legal actions')
        if len(actions)<2:
            self.last_diagnostics={'engine':'native_predicted_response','no_search':'single legal action','native_ms_requested':0,'network_ms':0.}
            return actions[0]
        d=dict(engine='native_predicted_response',weight=self.weight,native_ms_requested=0,native_visits=0,world_errors=[],worlds_completed=0,pruned_rows=0,network_calls=0,network_ms=0.)
        self.last_diagnostics=d
        self.damage_memory.start(tracker,request);self.speed_memory.start(tracker,request);self.item_memory.start(tracker,request)
        prepaid=self.damage_preprocess_ms;self.damage_preprocess_ms=0.
        tracker.turn_moves=list(self.turn_moves);known=public_knowledge(self.public or tracker,tracker.own)
        totals=collections.defaultdict(list)
        for i in range(self.worlds):
            remaining=budget-prepaid-(time.perf_counter()-started)*1000
            if remaining<3: break
            try:
                world=self.build_world(tracker,request,self.rng.getrandbits(63));state=self.convert_world(world)
                prior={}
                # lambda0 is the native-only control; no unused network charge.
                if self.weight:
                    before=time.perf_counter();opponent,oppreq=opponent_prediction_view(state,known,tracker);prior,_=probabilities(self.neural,opponent,oppreq)
                    d['network_ms']+=(time.perf_counter()-before)*1000;d['network_calls']+=1
                duration=max(0,int((budget-prepaid-(time.perf_counter()-started)*1000-2)/(self.worlds-i)))
                if duration<1:break
                result=iterative_deepening_expectiminimax(state,duration_ms=duration);d['native_ms_requested']+=duration
                # Opponent view is entirely sampled-own/public, never actual hidden truth.
                if self.weight:
                    oppactions=legal_actions(oppreq)
                    switches={to_id(p['details'].split(',')[0]):j+1 for j,p in enumerate(oppreq['side']['pokemon']) if not p['active']}
                    mapping=SimpleNamespace(own_switches=switches)
                    mapped=[project_option(b,mapping,oppactions) for b in result.side_two]
                    weights=[prior.get(a.command,0.) if a else 0. for a in mapped]
                else: weights=[0.]*len(result.side_two)
                response=matrix_response(result.matrix,len(result.side_one),len(result.side_two),weights,self.weight)
                if response is None:raise ValueError('No complete native payoff row')
                d['pruned_rows']+=response['pruned_rows'];d['worlds_completed']+=1
                for row,value in response['values'].items():
                    action=project_option(result.side_one[row],world,actions)
                    if action:totals[action.command].append(value)
            except (ValueError,KeyError,TypeError,IndexError) as error:d['world_errors'].append(type(error).__name__+': '+str(error))
        # Compare only actions evaluated in every successfully evaluated world.
        scores={a:sum(v)/len(v) for a,v in totals.items() if len(v)==d['worlds_completed']}
        d.update(scores=scores,wall_seconds=time.perf_counter()-started,configured_aggregate_budget_ms=self.time.budget_ms)
        if not scores:
            d['fallback_reason']='No common complete native payoff rows';return self.fallback.choose(tracker,request)
        best=max(scores,key=scores.get);return next(a for a in actions if a.command==best)


def make_assistant(kind,checkpoint,budget_ms=500,worlds=4,seed=0):
    config=dict(budget_ms=budget_ms,worlds=worlds,seed=seed)
    if kind=='floor':return SnowAbilityDamageFloor(**config)
    if kind=='maxdamage':
        from cynthia.eval.policies import Policy
        return Policy('maxdamage',seed)
    if kind=='network':return NetworkOnly(checkpoint,**config)
    mode,number=kind.split(':');number=float(number)
    if mode=='blend' and number in (.05,.1,.2):return RootBlendFloor(checkpoint,mu=number,**config)
    if mode=='response' and number in (0.,.25,.5):return PredictedResponseFloor(checkpoint,weight=number,**config)
    raise ValueError('Unknown assistance candidate')

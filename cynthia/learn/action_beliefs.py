"""Experimental Use A: action-likelihood importance resampling of hidden sets.

Only observed opponent moves from publicly confirmed appearances are scored.
Past-action likelihoods multiply the prior through importance resampling. Pure public history is kept separately
from our private requests; the hypothetical opponent's network view cannot see
our unrevealed bench, items or moves. No action-weighted policy is promoted here.
"""
import copy
import math
import json
import time
import numpy as np
import torch
from cynthia.battle.tracker import Tracker,to_id
from cynthia.battle.actions import legal_actions
from cynthia.engine.floor import FloorPolicy
from cynthia.engine.worlds import sample_world,canonical
from cynthia.engine.convert import convert
from cynthia.engine.time_manager import TimeManager
from cynthia.learn.inference import NeuralPolicy
from cynthia.search.view import native_view,public_knowledge
from cynthia.client.worker import policy_snapshot,restore


def history_view(tracker):
    # A remote decision worker already receives the frozen namespace form.
    # Copy it directly; raw live trackers use the usual serialization contract.
    return restore(policy_snapshot(tracker)) if hasattr(tracker,'snapshot') else copy.deepcopy(tracker)


def normalized_weights(log_likelihoods):
    if not log_likelihoods:return []
    best=max(log_likelihoods);weights=[max(.001,math.exp(x-best)) for x in log_likelihoods];total=sum(weights)
    return [w/total for w in weights]


class ActionWeightedFloor(FloorPolicy):
    def __init__(self,checkpoint,budget_ms=100,worlds=4,seed=0):
        super().__init__(budget_ms,worlds,seed=seed)
        self.neural=NeuralPolicy(checkpoint,seed);self.public=None;self.pending=None;self.history=[];self.prepared=[];self.likelihood_cache={};self.event_counter=0

    def observe_public(self,text,own_side=None):
        super().observe_public(text,own_side)
        if self.public is None:self.public=Tracker(own_side or 'p1')
        for line in text.splitlines():
            if self.pending is not None and line.startswith('|move|') and '[from]' not in line:
                parts=line.split('|');side=parts[2][:2]
                if side!=self.pending['tracker'].own:
                    old=self.pending['public'].sides[side];name=parts[2].split(': ',1)[-1]
                    if old.active==name and self.pending['public'].appearance_confirmed.get(side,False):
                        self.event_counter+=1
                        self.history.append({**self.pending,'move':to_id(parts[3]),'event_id':self.event_counter});self.history=self.history[-3:]
                        self.likelihood_cache={key:value for key,value in self.likelihood_cache.items() if key[0]>=self.event_counter-2}
                    self.pending=None
            self.public.line(line)

    def propose_world(self,tracker,request,seed,opponent_team=None):
        return sample_world(tracker,request,seed,opponent_team=opponent_team)

    def build_world(self,tracker,request,seed):
        return self.prepared.pop() if self.prepared else self.propose_world(tracker,request,seed)

    def likelihoods(self,worlds):
        logs=[0.]*len(worlds);encoded=[];metadata=[];contributions=[]
        for event in self.history:
            foe='p2' if event['tracker'].own=='p1' else 'p1';side=event['tracker'].sides[foe]
            active=canonical(side.pokemon[side.active].species)
            if 'nuisance_team' not in event:
                event['nuisance_team']=self.propose_world(event['tracker'],event['request'],event['event_id']).sampled_sets
            unique={}
            for i,world in enumerate(worlds):
                candidate=next((c for c in world.sampled_sets if canonical(c['species'])==active),None)
                if candidate is None:continue
                signature=json.dumps({k:candidate[k] for k in ('species','moves','ability','item','tera_type')},sort_keys=True)
                key=(event['event_id'],signature);contributions.append((i,key))
                if key not in self.likelihood_cache:unique[key]=candidate
            for key,candidate in unique.items():
                try:
                    team=[candidate if canonical(c['species'])==active else c for c in event['nuisance_team']]
                    past=self.propose_world(event['tracker'],event['request'],event['event_id'],opponent_team=team)
                    state=self.convert_world(past);known=public_knowledge(event['public'],event['tracker'].own)
                    tracker,request=native_view(state,1,known);actions=legal_actions(request)
                    if not any(a.move_id==event['move'] for a in actions):
                        self.likelihood_cache[key]=math.log(.001);continue
                    encoded.append(self.neural.encode(tracker,request,actions,self.neural.dex));metadata.append((key,event['move'],actions))
                except (ValueError,KeyError):self.likelihood_cache[key]=0.
        if encoded:
            with torch.inference_mode():
                inputs=[torch.from_numpy(np.stack([x[j] for x in encoded])) for j in range(3)]
                logits,_=self.neural.model(*inputs);probabilities=logits.softmax(-1).numpy()
            for row,(key,move,actions) in enumerate(metadata):
                probability=sum(float(probabilities[row,j]) for j,a in enumerate(actions) if a.move_id==move)
                self.likelihood_cache[key]=math.log(max(.001,probability))
        for i,key in contributions:logs[i]+=self.likelihood_cache.get(key,0.)
        return normalized_weights(logs)

    def choose(self,tracker,request):
        start=time.perf_counter();original_time=self.time
        if self.public is not None and request.get('active') and not request.get('wait'):
            self.pending={'tracker':history_view(tracker),'request':copy.deepcopy(request),'public':restore(policy_snapshot(self.public))}
        details={}
        try:
            if self.history:
                pool=[self.propose_world(tracker,request,self.rng.getrandbits(63)) for _ in range(max(4,self.worlds*2))]
                weights=self.likelihoods(pool);self.prepared=self.rng.choices(pool,weights=weights,k=self.worlds)
                spent=(time.perf_counter()-start)*1000
                details={'action_history':len(self.history),'importance_pool':len(pool),'importance_weights':weights,'weighting_ms':spent}
                self.time=TimeManager(max(1,int(original_time.available(getattr(tracker,'remaining_seconds',None))-spent)),original_time.adaptive)
            action=super().choose(tracker,request)
            self.last_diagnostics.update(engine='action_weighted_native_mcts',**details,total_wall_seconds=time.perf_counter()-start)
            return action
        except BaseException as error:
            if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
            self.last_diagnostics={'engine':'action_weighted_native_mcts','fallback_reason':type(error).__name__+': '+str(error)}
            return self.fallback.choose(tracker,request)
        finally:self.time=original_time;self.prepared=[]

"""Decoupled UCT with native chance transitions and batched network leaves.

Native MCTS is used for exactly one iteration solely as an option oracle: the
Python API has no legal-option enumeration method. It does not choose our move.
"""
from dataclasses import dataclass,field
import math
import random
import time
import numpy as np
import torch
from poke_engine import monte_carlo_tree_search,generate_instructions
from cynthia.battle.actions import legal_actions
from cynthia.engine.floor import FloorPolicy,project_option
from cynthia.engine.worlds import sample_world
from cynthia.engine.convert import convert
from cynthia.battle.tracker import Tracker,to_id
from cynthia.learn.inference import NeuralPolicy
from .view import public_knowledge,native_view


@dataclass
class Arm:
    prior:float
    visits:int=0
    value:float=0.
    def score(self,total):
        return (self.value/self.visits if self.visits else .5)+.7*math.sqrt(math.log(total+2)/(self.visits+1))+self.prior/(self.visits+1)


@dataclass
class Node:
    state:object
    depth:int=0
    options:list=field(default_factory=list)
    arms:list=field(default_factory=list)
    children:dict=field(default_factory=dict)
    transitions:dict=field(default_factory=dict)
    visits:int=0
    value:float=.5
    expanded:bool=False


def terminal(state):
    alive=[any(p.hp>0 for p in side.pokemon) for side in (state.side_one,state.side_two)]
    if all(alive):return None
    return .5 if not any(alive) else float(alive[0])


def transition_option(option):
    # The public transition API takes a bare species; MCTS prefixes switches.
    if to_id(option) in {'nomove','none'}:return 'none'
    return option[7:] if option.startswith('switch ') else option


def chance_branch(branches,rng):
    if not branches:raise ValueError('Native transition returned no branches')
    weights=[max(0.,float(b.percentage)) for b in branches]
    if sum(weights)<=0:raise ValueError('Native transition has no probability mass')
    return rng.choices(range(len(branches)),weights=weights,k=1)[0]


class BatchedEvaluator:
    def __init__(self,checkpoint):self.policy=NeuralPolicy(checkpoint)

    def evaluate(self,nodes,known):
        states=[];actions=[];masks=[];metadata=[]
        for node in nodes:
            oracle=monte_carlo_tree_search(node.state,duration_ms=1,iterations=1,threads=1)
            node.options=[[o.move_choice for o in options] for options in (oracle.side_one,oracle.side_two)]
            for side in range(2):
                tracker,request=native_view(node.state,side,known)
                legal=legal_actions(request)
                features=self.policy.encode(tracker,request,legal,self.policy.dex)
                states.append(features[0]);actions.append(features[1]);masks.append(features[2]);metadata.append((node,side,legal,request))
        with torch.inference_mode():
            logits,values=self.policy.model(torch.from_numpy(np.stack(states)),torch.from_numpy(np.stack(actions)),torch.from_numpy(np.stack(masks)))
            probabilities=logits.softmax(-1).numpy();values=values.sigmoid().numpy()
        scores={id(n):[] for n in nodes}
        for j,(node,side,legal,request) in enumerate(metadata):
            switches={to_id(p['details'].split(',')[0]):i+1 for i,p in enumerate(request['side']['pokemon']) if not p['active']}
            world=type('Mapping',(),{'own_switches':switches})()
            by_command={a.command:float(probabilities[j,i]) for i,a in enumerate(legal)}
            weights=[]
            for option in node.options[side]:
                action=project_option(option,world,legal)
                weights.append(max(1e-4,by_command.get(action.command,1e-4) if action else 1e-4))
            total=sum(weights) or 1
            if side==0:node.arms=[]
            node.arms.append([Arm(w/total) for w in weights])
            scores[id(node)].append(float(values[j]) if side==0 else 1-float(values[j]))
        for node in nodes:
            node.value=sum(scores[id(node)])/2;node.expanded=True


class LearningSearch(FloorPolicy):
    def __init__(self,checkpoint,budget_ms=100,worlds=4,seed=0,max_depth=4):
        super().__init__(budget_ms,worlds,seed=seed)
        self.evaluator=BatchedEvaluator(checkpoint);self.max_depth=max_depth;self.public=None

    def observe_public(self,text,own_side=None):
        super().observe_public(text,own_side)
        if self.public is None:self.public=Tracker(own_side or 'p1')
        self.public.feed(text)

    def build_world(self,tracker,request,seed):
        return sample_world(tracker,request,seed)

    def convert_world(self,world):
        return convert(world.frame)

    def choose(self,tracker,request):
        start=time.perf_counter();budget=self.time.available(getattr(tracker,'remaining_seconds',None))
        actions=legal_actions(request)
        if len(actions)<=1 or any(p.get('reviving') for p in request.get('side',{}).get('pokemon',[])):
            return super().choose(tracker,request)
        if self.public is None:
            # A worker must receive the independently public tracker, not a private
            # tracker with our entire team when modelling the other player's view.
            self.last_diagnostics={'engine':'python_decoupled_uct','fallback_reason':'no independent public observation history'}
            return self.fallback.choose(tracker,request)
        tracker.turn_moves=list(self.turn_moves)
        known=public_knowledge(self.public,tracker.own);roots=[];errors=[]
        self.last_diagnostics={'engine':'python_decoupled_uct','mechanics_gate':'FAILED, experimental','world_errors':errors,'native_visits':0,'worlds_completed':0,'python_iterations':0,'network_batches':0}
        try:
            for _ in range(self.worlds):
                world=self.build_world(tracker,request,self.rng.getrandbits(63));roots.append((world,Node(self.convert_world(world))))
            self.evaluator.evaluate([n for _,n in roots],known);self.last_diagnostics['network_batches']+=1
            while (time.perf_counter()-start)*1000<budget-3:
                leaves=[];paths=[]
                for _,root in roots:
                    node=root;path=[]
                    while node.expanded and node.depth<self.max_depth and terminal(node.state) is None:
                        selected=[max(range(len(arms)),key=lambda i:arms[i].score(node.visits)) for arms in node.arms]
                        a,b=selected;key=(a,b)
                        if key not in node.transitions:node.transitions[key]=generate_instructions(node.state,transition_option(node.options[0][a]),transition_option(node.options[1][b]))
                        branches=node.transitions[key];branch=chance_branch(branches,self.rng);child_key=(a,b,branch)
                        if child_key not in node.children:node.children[child_key]=Node(node.state.apply_instructions(branches[branch]),node.depth+1)
                        path.append((node,a,b));node=node.children[child_key]
                    leaves.append(node);paths.append(path)
                unevaluated=list({id(n):n for n in leaves if not n.expanded and terminal(n.state) is None}.values())
                if unevaluated:self.evaluator.evaluate(unevaluated,known);self.last_diagnostics['network_batches']+=1
                for leaf,path in zip(leaves,paths):
                    value=terminal(leaf.state);value=leaf.value if value is None else value
                    for node,a,b in path:
                        node.visits+=1
                        for side,arm_index in enumerate((a,b)):
                            arm=node.arms[side][arm_index];arm.visits+=1;arm.value+=value if side==0 else 1-value
                    self.last_diagnostics['python_iterations']+=1
            shares={a.command:0. for a in actions}
            for world,node in roots:
                visits=sum(arm.visits for arm in node.arms[0])
                for option,arm in zip(node.options[0],node.arms[0]):
                    action=project_option(option,world,actions)
                    if action:shares[action.command]+=(arm.visits/visits if visits else arm.prior)/len(roots)
            self.last_diagnostics.update(worlds_completed=len(roots),shares=shares,wall_seconds=time.perf_counter()-start)
            return max(actions,key=lambda a:shares[a.command])
        except BaseException as error:
            if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
            errors.append(type(error).__name__+': '+str(error));self.last_diagnostics['fallback_reason']='learning search exception'
            return self.fallback.choose(tracker,request)

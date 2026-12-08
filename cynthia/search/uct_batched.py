"""Versioned multi-leaf batching for the original Python decoupled UCT.

Virtual neutral visits reserve diverse paths while leaf evaluations are batched.
Reservations are undone before real value backup; no virtual result is scored.
"""
import time
from poke_engine import generate_instructions
from cynthia.battle.actions import legal_actions
from cynthia.engine.worlds import sample_world
from cynthia.engine.convert import convert
from .uct import LearningSearch,Node,terminal,chance_branch,transition_option
from .view import public_knowledge


def reserve_leaf(root,rng,max_depth):
    node=root;path=[]
    try:
        while node.expanded and node.depth<max_depth and terminal(node.state) is None:
            selected=[max(range(len(arms)),key=lambda i:arms[i].score(node.visits)) for arms in node.arms]
            a,b=selected;key=(a,b)
            if key not in node.transitions:node.transitions[key]=generate_instructions(node.state,transition_option(node.options[0][a]),transition_option(node.options[1][b]))
            branches=node.transitions[key];branch=chance_branch(branches,rng);child_key=(a,b,branch)
            if child_key not in node.children:node.children[child_key]=Node(node.state.apply_instructions(branches[branch]),node.depth+1)
            path.append((node,a,b));node.visits+=1
            for side,arm_index in enumerate((a,b)):
                arm=node.arms[side][arm_index];arm.visits+=1;arm.value+=.5
            node=node.children[child_key]
    except BaseException:
        undo_reservations([path]);raise
    return node,path


def undo_reservations(paths):
    for path in paths:
        for node,a,b in path:
            node.visits-=1
            for side,arm_index in enumerate((a,b)):
                arm=node.arms[side][arm_index];arm.visits-=1;arm.value-=.5


class BatchedLearningSearch(LearningSearch):
    def __init__(self,*args,batch_size=8,**kwargs):
        super().__init__(*args,**kwargs);self.batch_size=batch_size
        self.totals={'decisions':0,'python_iterations':0,'network_batches':0,'evaluated_nodes':0,'max_batch_nodes':0,'fallbacks':0}

    @property
    def feature_compatibility(self):return self.evaluator.policy.feature_compatibility

    def choose(self,tracker,request):
        start=time.perf_counter();budget=self.time.available(getattr(tracker,'remaining_seconds',None));actions=legal_actions(request)
        if len(actions)<=1 or any(p.get('reviving') for p in request.get('side',{}).get('pokemon',[])):return super().choose(tracker,request)
        if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            actions=[a for a in actions if a.command.startswith('move ')] or actions
        self.totals['decisions']+=1;errors=[]
        diagnostic={'engine':'python_decoupled_uct_multi_leaf','mechanics_gate':'FAILED, experimental','world_errors':errors,'native_visits':0,'worlds_completed':0,'python_iterations':0,'network_batches':0,'evaluated_nodes':0,'max_batch_nodes':0}
        self.last_diagnostics=diagnostic
        if self.public is None:diagnostic['fallback_reason']='no independent public history';return self.fallback.choose(tracker,request)
        tracker.turn_moves=list(self.turn_moves);known=public_knowledge(self.public,tracker.own);roots=[];path_cost_ms=2.
        try:
            for _ in range(self.worlds):
                world=self.build_world(tracker,request,self.rng.getrandbits(63));roots.append((world,Node(self.convert_world(world))))
            self.evaluator.evaluate([node for _,node in roots],known);diagnostic['network_batches']+=1;diagnostic['evaluated_nodes']+=len(roots)
            iteration=0
            while (time.perf_counter()-start)*1000<budget-3:
                round_started=time.perf_counter();remaining=budget-(round_started-start)*1000-3
                count=min(self.batch_size,max(1,int(remaining/max(.5,path_cost_ms))));leaves=[];paths=[]
                try:
                    for i in range(count):
                        leaf,path=reserve_leaf(roots[(iteration+i)%len(roots)][1],self.rng,self.max_depth);leaves.append(leaf);paths.append(path)
                finally:undo_reservations(paths)
                unevaluated=list({id(node):node for node in leaves if not node.expanded and terminal(node.state) is None}.values())
                if unevaluated:
                    self.evaluator.evaluate(unevaluated,known);diagnostic['network_batches']+=1;diagnostic['evaluated_nodes']+=len(unevaluated);diagnostic['max_batch_nodes']=max(diagnostic['max_batch_nodes'],len(unevaluated))
                for leaf,path in zip(leaves,paths):
                    value=terminal(leaf.state);value=leaf.value if value is None else value
                    for node,a,b in path:
                        node.visits+=1
                        for side,arm_index in enumerate((a,b)):
                            arm=node.arms[side][arm_index];arm.visits+=1;arm.value+=value if side==0 else 1-value
                iteration+=count;diagnostic['python_iterations']+=count
                path_cost_ms=.5*path_cost_ms+.5*(time.perf_counter()-round_started)*1000/max(1,count)
            from cynthia.engine.floor import project_option
            shares={action.command:0. for action in actions}
            for world,node in roots:
                visits=sum(arm.visits for arm in node.arms[0])
                for option,arm in zip(node.options[0],node.arms[0]):
                    action=project_option(option,world,actions)
                    if action:shares[action.command]+=(arm.visits/visits if visits else arm.prior)/len(roots)
            diagnostic.update(worlds_completed=len(roots),shares=shares,wall_seconds=time.perf_counter()-start)
            return max(actions,key=lambda action:shares[action.command])
        except BaseException as error:
            if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
            errors.append(type(error).__name__+': '+str(error));diagnostic['fallback_reason']='multi-leaf search exception';self.totals['fallbacks']+=1
            return self.fallback.choose(tracker,request)
        finally:
            for key in ('python_iterations','network_batches','evaluated_nodes'):self.totals[key]+=diagnostic[key]
            self.totals['max_batch_nodes']=max(self.totals['max_batch_nodes'],diagnostic['max_batch_nodes'])

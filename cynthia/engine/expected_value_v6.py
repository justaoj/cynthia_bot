"""Original experimental root-value aggregation; no promotion or default use.

Each posterior world contributes equally. Native action values are smoothed
with 32 neutral pseudo-visits so a barely explored option cannot dominate on a
single lucky rollout. This is a separately gated alternative to visit voting.
"""
import collections,time
from poke_engine import monte_carlo_tree_search
from cynthia.battle.actions import legal_actions
from .floor import project_option
from .choice_context_v5 import ChoiceBayesFloor


def root_values(result,world,actions,prior_visits=32):
    observations={}
    for option in result.side_one:
        action=project_option(option.move_choice,world,actions)
        if action is not None:
            score,visits=observations.get(action.command,(0.,0))
            observations[action.command]=(score+option.total_score,visits+option.visits)
    return {action.command:((observations[action.command][0]+.5*prior_visits)/(observations[action.command][1]+prior_visits) if action.command in observations else 0.) for action in actions}


class ExpectedValueBayesFloor(ChoiceBayesFloor):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        if self.choice!='argmax':raise ValueError('This experiment supports argmax only')

    def choose(self,tracker,request):
        self.speed_memory.start(tracker,request);self.item_memory.start(tracker,request)
        action=self._choose_native(tracker,request)
        self.last_diagnostics.update(speed_observations=sum(map(len,self.speed_memory.history.values())),original_item_facts=sum(map(len,self.item_memory.history.values())))
        return action

    def _choose_native(self,tracker,request):
        start=time.perf_counter();actions=legal_actions(request)
        if not actions:raise ValueError('No legal actions')
        if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            actions=[a for a in actions if a.command.startswith('move ')] or actions
        diagnostic={'engine':'experimental_native_mcts','mechanics_gate':'FAILED, explicit experimental authorization',
                    'worlds_requested':self.worlds,'worlds_completed':0,'native_visits':0,'native_ms_requested':0,'world_errors':[], 'world_seeds':[], 'error_contexts':[]}
        self.last_diagnostics=diagnostic
        if len(actions)==1:diagnostic['no_search']='single legal action';return actions[0]
        if any(p.get('reviving') for p in request.get('side',{}).get('pokemon',[])):
            diagnostic['fallback_reason']='revival request projected directly';return self.fallback.choose(tracker,request)
        budget=self.time.available(getattr(tracker,'remaining_seconds',None))
        if budget<2:diagnostic['fallback_reason']='timer bank';return self.fallback.choose(tracker,request)
        if hasattr(tracker,'feed') or not hasattr(tracker,'turn_moves'):tracker.turn_moves=list(self.turn_moves)
        worlds=[]
        for _ in range(min(self.worlds,max(1,budget//2))):
            seed=self.rng.getrandbits(63);diagnostic['world_seeds'].append(seed)
            try:
                world=self.build_world(tracker,request,seed);worlds.append((world,self.convert_world(world)))
            except BaseException as error:
                if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
                diagnostic['world_errors'].append(type(error).__name__+': '+str(error))
        shares=collections.Counter();values=collections.Counter();rounds=0
        def search_round(allowance):
            nonlocal rounds
            completed=0
            for world,state in worlds:
                remaining=budget-(time.perf_counter()-start)*1000
                duration=min(allowance,max(0,int(remaining)-2))
                if duration<1:break
                try:
                    diagnostic['native_ms_requested']+=duration
                    result=monte_carlo_tree_search(state,duration_ms=duration,threads=1)
                    mapped=[(project_option(x.move_choice,world,actions),x.visits) for x in result.side_one]
                    total=sum(visits for action,visits in mapped if action is not None)
                    if total:
                        for action,visits in mapped:
                            if action is not None:shares[action.command]+=visits/total
                        for command,value in root_values(result,world,actions).items():values[command]+=value
                        completed+=1;rounds+=1
                    diagnostic['native_visits']+=result.total_visits
                except BaseException as error:
                    if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
                    diagnostic['world_errors'].append(type(error).__name__+': '+str(error))
                    diagnostic['error_contexts'].append({'seed':world.seed,'frame':world.frame,'request':request})
            diagnostic['worlds_completed']=max(diagnostic['worlds_completed'],completed)
        available=max(0,budget-(time.perf_counter()-start)*1000-2)
        if worlds:
            allocation=max(1,int(available/(len(worlds)*(2 if self.time.adaptive else 1))))
            search_round(allocation)
            if self.time.adaptive and self.time.extend({k:v/max(1,rounds) for k,v in shares.items()}):search_round(allocation)
        diagnostic.update(wall_seconds=time.perf_counter()-start,shares={key:value/max(1,rounds) for key,value in shares.items()})
        if not shares:diagnostic['fallback_reason']='no native legal visit shares';return self.fallback.choose(tracker,request)
        diagnostic['expected_values']={key:value/max(1,rounds) for key,value in values.items()}
        diagnostic['aggregation']='mean smoothed native root value across sampled worlds; prior_visits=32'
        best=max(values,key=values.get)
        return next(a for a in actions if a.command==best)

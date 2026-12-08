"""Independent native expectiminimax backend using the public Python API.

The adapter selects complete matrix rows itself. Pruned cells can be NaN in
this installed API, despite the wrapper docstring describing None.
"""
import collections
import math
import time
from types import SimpleNamespace
from poke_engine import iterative_deepening_expectiminimax
from cynthia.battle.actions import legal_actions
from .floor import project_option
from .mechanics import MechanicsFloor


def safest_row(matrix,rows,columns):
    if rows<1 or columns<1 or len(matrix)!=rows*columns:return None
    complete=[]
    for row in range(rows):
        values=matrix[row*columns:(row+1)*columns]
        if all(value is not None and math.isfinite(value) for value in values):complete.append((min(values),row))
    return max(complete,key=lambda item:item[0])[1] if complete else None


def expectiminimax_result(state,duration_ms,threads=1):
    if threads!=1:raise ValueError('This backend is single-threaded')
    result=iterative_deepening_expectiminimax(state,duration_ms)
    selected=safest_row(result.matrix,len(result.side_one),len(result.side_two))
    return SimpleNamespace(side_one=[SimpleNamespace(move_choice=move,visits=int(i==selected)) for i,move in enumerate(result.side_one)],total_visits=0,depth_searched=result.depth_searched)


class ExpectimaxFloor(MechanicsFloor):
    def choose(self,tracker,request):
        start=time.perf_counter();actions=legal_actions(request)
        if not actions:raise ValueError('No legal actions')
        if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            actions=[a for a in actions if a.command.startswith('move ')] or actions
        diagnostic={'engine':'experimental_native_expectiminimax','mechanics_gate':'FAILED, explicit experimental authorization',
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
        shares=collections.Counter();rounds=0
        def search_round(allowance):
            nonlocal rounds
            completed=0
            for world,state in worlds:
                remaining=budget-(time.perf_counter()-start)*1000
                duration=min(allowance,max(0,int(remaining)-2))
                if duration<1:break
                try:
                    diagnostic['native_ms_requested']+=duration
                    result=expectiminimax_result(state,duration_ms=duration,threads=1)
                    diagnostic.setdefault('completed_depths',[]).append(result.depth_searched)
                    mapped=[(project_option(x.move_choice,world,actions),x.visits) for x in result.side_one]
                    total=sum(visits for action,visits in mapped if action is not None)
                    if total:
                        for action,visits in mapped:
                            if action is not None:shares[action.command]+=visits/total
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
        best=max(shares,key=shares.get)
        if self.choice=='weighted':
            near=[key for key,value in shares.items() if value>=.9*shares[best]]
            best=self.rng.choices(near,weights=[shares[key] for key in near],k=1)[0]
        return next(a for a in actions if a.command==best)

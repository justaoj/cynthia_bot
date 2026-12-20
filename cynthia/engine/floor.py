"""Experimental sampled-world native MCTS, authorized with Phase 4 still FAILED."""
import collections
import random
import time
from poke_engine import monte_carlo_tree_search
from cynthia.battle.tracker import to_id
from cynthia.battle.actions import legal_actions
from cynthia.eval.policies import Policy
from .convert import convert
from .worlds import sample_world,catalogs,priors
from .time_manager import TimeManager


def project_option(option,world,actions):
    legal={a.command:a for a in actions}
    if option.startswith('switch '):return legal.get('switch '+str(world.own_switches.get(to_id(option[7:]),-1)))
    tera=option.endswith('-tera');move=option[:-5] if tera else option
    return next((a for a in actions if a.move_id==move and ('terastallize' in a.command)==tera),None)


class FloorPolicy:
    def __init__(self,budget_ms=100,worlds=4,adaptive=False,choice='argmax',seed=0):
        if worlds<1 or budget_ms<1:raise ValueError('Search budget and worlds must be positive')
        self.worlds=worlds;self.time=TimeManager(budget_ms,adaptive);self.choice=choice;self.rng=random.Random(seed)
        catalogs();priors()
        self.fallback=Policy('maxdamage',seed);self.last_diagnostics={};self.turn_moves=[]

    def observe_public(self,text,own_side=None):
        for line in text.splitlines():
            if line.startswith('|turn|'):self.turn_moves=[]
            elif line.startswith('|move|') and '[from]' not in line:
                self.turn_moves.append(line.split('|')[2][:2])

    def build_world(self,tracker,request,seed):
        return sample_world(tracker,request,seed)

    def convert_world(self,world):
        return convert(world.frame)

    def choose(self,tracker,request):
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
        shares=collections.Counter();rounds=0
        totals=collections.defaultdict(lambda:{'visits':0,'total_score':0.});opponent=collections.Counter();opponent_rounds=0
        diagnostic['sampled_worlds']=[{'seed':world.seed,'opponent_team':[{'id':m['id'],'item':m.get('item'),'ability':m.get('ability'),'moves':[x['id'] for x in m.get('moves',[])]} for m in world.frame['sides'][1]['pokemon'] if m['id']!='none']} for world,state in worlds]
        def search_round(allowance):
            nonlocal rounds,opponent_rounds
            completed=0
            for world,state in worlds:
                remaining=budget-(time.perf_counter()-start)*1000
                duration=min(allowance,max(0,int(remaining)-2))
                if duration<1:break
                try:
                    diagnostic['native_ms_requested']+=duration
                    result=monte_carlo_tree_search(state,duration_ms=duration,threads=1)
                    mapped=[]
                    for x in result.side_one:
                        action=project_option(x.move_choice,world,actions);mapped.append((action,x.visits))
                        if action is not None:
                            totals[action.command]['visits']+=x.visits;totals[action.command]['total_score']+=x.total_score
                    opponent_total=sum(x.visits for x in result.side_two)
                    if opponent_total:
                        opponent_rounds+=1
                        for x in result.side_two:opponent[x.move_choice]+=x.visits/opponent_total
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
        diagnostic.update(root_action_totals=dict(totals),opponent_root_distribution={key:value/max(1,opponent_rounds) for key,value in opponent.items()})
        diagnostic.update(wall_seconds=time.perf_counter()-start,shares={key:value/max(1,rounds) for key,value in shares.items()})
        if not shares:diagnostic['fallback_reason']='no native legal visit shares';return self.fallback.choose(tracker,request)
        best=max(shares,key=shares.get)
        if self.choice=='weighted':
            near=[key for key,value in shares.items() if value>=.9*shares[best]]
            best=self.rng.choices(near,weights=[shares[key] for key in near],k=1)[0]
        return next(a for a in actions if a.command==best)

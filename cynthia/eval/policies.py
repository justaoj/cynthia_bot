"""Original public-information baselines. Hidden simulator state is never accepted."""
import json
from pathlib import Path
import random
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import to_id,condition

DEX_PATH=Path(__file__).resolve().parents[2]/'data/dex_gen9.json'


class Policy:
    def __init__(self,kind='random',seed=0):
        if kind not in {'random','maxdamage'}:raise ValueError('Unknown policy')
        self.kind=kind;self.rng=random.Random(seed)
        self.dex=json.loads(DEX_PATH.read_text()) if kind=='maxdamage' else None

    def choose(self,tracker,request):
        actions=legal_actions(request)
        if not actions:raise ValueError('No legal actions')
        active=(request.get('active') or [{}])[0] or {}
        if active.get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            actions=[a for a in actions if a.command.startswith('move ')] or actions
        if self.kind=='random':return self.rng.choice(actions)
        attacks=[a for a in actions if a.command.startswith('move ')]
        if not attacks:
            team=request['side']['pokemon']
            return max(actions,key=lambda a:condition(team[int(a.command.split()[1])-1]['condition'])[0])
        side=tracker.sides[tracker.own];own=side.pokemon.get(side.active)
        foe_side=tracker.sides['p2' if tracker.own=='p1' else 'p1'];foe=foe_side.pokemon.get(foe_side.active)
        own_dex=self.dex['species'].get(to_id(own.species if own else ''),{})
        foe_dex=self.dex['species'].get(to_id(foe.species if foe else ''),{})
        def score(action):
            move=self.dex['moves'].get(action.move_id,{})
            if move.get('category')=='Status':return 0
            types=[foe.tera] if foe and foe.tera else foe_dex.get('types',[])
            multiplier=1
            for target in types:
                chart=self.dex['types'].get(target,{})
                multiplier*={0:1,1:2,2:.5,3:0}.get(chart.get(move.get('type')),1)
            stab=1.5 if move.get('type') in own_dex.get('types',[]) else 1
            if 'terastallize' in action.command and own and move.get('type')==own.tera_type:stab=2 if stab>1 else 1.5
            category=move.get('category');stat='atk' if category=='Physical' else 'spa';defstat='def' if category=='Physical' else 'spd'
            attack=own.stats.get(stat,100) if own else 100
            defense=foe_dex.get('baseStats',{}).get(defstat,100)*2+100
            acc=move.get('accuracy',100);acc=1 if acc is True else (acc or 100)/100
            multihit=move.get('multihit') or 1
            if isinstance(multihit,list):multihit=sum(multihit)/2
            return (move.get('basePower',0) or 0)*multihit*multiplier*stab*attack/defense*acc
        return max(attacks,key=score)

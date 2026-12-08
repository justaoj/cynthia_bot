"""Checkpoint complete self-play games into mechanics-only audit positions."""
import argparse
import gzip
import json
from pathlib import Path
import random
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.battle.tracker import Tracker


def main():
    p=argparse.ArgumentParser();p.add_argument('--positions',type=int,default=10000);p.add_argument('--output',default='runs/engine/positions');a=p.parse_args()
    out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    done={int(f.stem.split('_')[-1].split('.')[0]):f for f in out.glob('game_*.json.gz')}
    count=sum(len(json.loads(gzip.decompress(f.read_bytes()))['positions']) for f in done.values())
    seed=0
    with Simulator() as sim:
        while count<a.positions:
            if seed in done:seed+=1;continue
            state=sim.call(op='init',seed=[seed&65535,2026,1206,8]);trackers=[Tracker('p1'),Tracker('p2')];offsets=[0,0]
            policies=[Policy('random',seed*2),Policy('random',seed*2+1)];positions=[];choices=0
            while not state['ended']:
                if choices>5000:raise RuntimeError('Self-play choice cap')
                record=sim.call(op='audit',index=count+len(positions))
                if record:positions.append(record)
                pending=[]
                for i,view in enumerate(state['views']):
                    trackers[i].feed(view['log'][offsets[i]:]);offsets[i]=len(view['log']);trackers[i].update_request(view['request'])
                    if view['request'] and not view['request'].get('wait'):pending.append((i,policies[i].choose(trackers[i],view['request'])))
                if not pending:raise RuntimeError('No self-play actions')
                for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            target=out/f'game_{seed:05}.json.gz';tmp=target.with_suffix('.tmp')
            tmp.write_bytes(gzip.compress(json.dumps({'seed':seed,'positions':positions,'winner':state['winner'],'turns':state['turn']},separators=(',',':')).encode()));tmp.replace(target)
            count+=len(positions);seed+=1
            print(json.dumps({'completed_games':seed,'positions':count,'target':a.positions}),flush=True)


if __name__=='__main__':main()

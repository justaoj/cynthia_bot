"""Calibrate public speed observations against separate simulator set labels.

Labels are used only by this audit. The memory and policy accept no truth.
"""
import argparse,collections,hashlib,json,math,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.engine.speed_evidence import SpeedMemory,constraint_likelihood
from cynthia.engine.mechanics import MechanicsTracker,prepare_tracker
from cynthia.engine.worlds import priors,canonical
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.battle.tracker import to_id
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy


def key(candidate):return (candidate['item'],candidate['ability'],tuple(sorted(candidate['moves'])),to_id(candidate['tera_type']))


def game(seed):
    result={'seed':seed,'observations':0,'supported':0,'contradictions':0,'baseline_ll':0.,'speed_ll':0.,'missing_labels':0,'examples':[]}
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,55],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        labels=[]
        for side in state['fullState']['sides']:
            mapping={}
            for mon in side['pokemon']:
                data=mon['set'];species=canonical(data['species']);ability=to_id(data['ability'])
                if species=='greninja' and ability=='battlebond':species='greninjabond'
                mapping[species]={'species':species,'item':to_id(data.get('item','')),'ability':ability,'moves':[to_id(x) for x in data['moves']],'tera_type':data['teraType']}
            labels.append(mapping)
        trackers=[MechanicsTracker('p1'),MechanicsTracker('p2')];memories=[SpeedMemory(),SpeedMemory()];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];counts=[{},{}];choices=0;b=priors()
        while not state['ended']:
            pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];memory=memories[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);memory.feed(delta);tracker.feed(delta);tracker.update_request(view['request'])
                for species,observations in memory.history.items():
                    previous=counts[i].get(species,0)
                    if len(observations)==previous:continue
                    counts[i][species]=len(observations);result['observations']+=len(observations)-previous
                    label=labels[1-i].get(species);entries=b.data['species'].get(species,{}).get('sets',[]);true=next((c for c in entries if label and key(c)==key(label)),None)
                    if not true:result['missing_labels']+=1;continue
                    result['supported']+=1;likelihood=constraint_likelihood(true,observations[previous:])
                    if likelihood<1:
                        result['contradictions']+=1
                        if len(result['examples'])<3:result['examples'].append({'species':species,'true_set':true,'new_observations':observations[previous:],'public_log':view['log']})
                    # Both posteriors receive identical revealed-set evidence.
                    prepared,_=prepare_tracker(tracker,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe]
                    name=next((n for n,m in side.pokemon.items() if canonical(m.species)==species),None)
                    evidence=original_set_evidence(prepared,foe,name) if name else None
                    posterior=b.posterior(species,evidence);base=sum(w for c,w in posterior if key(c)==key(true));normalizer=sum(w*constraint_likelihood(c,observations) for c,w in posterior);after=sum(w*constraint_likelihood(c,observations) for c,w in posterior if key(c)==key(true))/max(1e-300,normalizer)
                    result['baseline_ll']+=math.log(max(1e-300,base));result['speed_ll']+=math.log(max(1e-300,after))
                request=view['request']
                if request and not request.get('wait'):
                    memory.start(tracker,request);pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable requests')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--observations',type=int,default=300);p.add_argument('--start-seed',type=int,default=60000);p.add_argument('--output',default='runs/sets/speed_evidence_calibration_v1');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    paths=['scripts/audit_speed_evidence.py','cynthia/engine/speed_evidence.py','cynthia/engine/mechanics.py','cynthia/battle/tracker.py','data/sets_gen9.json','cynthia/engine/worlds.py','cynthia/beliefs/model.py','cynthia/beliefs/evidence.py','scripts/simulator.cjs','data/dex_engine.json'];hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit settings changed; new output required')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];seed=a.start_seed+len(rows)
    while sum(r['observations'] for r in rows)<a.observations:
        row=game(seed);atomic(out/f'game_{seed:05}.json',row);rows.append(row);seed+=1;print(json.dumps({'games':len(rows),'observations':sum(r['observations'] for r in rows)}),flush=True)
    sums={k:sum(r[k] for r in rows) for k in ['observations','supported','contradictions','baseline_ll','speed_ll','missing_labels']};n=max(1,sums['supported']);sums.update(games=len(rows),baseline_mean_ll=sums['baseline_ll']/n,speed_mean_ll=sums['speed_ll']/n,source_hashes=hashes,source_unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items()))
    sums['gate_pass']=sums['supported']>=a.observations and not sums['contradictions'] and sums['speed_ll']>sums['baseline_ll'] and sums['source_unchanged'];atomic(out/'report.json',sums);print(json.dumps(sums,indent=2))

if __name__=='__main__':main()

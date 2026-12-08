"""True-set recovery by real reveal order, with unsupported-set coverage reported."""
import argparse
import collections
import gzip
import json
import math
from pathlib import Path
import subprocess
from cynthia.battle.tracker import Tracker,to_id
from cynthia.beliefs.model import Beliefs,Evidence
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]


def signature(s):return (s.get('level'),to_id(s['item']),to_id(s['ability']),tuple(sorted(map(to_id,s['moves']))),s.get('tera_type',s.get('teraType')))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',default='runs/reconstructed_strict');parser.add_argument('--output',default='runs/sets/beliefs_strict_tracker.json');parser.add_argument('--limit',type=int,default=0);parser.add_argument('--current-state-evidence',action='store_true');args=parser.parse_args()
    beliefs=Beliefs.load(ROOT/'data/sets_gen9.json');source=ROOT/args.source
    version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    total=covered=contradictions=0;prior_ll=posterior_ll=0.;prior_top=posterior_top=0
    contradiction_fields=collections.Counter();contradiction_examples=[]
    byturn=collections.defaultdict(lambda:[0,0.,0.]);battles=0
    paths=sorted(source.glob('*.json.gz'))
    if args.limit:paths=paths[:args.limit]
    for path in paths:
        d=json.loads(gzip.decompress(path.read_bytes()));assert d.get('strict_validation',{}).get('passed'), 'Strict reconstruction required';ts={s:Tracker(s) for s in ('p1','p2')};offsets={'p1':0,'p2':0}
        for row in d['decisions']:
            player=row['player'];t=ts[player];t.feed(row['publicLog'][offsets[player]:]);offsets[player]=len(row['publicLog']);t.update_request(row['request'])
            opponent=next(s for s in row['fullState']['sides'] if s['id']!=player)
            for truth in opponent['pokemon']:
                true_set=truth['set'];species=to_id(true_set['species']);mon=t.sides[opponent['id']].pokemon.get(true_set['name'])
                if not mon or mon.transformed or truth.get('illusion'):continue
                e=Evidence(moves=set(mon.moves),item=mon.item if mon.item else None,ability=mon.ability,tera_type=mon.tera or None) if args.current_state_evidence else original_set_evidence(t,opponent['id'],mon.name)
                prior=beliefs.posterior(species);posterior=beliefs.posterior(species,e)
                target=signature(true_set)
                p=sum(w for candidate,w in prior if signature(candidate)==target)
                q=sum(w for candidate,w in posterior if signature(candidate)==target)
                total+=1;covered+=int(p>0);contradictions+=int(p>0 and q==0)
                if p>0 and q==0:
                    rejected=[]
                    if not e.moves.issubset(set(map(to_id,true_set['moves']))):rejected.append('moves')
                    for field in ('item','ability','tera_type'):
                        observed=getattr(e,field);expected={'item':target[1],'ability':target[2],'tera_type':target[4]}[field]
                        if observed is not None and observed!=expected:rejected.append(field)
                    contradiction_fields.update(rejected)
                    if len(contradiction_examples)<50:contradiction_examples.append({'battle':d['id'],'turn':row['turn'],'species':species,'fields':rejected,
                        'observed':{'moves':sorted(e.moves),'item':e.item,'ability':e.ability,'base_ability':mon.base_ability,'temporary_ability':mon.temporary_ability,'tera':e.tera_type},'true_set':true_set})

                prior_ll+=math.log(max(1e-12,p));posterior_ll+=math.log(max(1e-12,q))
                prior_top+=int(bool(prior) and signature(max(prior,key=lambda x:x[1])[0])==target)
                posterior_top+=int(bool(posterior) and signature(max(posterior,key=lambda x:x[1])[0])==target)
                stats=byturn[min(row['turn'],50)];stats[0]+=1;stats[1]+=math.log(max(1e-12,p));stats[2]+=math.log(max(1e-12,q))
        battles+=1
        if battles%100==0:print(json.dumps({'battles':battles,'observations':total}),flush=True)
    record={'code_version':version,'source':str(source),'strict_verified':True,'evidence_mode':'current state ablation' if args.current_state_evidence else 'conservative original set evidence','battles':battles,'observations':total,
        'generated_teams':beliefs.data['teams'],'simulator_commit':beliefs.data['simulator_commit'],'true_set_coverage':covered/max(1,total),
        'supported_set_contradictions':contradictions,'contradiction_fields':dict(contradiction_fields),'contradiction_examples':contradiction_examples,'counts_prior_mean_log_likelihood':prior_ll/max(1,total),
        'posterior_mean_log_likelihood':posterior_ll/max(1,total),'counts_prior_top1':prior_top/max(1,total),'posterior_top1':posterior_top/max(1,total),
        'by_turn':dict(byturn),'probability_floor':1e-12,'likelihood_gate_pass':posterior_ll>prior_ll,
        'limitations':['current generated sets may differ from historical replay sets','damage likelihoods need a validated damage adapter','team caps are empirical, not a full conditional generator']}
    atomic(ROOT/args.output,record);print(json.dumps(record,indent=2))


if __name__=='__main__':main()

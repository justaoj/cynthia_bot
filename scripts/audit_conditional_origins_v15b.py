"""Independent labels for conditional original-item posterior calibration.

Truth is audit-only: eligibility labels select the no-Illusion hypothesis, and
original sets score posteriors. The runtime memory consumes public text only.
"""
import argparse,collections,copy,hashlib,json,math,subprocess
from pathlib import Path
from cynthia.battle.tracker import Tracker,to_id
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.engine.conditional_items_v14 import family
from cynthia.engine.conditional_origins_v15 import ConditionalOriginTracker,origin_entries,origin_facts
from cynthia.engine.bayes_evidence import BayesFloor
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.mechanics import prepare_tracker
from cynthia.engine.worlds import priors,canonical,effective_mon
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from scripts.audit_conditional_items_v14 import SOURCES as ITEM_SOURCES
SOURCES=ITEM_SOURCES+['scripts/audit_conditional_origins_v15b.py','cynthia/engine/conditional_origins_v15.py','cynthia/client/worker.py','cynthia/beliefs/evidence.py','cynthia/beliefs/model.py','data/sets_gen9.json']


def key(candidate):return (candidate['item'],candidate['ability'],tuple(sorted(candidate['moves'])),to_id(candidate['tera_type']))


def label_for_fact(fact,team):
    # In runtime the sampled role supplies this hidden form/ability hypothesis.
    # Here labels choose that hypothesis only for conditional scoring.
    matches=[c for c in team if family(c['species'])==family(fact['species'])]
    return matches[0] if len(matches)==1 else None


def game(seed):
    counts=collections.Counter();examples=[];base_ll=after_ll=0.;decisions=0;seen=[set(),set()]
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,85],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        teams=[]
        for side in state['fullState']['sides']:
            team=[]
            for mon in side['pokemon']:
                c=dict(mon['set']);c.update(species=canonical(c['species']),item=to_id(c.get('item','')),ability=to_id(c['ability']),moves=[to_id(m) for m in c['moves']],tera_type=c['teraType'])
                if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
                team.append(c)
            teams.append(team)
        trackers=[ConditionalOriginTracker('p1'),ConditionalOriginTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];memories=[BayesFloor(5,1,seed=seed*2+i) for i in range(2)];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended']:
            pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];memory=memories[i];memory.observe_public(delta)
                for t in (tracker,plain[i]):t.feed(delta);t.update_request(request)
                snapshot=tracker.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not request or request.get('wait'):continue
                decisions+=1;memory.speed_memory.start(tracker,request);memory.item_memory.start(tracker,request)
                facts=origin_facts(tracker,teams[1-i]);restored=origin_facts(restore(policy_snapshot(tracker)),teams[1-i]);counts['worker_fact_roundtrips']+=1
                if restored!=facts:counts['worker_fact_mismatches']+=1
                if any(c['ability']=='illusion' for c in teams[1-i]):
                    counts['illusion_passthrough_checks']+=1
                    if facts:counts['illusion_passthrough_errors']+=1
                if facts:
                    prepared,_=prepare_tracker(inference_view(tracker),seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe]
                    for name,fact in facts.items():
                        identity=(name,fact['item'])
                        if identity in seen[i]:continue
                        seen[i].add(identity);counts['observations']+=1;species=fact['species'];label=label_for_fact(fact,teams[1-i])
                        if not label or name not in side.pokemon:
                            counts['missing_identity_labels']+=1;continue
                        species=label['species']
                        if label['item']!=fact['item']:
                            counts['contradictions']+=1
                            if len(examples)<5:examples.append({'fact':fact,'label':label,'log':view['log']})
                        mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
                        if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
                        evidence=original_set_evidence(conditional,foe,name);base,entries=origin_entries(species,evidence,memory.speed_memory.history.get(species,[]),memory.item_memory.history.get(species,[]),fact)
                        if not any(key(c)==key(label) for c in priors().data['species'].get(species,{}).get('sets',[])):
                            counts['empirical_missing_labels']+=1;continue
                        counts['supported']+=1;normalizer=sum(w for c,w in base);before=sum(w for c,w in base if key(c)==key(label))/max(1e-300,normalizer);after=sum(w for c,w in entries if key(c)==key(label))
                        if before<=0:counts['baseline_zero_support']+=1
                        if after<=0:counts['new_zero_support']+=1
                        if after+1e-12<before:counts['posterior_regressions']+=1
                        if after>before+1e-12:counts['informative_facts']+=1
                        base_ll+=math.log(max(1e-300,before));after_ll+=math.log(max(1e-300,after))
                pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'baseline_ll':base_ll,'conditional_ll':after_ll,'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--observations',type=int,default=300);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in SOURCES};settings={**vars(a),'source_hashes':hashes,'max_games':3000,'minimum_informative_facts':10};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit source/settings changed; new output required')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    while (counts['supported']<a.observations or counts['informative_facts']<10) and len(rows)<3000 and not counts['contradictions']:
        r=game(a.start_seed+len(rows));atomic(out/f'game_{r["seed"]:06}.json',r);rows.append(r);counts.update(r['counts']);print(json.dumps({'games':len(rows),'supported':counts['supported'],'informative':counts['informative_facts'],'contradictions':counts['contradictions']}),flush=True)
    unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());before=sum(r['baseline_ll'] for r in rows);after=sum(r['conditional_ll'] for r in rows);n=max(1,counts['supported'])
    failed=('contradictions','core_snapshot_mismatches','worker_fact_mismatches','illusion_passthrough_errors','missing_identity_labels','empirical_missing_labels','baseline_zero_support','new_zero_support','posterior_regressions')
    report={'gate_pass':counts['supported']>=a.observations and counts['informative_facts']>=10 and not any(counts[k] for k in failed) and after>before and unchanged,'scope':'Retained original-item posterior conditional on sampled no-Illusion team. Truth confined to hypothesis/score labels. No full-team calibration, native mechanics or strength claim.','games':len(rows),'decisions':sum(r['decisions'] for r in rows),'counts':dict(counts),'baseline_mean_ll':before/n,'conditional_mean_ll':after/n,'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:10]};atomic(out/'report.json',report);print(json.dumps({k:v for k,v in report.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

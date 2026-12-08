"""Offline true-set log likelihood of the existing action-weighting component.

Hidden true sets are read ONLY after the public-only proposal distribution and
network likelihoods have been produced; they never enter a policy or model.
"""
import argparse,copy,gzip,hashlib,json,math
from types import SimpleNamespace
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,CHECKPOINT,digest
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.mechanics import prepare_tracker
from cynthia.engine.worlds import canonical,effective_mon
from cynthia.engine.conditional_moves_v16 import move_facts,move_entries
from cynthia.engine.conditional_origins_v15 import origin_facts
from cynthia.engine.conditional_damage_v20 import damage_likelihood
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.battle.tracker import to_id
from cynthia.learn.floor_components import ActionLikelihoodFloor
from cynthia.learn.action_beliefs import history_view
from cynthia.client.worker import policy_snapshot,restore

def signature(s):
    return (int(s.get('level',0)),to_id(s['species']),to_id(s.get('item','')),to_id(s.get('ability','')),tuple(sorted(map(to_id,s['moves']))),to_id(s.get('tera_type',s.get('teraType',''))))

def distribution(policy,tracker,request,seed):
    world=policy.propose_world(tracker,request,seed);facts=move_facts(tracker,world.sampled_sets)
    view=inference_view(tracker);prepared,_=prepare_tracker(view,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];name=side.active
    if name not in facts or facts[name]['unsupported_body']:return None
    mon=effective_mon(side,name);species=canonical(mon.species)
    if not tracker.appearance_confirmed.get(foe,False):return None
    origins=origin_facts(tracker,world.sampled_sets);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch;conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
    _,entries=move_entries(species,original_set_evidence(conditional,foe,name),facts[name],policy.speed_memory.history.get(species,[]),policy.item_memory.history.get(species,[]),origins.get(name))
    entries=[(c,w*damage_likelihood(c,policy.damage_memory.history.get(species,[]))) for c,w in entries]
    total=sum(w for c,w in entries)
    if not total:return None
    entries=[(c,w/total) for c,w in entries];worlds=[]
    for candidate,w in entries:
        team=[candidate if canonical(c['species'])==species else c for c in world.sampled_sets];worlds.append(SimpleNamespace(sampled_sets=team))
    likelihoods=policy.likelihoods(worlds);weighted=[w*l for (c,w),l in zip(entries,likelihoods)];mass=sum(weighted)
    if not mass:return None
    return dict(species=species,candidates=[c for c,w in entries],baseline=[w for c,w in entries],weighted=[w/mass for w in weighted],history=len(policy.history),nonuniform=max(likelihoods)-min(likelihoods)>1e-9)

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='runs/eval/action_belief_offline.json');a=p.parse_args();out=ROOT/a.output
    if out.exists():print(out.read_text());return
    records=json.loads((ROOT/'runs/datasets/replays_full_pool_v2/sources.json').read_text())['records'];records=records[int(.9*len(records)):]
    records=sorted(records,key=lambda r:hashlib.sha256(('belief:'+r['id']).encode()).hexdigest())[:100]
    rows=[];errors=[];sources=[];models={s:ActionLikelihoodFloor(ROOT/CHECKPOINT,budget_ms=500,worlds=4,seed=0) for s in ('p1','p2')}
    journal=out.with_suffix('.observations.jsonl');out.parent.mkdir(parents=True,exist_ok=True)
    # Finite offline diagnosis, no games or promotion claims.
    with journal.open('w') as log:
        for rec in records:
            path=Path(rec['snapshot']);data=json.loads(gzip.decompress(path.read_bytes()));assert data['strict_validation']['passed'];sources.append(dict(path=str(path),sha256=digest(path)))
            trackers={s:AbilityMovesTracker(s) for s in ('p1','p2')};offsets={'p1':0,'p2':0};used=set()
            for policy in models.values():policy.reset_episode()
            for d in data['decisions']:
                side=d['player'];policy=models[side];tracker=trackers[side];delta=d['publicLog'][offsets[side]:];offsets[side]=len(d['publicLog'])
                policy.observe_public(delta,side);tracker.feed(delta);tracker.update_request(d['request']);tracker.turn_moves=list(policy.turn_moves)
                if not d['request'] or d['request'].get('wait'):continue
                if policy.history and d['turn']>=6 and d['turn']%7==0 and side not in used:
                    try:prediction=distribution(policy,tracker,d['request'],710000+len(rows))
                    except (ValueError,KeyError,TypeError,IndexError) as error:errors.append(dict(battle=rec['id'],turn=d['turn'],error=repr(error)));prediction=None
                    if prediction:
                        # Only now compare the detached distribution to audit truth.
                        truthside=next(s for s in d['fullState']['sides'] if s['id']!=side)
                        active=next((m for m in truthside['pokemon'] if m.get('isActive')),None)
                        if active is not None and not active.get('illusion') and not active.get('transformed'):
                            target=signature(active['set']);pbase=sum(w for c,w in zip(prediction['candidates'],prediction['baseline']) if signature(c)==target);pweighted=sum(w for c,w in zip(prediction['candidates'],prediction['weighted']) if signature(c)==target)
                            row=dict(battle_id=rec['id'],side=side,turn=d['turn'],species=prediction['species'],history=prediction['history'],candidates=len(prediction['candidates']),baseline_true_probability=pbase,weighted_true_probability=pweighted,baseline_log_likelihood=math.log(max(1e-12,pbase)),weighted_log_likelihood=math.log(max(1e-12,pweighted)),covered=pbase>0,nonuniform=prediction['nonuniform'])
                            rows.append(row);log.write(json.dumps(row)+'\n');log.flush();used.add(side)
                if request_active(d['request']) and policy.public is not None:
                    policy.pending=dict(tracker=history_view(tracker),request=copy.deepcopy(d['request']),public=restore(policy_snapshot(policy.public)))
                for name in ('damage_memory','speed_memory','item_memory'):getattr(policy,name).start(tracker,d['request'])
                policy.damage_preprocess_ms=0.
            print(json.dumps(dict(completed_battles=len(sources),observations=len(rows))),flush=True)
    n=len(rows);base=sum(r['baseline_log_likelihood'] for r in rows)/max(1,n);weighted=sum(r['weighted_log_likelihood'] for r in rows)/max(1,n)
    report=dict(finished=True,heldout_battles=len(sources),observations=n,covered=sum(r['covered'] for r in rows),nonuniform_observations=sum(r['nonuniform'] for r in rows),baseline_mean_log_likelihood=base,weighted_mean_log_likelihood=weighted,mean_log_likelihood_delta=weighted-base,offline_gate_pass=n>0 and weighted>base,probability_floor=1e-12,comparator='same counts/reveals, speed, original/current item, conditional move and damage factors; only existing action likelihood differs',scope='confirmed active non-Illusion/non-Transform, sampled nuisance team fixed per observation; maximum2 observations per held-out battle',errors=errors,sources=sources,checkpoint_sha256=digest(ROOT/CHECKPOINT),hidden_truth_is_policy_input=False,journal_sha256=digest(journal))
    raw=[json.loads(s) for s in journal.read_text().splitlines()];b=sum(math.log(max(1e-12,r['baseline_true_probability'])) for r in raw)/max(1,len(raw));w=sum(math.log(max(1e-12,r['weighted_true_probability'])) for r in raw)/max(1,len(raw));assert abs(b-base)<1e-12 and abs(w-weighted)<1e-12
    atomic(out,report);atomic(out.with_suffix('.verification.json'),dict(verified=True,report_sha256=digest(out),journal_sha256=digest(journal),baseline_mean_log_likelihood=b,weighted_mean_log_likelihood=w,compute='offline only, no search/game allocation',offline_gate_pass=report['offline_gate_pass']));print(json.dumps({k:v for k,v in report.items() if k not in ('sources','errors')}),flush=True)

def request_active(request):return bool(request.get('active')) and not request.get('wait')
if __name__=='__main__':main()

"""Truth-separated identity/retained-PP audit of a public-only inference view."""
import argparse,collections,hashlib,json,subprocess,copy
from pathlib import Path
from cynthia.engine.identity_history_v7 import IdentityTracker,inference_view
from cynthia.engine.worlds import canonical
from cynthia.battle.tracker import Tracker,move_catalog,to_id
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic

SOURCES=['data/illusion_legal_moves_gen9.json','scripts/export_illusion_moves.cjs','scripts/audit_identity_history_holdout_v7.py','cynthia/engine/identity_history_v7.py','cynthia/engine/choice_context_v5.py','cynthia/engine/context_v4.py','cynthia/engine/mechanics.py','cynthia/engine/worlds.py','cynthia/battle/tracker.py','cynthia/client/worker.py','cynthia/beliefs/model.py','data/sets_gen9.json','data/dex_engine.json','data/dex_gen9.json','scripts/simulator.cjs','scripts/audit_frame.cjs']


def family(species):
    value=canonical(species)
    return 'greninja' if value=='greninjabond' else value


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,74],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]})
        trackers=[IdentityTracker('p1'),IdentityTracker('p2')];base=[Tracker('p1'),Tracker('p2')];offsets=[0,0];notes_seen=[0,0];prior_truth=None;prior_turn=None;policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
                for t in (tracker,base[i]):t.feed(delta);t.update_request(request)
                snapshot=tracker.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=base[i].snapshot():counts['core_snapshot_mismatches']+=1
                for note in tracker.identity_notes[notes_seen[i]:]:
                    counts['identity_proofs']+=1;sid_index=int(note['side'][-1])-1
                    if prior_truth is None or note['turn']!=prior_turn:
                        counts['unmatched_proof_timing']+=1
                        if len(examples)<10:examples.append({'kind':'proof_timing','note':note})
                        continue
                    actual_side=prior_truth['sides'][sid_index];actual=actual_side['pokemon'][actual_side['active_index']]
                    counts['oracle_checked_proofs']+=1
                    if family(actual['id'])!=family(note['species']):
                        counts['identity_contradictions']+=1
                        if len(examples)<10:examples.append({'kind':'identity','note':note,'actual':actual['id']})
                notes_seen[i]=len(tracker.identity_notes)
                if not tracker.identity_disabled:
                    inferred=inference_view(tracker);foe='p2' if tracker.own=='p1' else 'p1';side_index=int(foe[-1])-1;actual_side=truth['sides'][side_index];actual_by_name={p['name']:p for p in actual_side['pokemon']};real_active=actual_side['pokemon'][actual_side['active_index']]
                    certified={n['name'] for n in tracker.identity_notes if n['side']==foe}
                    for name in certified:
                        mon=inferred.sides[foe].pokemon.get(name);actual=actual_by_name.get(name)
                        if not mon or not actual or mon.transformed or family(mon.species)!=family(actual['id']):continue
                        if name==inferred.sides[foe].active and family(real_active['id'])!=family(mon.species):continue
                        old=base[i].sides[foe].pokemon.get(name)
                        if not old:continue
                        oracle_moves={m['id']:m for m in actual['moves']}
                        for move,entry in mon.moves.items():
                            if entry.get('pp') is None or move not in oracle_moves:continue
                            expected=oracle_moves[move]['pp'];projected=entry['pp'];baseline=old.moves.get(move,{}).get('pp')
                            if baseline is None:baseline=int(move_catalog().get(move,{}).get('pp',0)*8/5)
                            before=abs(baseline-expected);after=abs(projected-expected);counts['retained_pp_checks']+=1;counts['baseline_abs_pp_error']+=before;counts['inferred_abs_pp_error']+=after
                            if name==inferred.sides[foe].active:
                                counts['active_retained_pp_checks']+=1;counts['active_baseline_abs_pp_error']+=before;counts['active_inferred_abs_pp_error']+=after
                                if after<before:counts['active_pp_improvements']+=1
                            if after<before:counts['pp_improvements']+=1
                            if after>before:
                                counts['pp_regressions']+=1
                                if len(examples)<10:examples.append({'kind':'pp_regression','turn':tracker.turn,'name':name,'move':move,'baseline':baseline,'inferred':projected,'actual':expected})
                            if projected<expected and baseline>=expected:counts['new_pp_underestimates']+=1
                else:counts['unsupported_view_decisions']+=1
                if not request or request.get('wait'):continue
                decisions+=1;pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            prior_truth=truth;prior_turn=state['turn']
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=10000);p.add_argument('--start-seed',type=int,default=80000);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
    cal_path=ROOT/'runs/sets/identity_history_calibration_v7c/report.json';cal=json.loads(cal_path.read_text())
    if not cal['gate_pass'] or not all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in cal['source_hashes'].items()):raise RuntimeError('Frozen calibration prerequisite changed')
    calibration_seeds={json.loads(p.read_text())['seed']&65535 for p in cal_path.parent.glob('game_*.json')}
    settings.update(calibration_sha256=hashlib.sha256(cal_path.read_bytes()).hexdigest(),metric_note='Retained public-state PP and predeclared active subset; not a full native-projection claim')
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Holdout settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
    while n<a.decisions:
        seed=a.start_seed+len(rows);r=game(seed,a.decisions-n);atomic(out/f'game_{seed:05}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'decisions':n,'games':len(rows)}),flush=True)
    counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    seed_overlap={r['seed']&65535 for r in rows}&calibration_seeds
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());passed=not seed_overlap and n>=10000 and counts['oracle_checked_proofs']>=300 and not any(counts[k] for k in ('core_snapshot_mismatches','identity_contradictions','unmatched_proof_timing','pp_regressions','new_pp_underestimates')) and counts['pp_improvements']>0 and unchanged
    record={'seed_domains_disjoint':not seed_overlap,'calibration_sha256':settings['calibration_sha256'],'gate_pass':passed,'scope':'Public identity proof and retained PP only; does not clear complete belief/native-damage gates or imply playing strength','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:40]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

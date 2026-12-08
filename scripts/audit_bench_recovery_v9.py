"""Truth-separated interval audit for conditional public bench recovery."""
import argparse,collections,hashlib,json,subprocess
from pathlib import Path
from cynthia.engine.bench_recovery_v9 import RecoveryTracker,correct_bench_recovery
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.worlds import World
from cynthia.battle.tracker import Tracker
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic
from scripts.audit_identity_history_v7 import SOURCES as BASE_SOURCES,family
SOURCES=BASE_SOURCES+['scripts/audit_bench_recovery_v9.py','cynthia/engine/bench_recovery_v9.py']


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0;seen=set()
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,79],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]})
        trackers=[RecoveryTracker('p1'),RecoveryTracker('p2')];base=[Tracker('p1'),Tracker('p2')];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
                for t in (tracker,base[i]):t.feed(delta);t.update_request(request)
                snapshot=tracker.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=base[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not tracker.identity_disabled:
                    inferred=inference_view(tracker);foe='p2' if tracker.own=='p1' else 'p1';side=truth['sides'][1-i];actual_by_name={p['name']:p for p in side['pokemon']}
                    active_name=side['pokemon'][side['active_index']]['name']
                    for key,fact in tracker.public_mechanics.get('bench_recovery',{}).items():
                        if not key.startswith(foe+':'):continue
                        name=fact['name'];mon=inferred.sides[foe].pokemon.get(name);actual=actual_by_name.get(name)
                        if not mon or not actual or name==active_name or actual['hp']<=0:continue
                        if family(mon.species)!=family(actual['id']):
                            counts['identity_mismatches']+=1;continue
                        maximum=actual['maxhp'];low=(max(0,fact['hp']-1)*maximum)//fact['maxhp']+1;high=(fact['hp']*maximum)//fact['maxhp'];baseline=(low+high)//2
                        # Only the audit selects the true ability/maxhp hypothesis.
                        # The correction itself receives public memory and that sampled frame.
                        world=World({'sides':[{}, {'active_index':1,'pokemon':[{'name':name,'ability':actual['ability'],'hp':baseline,'maxhp':maximum},{'name':'audit-active','ability':'none','hp':1,'maxhp':1}]}]},0,{})
                        correct_bench_recovery(world,tracker);projected=world.frame['sides'][1]['pokemon'][0]
                        if not projected.get('bench_recovery_projected'):continue
                        counts['oracle_checked_projections']+=1;identity=(i,name,fact['turn'])
                        if identity not in seen:counts['distinct_switch_out_facts']+=1;seen.add(identity)
                        before=abs(baseline-actual['hp']);after=abs(projected['hp']-actual['hp']);counts['baseline_abs_hp_error']+=before;counts['projected_abs_hp_error']+=after
                        if after<before:counts['hp_improvements']+=1
                        if after>before:counts['hp_regressions']+=1
                        if not projected['hp_interval'][0]<=actual['hp']<=projected['hp_interval'][1]:
                            counts['interval_misses']+=1
                            if len(examples)<20:examples.append({'turn':tracker.turn,'name':name,'fact':fact,'projected':projected,'actual':actual})
                if not request or request.get('wait'):continue
                decisions+=1;pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=10000);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit source/settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
    while n<a.decisions:
        seed=a.start_seed+len(rows);r=game(seed,a.decisions-n);atomic(out/f'game_{seed:05}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'decisions':n,'games':len(rows)}),flush=True)
    counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    passed=n>=10000 and counts['distinct_switch_out_facts']>=50 and counts['hp_improvements']>0 and not any(counts[k] for k in ('core_snapshot_mismatches','identity_mismatches','hp_regressions','interval_misses')) and unchanged
    record={'gate_pass':passed,'scope':'True-ability conditional bench HP projection only; oracle maxhp/ability confined to audit hypothesis. Not complete mechanics or strength validation.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:40]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

"""Oracle-separated active-body Tera projection comparison across return switches."""
import argparse,collections,copy,hashlib,json,subprocess
from pathlib import Path
from cynthia.engine.tera_return_v11 import TeraReturnTracker,correct_public_tera
from cynthia.engine.bench_recovery_v9 import RecoveryTracker,correct_bench_recovery
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.choice_context_v5 import correct_choice
from cynthia.engine.context_v4 import correct_context
from cynthia.engine.mechanics import build_world
from cynthia.battle.tracker import Tracker,to_id
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic
from scripts.audit_identity_history_v7 import SOURCES as BASE_SOURCES
SOURCES=BASE_SOURCES+['scripts/audit_tera_return_v11.py','cynthia/engine/tera_return_v11.py','cynthia/engine/bench_recovery_v9.py']


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,81],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        teams=[]
        for side in state['fullState']['sides']:
            team=[]
            for mon in side['pokemon']:
                c=dict(mon['set']);c.update(species=to_id(c['species']),moves=[to_id(m) for m in c['moves']],item=to_id(c.get('item','')),ability=to_id(c['ability']),tera_type=c['teraType'])
                if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
                team.append(c)
            teams.append(team)
        old=[RecoveryTracker('p1'),RecoveryTracker('p2')];new=[TeraReturnTracker('p1'),TeraReturnTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
                for tracker in (old[i],new[i],plain[i]):tracker.feed(delta);tracker.update_request(request)
                snapshot=new[i].snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not request or request.get('wait'):continue
                decisions+=1;projected={}
                for kind,tracker in [('old',old[i]),('new',new[i])]:
                    try:
                        t=inference_view(tracker);world=correct_bench_recovery(correct_choice(correct_context(build_world(t,request,seed*100000+decisions,teams[1-i]),t),t),tracker)
                        if kind=='new':world=correct_public_tera(world,tracker)
                        projected[kind]=world
                    except ValueError as e:
                        counts[kind+'_unsupported_worlds']+=1
                        if len(examples)<10:examples.append({'kind':kind+'_unsupported','turn':new[i].turn,'error':str(e)})
                if 'new' in projected:
                    for k in (0,1):
                        actual_side=truth['sides'][i if k==0 else 1-i];actual=actual_side['pokemon'][actual_side['active_index']];side=projected['new'].frame['sides'][k];mon=side['pokemon'][side['active_index']]
                        sid=new[i].own if k==0 else ('p2' if new[i].own=='p1' else 'p1')
                        counts['new_team_spent_checks']+=1
                        if any(p.get('terastallized') for p in side['pokemon'])!=new[i].sides[sid].tera_used:counts['new_team_spent_errors']+=1
                        if actual['hp']==0:
                            counts['fainted_active_marker_checks']+=1
                            continue
                        counts['new_active_checks']+=1
                        error=bool(mon.get('terastallized'))!=bool(actual['terastallized']) or (bool(actual['terastallized']) and to_id(mon['tera_type'])!=to_id(actual['tera_type']))
                        if error:
                            counts['new_active_errors']+=1
                            if len(examples)<10:examples.append({'kind':'new_active','turn':new[i].turn,'actual':actual,'projected':mon})
                        if 'old' in projected:
                            old_side=projected['old'].frame['sides'][k];before=old_side['pokemon'][old_side['active_index']];old_error=bool(before.get('terastallized'))!=bool(actual['terastallized']) or (bool(actual['terastallized']) and to_id(before['tera_type'])!=to_id(actual['tera_type']))
                            counts['paired_active_checks']+=1;counts['old_active_errors']+=int(old_error)
                            if old_error and not error:counts['corrected_active_positions']+=1
                            if error and not old_error:counts['introduced_active_errors']+=1
                pending.append((i,policies[i].choose(new[i],request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
        counts['explicit_return_details']=sum(t.public_mechanics.get('tera_detail_restorations',0) for t in new)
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
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());passed=n>=10000 and counts['new_active_checks']>=18000 and counts['explicit_return_details']>=50 and counts['corrected_active_positions']>0 and not any(counts[k] for k in ('core_snapshot_mismatches','new_active_errors','introduced_active_errors','new_team_spent_errors')) and unchanged
    report={'gate_pass':passed,'scope':'Living active-body Tera flag/type plus preservation of public team Tera-spent encoding; fainted bookkeeping markers separately counted, with oracle original sets confined to audit. Unsupported worlds retained separately; full damage/identity/strength gates are not cleared.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:40]};atomic(out/'report.json',report);print(json.dumps({k:v for k,v in report.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

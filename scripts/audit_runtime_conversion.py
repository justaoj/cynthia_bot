"""Audit observable conversion against simulator truth, never used by a policy.

Each game is checkpointed. Original Tracker snapshots must remain identical to
MechanicsTracker snapshots after removing its separately named public memory.
"""
import argparse,collections,hashlib,json,subprocess,time
from pathlib import Path
from cynthia.battle.tracker import Tracker,to_id
from cynthia.engine.mechanics import MechanicsTracker,build_world,convert_mechanics
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic

SOURCES=['cynthia/engine/mechanics.py','cynthia/engine/floor.py','cynthia/engine/worlds.py','cynthia/engine/convert.py','cynthia/battle/tracker.py','scripts/audit_runtime_conversion.py','scripts/simulator.cjs','scripts/audit_frame.cjs']


def audit_game(seed,limit):
    counts=collections.Counter();mismatches=collections.Counter();examples=[];errors=[];decisions=0
    def check(field,actual,expected,context):
        counts[field]+=1
        if actual!=expected:
            mismatches[field]+=1
            if len(examples)<20:examples.append({'field':field,'actual':actual,'expected':expected,**context})
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,44],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});trackers=[MechanicsTracker('p1'),MechanicsTracker('p2')];old=[Tracker('p1'),Tracker('p2')];offsets=[0,0]
        policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                request=view['request'];delta=view['log'][offsets[i]:];offsets[i]=len(view['log'])
                for tracker in (trackers[i],old[i]):tracker.feed(delta);tracker.update_request(request)
                if not request or request.get('wait'):continue
                decisions+=1;context={'seed':seed,'turn':state['turn'],'side':i}
                snapshot=trackers[i].snapshot();snapshot.pop('public_mechanics');check('unchanged_core_tracker',snapshot,old[i].snapshot(),context)
                try:
                    world=build_world(trackers[i],request,seed*100000+decisions);native=convert_mechanics(world.frame)
                    ours=world.frame['sides'][0];oracle={p['name']:p for p in truth['sides'][i]['pokemon']}
                    for mon in ours['pokemon']:
                        if mon.get('name') not in oracle:continue
                        actual=oracle[mon['name']];ctx={**context,'name':mon['name']}
                        for field in ('hp','maxhp','stats','item','ability','level'):
                            if field=='maxhp' and actual['hp']==0:continue  # Fainted requests do not expose current max HP.
                            if field in {'stats','ability'} and mon.get('transformed_stats_sampled'):continue  # Copied hidden set is sampled, not observable.
                            check('own_'+field,mon[field],actual[field],ctx)
                    active=ours['pokemon'][ours['active_index']];real=oracle[active['name']];memo=trackers[i].public_mechanics['pokemon'].get('p'+str(i+1)+':'+active['name'],{})
                    if real['status']=='tox':check('own_toxic_count',ours.get('toxic_count',0),real['status_state'].get('stage',0),context)
                    if real['status']=='slp' and memo.get('rest'):check('own_rest_turns',active.get('rest_turns',0),real['status_state'].get('time',0),context)
                    slot=truth['sides'][i]['slot_conditions'][0];wish=slot.get('wish',{})
                    check('own_wish',list(ours.get('wish',(0,0))),[wish.get('duration',0),int(wish.get('wish',0))],context)
                    for mon in world.frame['sides'][1]['pokemon']:
                        if 'hp_interval' not in mon:continue
                        actual=next((p for p in truth['sides'][1-i]['pokemon'] if p['name']==mon.get('name')),None)
                        if actual:
                            low,high=mon['hp_interval'];check('foe_projection_inside_public_bin',low<=mon['hp']<=high,True,{**context,'name':mon['name']})
                except BaseException as error:
                    if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
                    mismatches['build_or_conversion_error']+=1
                    if len(errors)<3:errors.append({**context,'error':type(error).__name__+': '+str(error),'public_snapshot':json.loads(json.dumps(__import__('cynthia.client.worker',fromlist=['policy_snapshot']).policy_snapshot(trackers[i]),default=list)),'public_log':view['log'],'request':request})
                pending.append((i,policies[i].choose(trackers[i],request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'comparisons':dict(counts),'mismatches':dict(mismatches),'examples':examples,'errors':errors}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=10000);p.add_argument('--output',default='runs/engine/runtime_conversion_v1');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};config=out/'settings.json'
    settings={'decisions':a.decisions,'source_hashes':hashes}
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit provenance changed; use a new output')
    atomic(config,settings);rows=[json.loads(f.read_text()) for f in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows);seed=50000+len(rows);started=time.monotonic()
    while n<a.decisions:
        row=audit_game(seed,a.decisions-n);atomic(out/f'game_{seed:05}.json',row);rows.append(row);n+=row['decisions'];seed+=1;print(json.dumps({'decisions':n,'target':a.decisions,'games':len(rows)}),flush=True)
    counts=collections.Counter();mismatches=collections.Counter()
    for row in rows:counts.update(row['comparisons']);mismatches.update(row['mismatches'])
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    result={'decisions':n,'games':len(rows),'comparisons':dict(counts),'mismatches':dict(mismatches),'mismatch_total':sum(mismatches.values()),'source_unchanged':unchanged,'conversion_gate_pass':n>=10000 and not mismatches and unchanged,'native_damage_gate':'FAILED; separate 10000-position damage audit remains required','source_hashes':hashes,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'seconds_this_attempt':time.monotonic()-started,'examples':[x for r in rows for x in r['examples']][:40]}
    atomic(out/'report.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()

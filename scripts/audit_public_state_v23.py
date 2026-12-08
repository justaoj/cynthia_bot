"""Additional own/public state conversion checks; no truth reaches the policy."""
import argparse,collections,hashlib,json,subprocess
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
from cynthia.engine.context_v4 import convert_context
from cynthia.engine.convert import CONDITIONS,STATUS
from cynthia.eval.simulator import ROOT,Simulator
from cynthia.eval.policies import Policy
from cynthia.client.worker import policy_snapshot
from scripts.audit_live_pressure_v17 import SOURCES


def game(seed,limit):
 counts=collections.Counter();errors=[];decisions=0
 def check(field,actual,expected,context):
  counts[field]+=1
  if actual!=expected and len(errors)<10:errors.append({'field':field,'actual':actual,'expected':expected,**context})
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,93],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});trackers=[LivePressureMovesTracker('p1'),LivePressureMovesTracker('p2')];memories=[LivePressureMovesFloor(5,1,seed=seed*2+i) for i in range(2)];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];offsets=[0,0]
  while not state['ended'] and decisions<limit:
   truth=sim.call(op='frame');pending=[]
   for i,view in enumerate(state['views']):
    t=trackers[i];m=memories[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];m.observe_public(delta);t.feed(delta);t.update_request(request)
    if not request or request.get('wait'):continue
    decisions+=1;context={'seed':seed,'turn':t.turn,'side':i}
    try:
     world=m.build_world(t,request,seed*100000+decisions);native=convert_context(world.frame);counts['constructed_worlds']+=1;own=world.frame['sides'][0];oracle={p['name']:p for p in truth['sides'][i]['pokemon']}
     for j,mon in enumerate(own['pokemon']):
      if mon.get('name') not in oracle:continue
      real=oracle[mon['name']];raw=t.sides[t.own].pokemon[mon['name']];ctx={**context,'name':mon['name']}
      if raw.transformed:counts['sampled_transform_exclusions']+=1;continue
      for field in ('types','base_types','base_ability'):check('own_'+field,mon[field],real[field],ctx)
      # Both raw fnt and empty status map to native none for a fainted combatant.
      check('own_native_status',native.side_one.pokemon[j].status,STATUS[real['status']],ctx)
      check('own_boosts',{k:mon['boosts'].get(k,0) for k in real['boosts']},real['boosts'],ctx)
      # Existing converter explicitly marks a fainted slot to encode spent side Tera.
      if real['hp']==0 and mon['terastallized'] and not real['terastallized']:counts['fainted_tera_marker_exclusions']+=1
      else:check('own_active_tera' if j==own['active_index'] else 'own_bench_tera',bool(mon['terastallized']),bool(real['terastallized']),ctx)
      actual_pp={x.id:x.pp for x in native.side_one.pokemon[j].moves if x.id!='none'};expected_pp={x['id']:x['pp'] for x in real['moves']}
      if set(actual_pp)==set(expected_pp):check('own_native_pp',actual_pp,expected_pp,ctx)
      else:counts['request_move_replacement_exclusions']+=1
     for field in ('weather','terrain','trickroom'):check('public_'+field,world.frame[field],truth[field],context)
     for condition in ('weather','terrain','trickroom'):
      if truth[condition]:check('public_'+condition+'_duration',world.frame[condition+'_turns'],truth[condition+'_turns'],context)
     for field,data in own['conditions'].items():
      real=truth['sides'][i]['conditions'].get(field,{})
      if field in ('spikes','toxicspikes'):check('own_'+field+'_layers',data['layers'],real.get('layers',1),context)
      if field in ('reflect','lightscreen','auroraveil','tailwind'):check('own_'+field+'_duration',data['duration'],real.get('duration'),context)
     if errors:
      for e in errors:e.update(public_log=view['log'],request=request,world=world.frame,public_snapshot=policy_snapshot(t))
      break
    except ValueError as error:
     counts['construction_errors']+=1
     if len(errors)<10:errors.append({**context,'field':'construction','error':str(error),'public_log':view['log'],'request':request,'public_snapshot':policy_snapshot(t)})
     break
    pending.append((i,policies[i].choose(t,request)))
   if errors:break
   if not pending:raise RuntimeError('No runnable request')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command)
 return json.loads(json.dumps({'seed':seed,'decisions':decisions,'counts':dict(counts),'errors':errors},default=list))


def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,default=270000);p.add_argument('--decisions',type=int,default=10000);p.add_argument('--output',default='runs/engine/public_state_v23e');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);paths=list(dict.fromkeys(SOURCES+['scripts/audit_public_state_v23.py']));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit settings/source changed')
 atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
 while n<a.decisions and not any(r['errors'] for r in rows):
  r=game(a.start_seed+len(rows),a.decisions-n);atomic(out/f'game_{r["seed"]:06}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'games':len(rows),'decisions':n,'errors':len(r['errors'])}),flush=True)
 counts=collections.Counter()
 for r in rows:counts.update(r['counts'])
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());record={'gate_pass':n>=a.decisions and not any(r['errors'] for r in rows) and unchanged,'scope':'Additional sampled-world own/public conversion diagnostics only; no native damage or strength pass. Stops at first mismatch, with public-only reproduction.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'errors':[e for r in rows for e in r['errors']][:10]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','errors')},indent=2))

if __name__=='__main__':main()

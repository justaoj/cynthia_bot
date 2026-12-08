"""Joint original-role and native PP projection audit; truth is labels only."""
import argparse,collections,copy,hashlib,json,math,subprocess
from pathlib import Path
from cynthia.battle.tracker import Tracker,to_id
from cynthia.client.worker import restore,policy_snapshot
from cynthia.data.collect import atomic
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker as ConditionalMovesTracker
from cynthia.engine.conditional_moves_v16 import move_facts,move_entries,project_move_pp
from cynthia.engine.conditional_origins_v15 import ConditionalOriginFloor,origin_facts
from cynthia.engine.conditional_items_v14 import finish_conditional_world,family
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.mechanics import prepare_tracker,build_world
from cynthia.engine.worlds import priors,canonical,effective_mon
from cynthia.engine.context_v4 import convert_context
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from scripts.audit_conditional_origins_v15b import SOURCES as ORIGIN_SOURCES,key,label_for_fact
SOURCES=ORIGIN_SOURCES+['cynthia/engine/conditional_moves_v16.py','scripts/audit_live_pressure_v17.py','cynthia/engine/live_pressure_v17.py','cynthia/engine/convert.py']
ERRORS=('introduced_projection_failures','core_snapshot_mismatches','worker_fact_mismatches','identity_errors','missing_role_labels','baseline_zero_support','new_zero_support','posterior_regressions','new_pp_errors','pp_regressions','native_pp_errors','illusion_passthrough_errors')


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0;before_ll=after_ll=0.;seen=[set(),set()]
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,87],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        teams=[]
        for side in state['fullState']['sides']:
            team=[]
            for mon in side['pokemon']:
                c=dict(mon['set']);c.update(species=canonical(c['species']),moves=[to_id(m) for m in c['moves']],item=to_id(c.get('item','')),ability=to_id(c['ability']),tera_type=c['teraType'])
                if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
                team.append(c)
            teams.append(team)
        trackers=[ConditionalMovesTracker('p1'),ConditionalMovesTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];memories=[ConditionalOriginFloor(5,1,seed=seed*2+i) for i in range(2)];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                t=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];memory=memories[i];memory.observe_public(delta)
                for tracker in (t,plain[i]):tracker.feed(delta);tracker.update_request(request)
                snapshot=t.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not request or request.get('wait'):continue
                decisions+=1;memory.speed_memory.start(t,request);memory.item_memory.start(t,request);facts=move_facts(t,teams[1-i]);counts['worker_fact_roundtrips']+=1
                if facts!=move_facts(restore(policy_snapshot(t)),teams[1-i]):counts['worker_fact_mismatches']+=1
                projected=inference_view(t);prepared,_=prepare_tracker(projected,seed);foe='p2' if t.own=='p1' else 'p1';side=prepared.sides[foe];origins=origin_facts(t,teams[1-i])
                for name,fact in facts.items():
                    if fact['unsupported_body'] or not fact['moves']:continue
                    label=label_for_fact(fact,teams[1-i])
                    if not label or name not in side.pokemon:counts['identity_errors']+=1;continue
                    species=label['species'];mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
                    if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
                    evidence=original_set_evidence(conditional,foe,name);origin=origins.get(name);speed=memory.speed_memory.history.get(species,[]);items=memory.item_memory.history.get(species,[])
                    signature=(name,tuple(sorted(fact['moves'])),tuple(sorted(evidence.moves)),evidence.item,evidence.ability,evidence.tera_type,origin['item'] if origin else None,len(speed),len(items))
                    if signature in seen[i]:continue
                    seen[i].add(signature);counts['role_facts']+=1
                    if not any(key(c)==key(label) for c in priors().data['species'].get(species,{}).get('sets',[])):counts['missing_role_labels']+=1;continue
                    base,entries=move_entries(species,evidence,fact,speed,items,origin);total=sum(w for c,w in base);before=sum(w for c,w in base if key(c)==key(label))/max(1e-300,total);after=sum(w for c,w in entries if key(c)==key(label));counts['supported_role_facts']+=1
                    if before<=0:counts['baseline_zero_support']+=1
                    if after<=0:counts['new_zero_support']+=1
                    if after+1e-12<before:counts['posterior_regressions']+=1
                    if after>before+1e-12:counts['informative_role_facts']+=1
                    before_ll+=math.log(max(1e-300,before));after_ll+=math.log(max(1e-300,after))
                    if after<=0 and len(examples)<10:examples.append({'kind':'role','turn':t.turn,'name':name,'fact':fact,'label':label,'evidence':repr(evidence)})
                try:
                    stage='baseline_world';old=finish_conditional_world(build_world(projected,request,seed*100000+decisions,teams[1-i]),t,projected);stage='new_projection';new=copy.deepcopy(old);project_move_pp(new,t)
                    if any(c['ability']=='illusion' for c in teams[1-i]):
                        counts['illusion_passthrough_checks']+=1
                        if old.frame!=new.frame:counts['illusion_passthrough_errors']+=1
                    stage='baseline_native';native_old=convert_context(old.frame);stage='new_native';native_new=convert_context(new.frame);stage='comparison';oracle={p['name']:p for p in truth['sides'][1-i]['pokemon']}
                    for slot,mon in enumerate(new.frame['sides'][1]['pokemon']):
                        fact=facts.get(mon.get('name'));actual=oracle.get(mon.get('name'))
                        if not fact or fact['unsupported_body']:continue
                        if not actual or family(mon['id'])!=family(actual['id']):counts['identity_errors']+=1;continue
                        actual_moves={m['id']:m['pp'] for m in actual['moves']};baseline={m['id']:m['pp'] for m in old.frame['sides'][1]['pokemon'][slot]['moves']};native_moves={m.id:m.pp for m in native_new.side_two.pokemon[slot].moves}
                        for move,entry in fact['moves'].items():
                            if entry['pp'] is None:continue
                            expected=actual_moves.get(move);after=next((m['pp'] for m in mon['moves'] if m['id']==move),None);before=baseline.get(move)
                            counts['known_pp_checks']+=1
                            if expected is None or after!=expected:
                                counts['new_pp_errors']+=1
                                if len(examples)<10:examples.append({'kind':'pp','turn':t.turn,'name':mon['name'],'move':move,'before':before,'after':after,'expected':expected})
                            if expected is not None:
                                counts['baseline_abs_pp_error']+=abs((before or 0)-expected);counts['new_abs_pp_error']+=abs((after or 0)-expected)
                                if after==expected and before!=expected:counts['corrected_pp_projections']+=1
                                if before==expected and after!=expected:counts['pp_regressions']+=1
                            counts['native_pp_checks']+=1
                            if native_moves.get(move)!=after:counts['native_pp_errors']+=1
                except ValueError as error:
                    counts['unsupported_worlds']+=1;counts['unsupported_'+stage]+=1
                    if stage not in {'baseline_world','baseline_native'}:counts['introduced_projection_failures']+=1
                    if len(examples)<10:examples.append({'kind':'unsupported','turn':t.turn,'error':str(error)})
                pending.append((i,policies[i].choose(t,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'baseline_ll':before_ll,'conditional_ll':after_ll,'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=20000);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};settings={**vars(a),'source_hashes':hashes,'minimum_supported_role_facts':300,'minimum_informative_role_facts':10,'maximum_decisions':50000};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit source/settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows);counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    while (n<a.decisions or counts['supported_role_facts']<300 or counts['informative_role_facts']<10) and n<50000 and not any(counts[k] for k in ERRORS):
        seed=a.start_seed+len(rows);r=game(seed,50000-n);atomic(out/f'game_{seed:06}.json',r);rows.append(r);n+=r['decisions'];counts.update(r['counts']);print(json.dumps({'decisions':n,'games':len(rows),'supported_roles':counts['supported_role_facts'],'informative_roles':counts['informative_role_facts']}),flush=True)
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());before=sum(r['baseline_ll'] for r in rows);after=sum(r['conditional_ll'] for r in rows);denom=max(1,counts['supported_role_facts']);passed=n>=a.decisions and counts['supported_role_facts']>=300 and counts['informative_role_facts']>=10 and counts['known_pp_checks']>=10000 and counts['corrected_pp_projections']>0 and not any(counts[k] for k in ERRORS) and after>before and unchanged
    report={'gate_pass':passed,'scope':'Conditional original move posterior and frame/native PP consistency only. Original teams and truth confined to audit hypotheses/labels. No complete belief, native damage or strength pass.','games':len(rows),'decisions':n,'counts':dict(counts),'baseline_mean_ll':before/denom,'conditional_mean_ll':after/denom,'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:30]};atomic(out/'report.json',report);print(json.dumps({k:v for k,v in report.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

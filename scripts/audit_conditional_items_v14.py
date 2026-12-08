"""Oracle-separated current-item audit conditional on a no-Illusion team.

Only this audit supplies original teams. Runtime projection sees a sampled team,
public item history and our ordinary private request; it accepts no truth label.
"""
import argparse,collections,copy,hashlib,json,subprocess
from pathlib import Path
from cynthia.engine.conditional_items_v14 import ConditionalItemTracker,finish_conditional_world,project_current_items
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.tera_return_v11 import correct_public_tera
from cynthia.engine.bench_recovery_v9 import correct_bench_recovery
from cynthia.engine.context_v4 import correct_context
from cynthia.engine.choice_context_v5 import correct_choice,CHOICE_ITEMS
from cynthia.engine.mechanics import build_world
from cynthia.battle.tracker import Tracker,to_id
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic
from scripts.audit_tera_return_v11 import SOURCES as TERA_SOURCES
SOURCES=TERA_SOURCES+['scripts/audit_conditional_items_v14.py','cynthia/engine/conditional_items_v14.py','cynthia/engine/bayes_evidence.py','cynthia/engine/original_item_evidence.py','cynthia/engine/speed_evidence.py']


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0;corrected_facts=set()
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,84],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        teams=[]
        for side in state['fullState']['sides']:
            team=[]
            for mon in side['pokemon']:
                c=dict(mon['set']);c.update(species=to_id(c['species']),moves=[to_id(m) for m in c['moves']],item=to_id(c.get('item','')),ability=to_id(c['ability']),tera_type=c['teraType'])
                if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
                team.append(c)
            teams.append(team)
        trackers=[ConditionalItemTracker('p1'),ConditionalItemTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
                for t in (tracker,plain[i]):t.feed(delta);t.update_request(request)
                snapshot=tracker.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not request or request.get('wait'):continue
                decisions+=1
                try:
                    projected=inference_view(tracker);base=build_world(projected,request,seed*100000+decisions,teams[1-i])
                    if any(c['ability']=='illusion' for c in teams[1-i]):
                        before=[m.get('item') for m in base.frame['sides'][1]['pokemon']];project_current_items(base,tracker);counts['illusion_passthrough_checks']+=1
                        if before!=[m.get('item') for m in base.frame['sides'][1]['pokemon']]:counts['illusion_passthrough_errors']+=1
                    else:
                        old=correct_public_tera(correct_bench_recovery(correct_choice(correct_context(copy.deepcopy(base),projected),projected),tracker),tracker)
                        new=finish_conditional_world(copy.deepcopy(base),tracker,projected);oracle={p['name']:p for p in truth['sides'][1-i]['pokemon']};old_by_name={m.get('name'):m for m in old.frame['sides'][1]['pokemon']}
                        if tracker.conditional_items_disabled:counts['disabled_hypothesis_decisions']+=1
                        for mon in new.frame['sides'][1]['pokemon']:
                            fact=mon.get('conditional_item_projection');actual=oracle.get(mon.get('name'))
                            if not fact:continue
                            if actual is None:counts['unmatched_projected_identity']+=1;continue
                            counts['known_current_item_checks']+=1;before=old_by_name[mon['name']].get('item') or '';after=mon.get('item') or '';expected=actual['item'] or ''
                            old_error=before!=expected;error=after!=expected;counts['old_item_errors']+=int(old_error);counts['new_item_errors']+=int(error)
                            if error and not old_error:counts['introduced_item_errors']+=1
                            if old_error and not error:
                                counts['corrected_item_projections']+=1;corrected_facts.add((i,mon['name'],fact['version']))
                            if error and len(examples)<10:examples.append({'turn':tracker.turn,'name':mon['name'],'fact':fact,'expected':expected,'projected':after})
                        side=new.frame['sides'][1];active=side['pokemon'][side['active_index']]
                        if active.get('choice_lock_projected') and active.get('item') not in CHOICE_ITEMS:counts['invalid_choice_projection']+=1
                        for side in new.frame['sides']:
                            active=side['pokemon'][side['active_index']]
                            if active.get('item') and active.get('volatiles',{}).get('unburden',{}).get('public_lifecycle'):counts['invalid_unburden_projection']+=1
                except ValueError as error:
                    counts['unsupported_worlds']+=1
                    if len(examples)<10:examples.append({'turn':tracker.turn,'kind':'unsupported','error':str(error)})
                pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    counts['distinct_corrected_facts']=len(corrected_facts)
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=20000);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};settings={**vars(a),'source_hashes':hashes,'minimum_distinct_corrections':10,'maximum_decisions':max(a.decisions,50000)};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit source/settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
    while (n<a.decisions or sum(r['counts'].get('distinct_corrected_facts',0) for r in rows)<10) and n<settings['maximum_decisions']:
        seed=a.start_seed+len(rows);limit=settings['maximum_decisions']-n;r=game(seed,limit);atomic(out/f'game_{seed:05}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'decisions':n,'games':len(rows),'distinct_corrections':sum(r['counts'].get('distinct_corrected_facts',0) for r in rows)}),flush=True)
    counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());passed=n>=a.decisions and counts['known_current_item_checks']>=300 and counts['distinct_corrected_facts']>=10 and not any(counts[k] for k in ('core_snapshot_mismatches','new_item_errors','introduced_item_errors','unmatched_projected_identity','illusion_passthrough_errors','invalid_choice_projection','invalid_unburden_projection')) and unchanged
    report={'gate_pass':passed,'scope':'Current-item and derived root restriction projection conditional on a no-Illusion opposing team; original sets/truth confined to audit hypotheses/labels. Does not validate team-hypothesis probabilities, complete beliefs, native damage or strength.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:40]};atomic(out/'report.json',report);print(json.dumps({k:v for k,v in report.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

"""Diagnostic only: retained PP under a true no-Illusion team hypothesis.

No candidate or default changes. Original team labels select the hypothesis in
this audit only. Runtime no-Illusion shadow uses public text and own requests.
"""
import argparse,collections,hashlib,json,subprocess
from pathlib import Path
from cynthia.engine.conditional_origins_v15 import ConditionalOriginTracker
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.conditional_items_v14 import family
from cynthia.battle.tracker import Tracker,move_catalog,to_id
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic
from scripts.audit_conditional_origins_v15b import SOURCES as ORIGIN_SOURCES
SOURCES=ORIGIN_SOURCES+['scripts/audit_conditional_history_diagnostic_v16.py']


def game(seed,limit):
    counts=collections.Counter();examples=[];decisions=0
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,86],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        eligible=[not any(to_id(p['set']['ability'])=='illusion' for p in side['pokemon']) for side in state['fullState']['sides']]
        trackers=[ConditionalOriginTracker('p1'),ConditionalOriginTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            truth=sim.call(op='frame');pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
                for t in (tracker,plain[i]):t.feed(delta);t.update_request(request)
                snapshot=tracker.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
                if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
                if not request or request.get('wait'):continue
                decisions+=1
                if eligible[1-i] and not tracker.conditional_items_disabled and not tracker.identity_disabled:
                    counts['eligible_conditional_decisions']+=1;foe='p2' if tracker.own=='p1' else 'p1';old=inference_view(tracker);side=tracker.no_illusion.sides[foe];actuals={p['name']:p for p in truth['sides'][1-i]['pokemon']}
                    for name,mon in side.pokemon.items():
                        actual=actuals.get(name)
                        if not actual or family(mon.species)!=family(actual['id']):
                            counts['identity_errors']+=1
                            if len(examples)<10:examples.append({'kind':'identity','name':name,'species':mon.species,'actual':actual['id'] if actual else None})
                            continue
                        if mon.transformed:continue
                        old_mon=old.sides[foe].pokemon.get(name);oracle={m['id']:m for m in actual['moves']}
                        for move,entry in mon.moves.items():
                            if entry.get('pp') is None or move not in oracle:continue
                            expected=oracle[move]['pp'];after=entry['pp'];before=old_mon.moves.get(move,{}).get('pp') if old_mon else None
                            if before is None:before=int(move_catalog().get(move,{}).get('pp',0)*8/5)
                            counts['pp_checks']+=1;counts['baseline_abs_pp_error']+=abs(before-expected);counts['conditional_abs_pp_error']+=abs(after-expected)
                            if after!=expected:counts['conditional_pp_errors']+=1
                            if abs(after-expected)<abs(before-expected):counts['additional_pp_improvements']+=1
                            if abs(after-expected)>abs(before-expected):
                                counts['pp_regressions']+=1
                                if len(examples)<10:examples.append({'kind':'pp','turn':tracker.turn,'name':name,'move':move,'before':before,'after':after,'expected':expected})
                pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=10000);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Diagnostic source/settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
    while n<a.decisions:
        seed=a.start_seed+len(rows);r=game(seed,a.decisions-n);atomic(out/f'game_{seed:06}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'decisions':n,'games':len(rows)}),flush=True)
    counts=collections.Counter()
    for r in rows:counts.update(r['counts'])
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());passed=n>=10000 and counts['additional_pp_improvements']>0 and not any(counts[k] for k in ('core_snapshot_mismatches','identity_errors','conditional_pp_errors','pp_regressions')) and unchanged
    report={'diagnostic_pass':passed,'no_runtime_change':True,'scope':'Conditional retained PP diagnostic only; no native/root projection, candidate adoption or strength claim. Team labels select audit eligibility only.','games':len(rows),'decisions':n,'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:30]};atomic(out/'report.json',report);print(json.dumps({k:v for k,v in report.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

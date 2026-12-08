"""Diagnostic native root move availability against private simulator requests.

Oracle starting sets are injected only in this diagnostic to isolate public
state conversion from set uncertainty. No truth enters a runtime policy.
"""
import argparse,collections,copy,hashlib,json,subprocess,time
from pathlib import Path
import poke_engine
from poke_engine import monte_carlo_tree_search
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import to_id
from cynthia.engine.choice_context_v5 import correct_choice
from cynthia.engine.identity_history_v7 import IdentityTracker,inference_view
from cynthia.engine.context_v4 import correct_context,convert_context
from cynthia.engine.mechanics import build_world
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from cynthia.data.collect import atomic

SOURCES=['scripts/audit_root_options_identity_v7.py','cynthia/engine/identity_history_v7.py','data/illusion_legal_moves_gen9.json','scripts/export_illusion_moves.cjs','cynthia/engine/choice_context_v5.py','cynthia/engine/context_v4.py','cynthia/engine/mechanics.py','cynthia/engine/worlds.py','cynthia/engine/convert.py','cynthia/battle/tracker.py','cynthia/battle/actions.py','scripts/simulator.cjs','data/sets_gen9.json','data/dex_engine.json']


def game(seed,limit):
    counts=collections.Counter();reasons=collections.Counter();examples=[];decisions=0
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,2026,1207,73],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
        teams=[]
        for side in state['fullState']['sides']:
            team=[]
            for mon in side['pokemon']:
                c=dict(mon['set']);c.update(species=to_id(c['species']),moves=[to_id(m) for m in c['moves']],item=to_id(c.get('item','')),ability=to_id(c['ability']),tera_type=c['teraType'])
                if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
                team.append(c)
            teams.append(team)
        trackers=[IdentityTracker('p1'),IdentityTracker('p2')];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
        while not state['ended'] and decisions<limit:
            pending=[]
            for i,view in enumerate(state['views']):
                tracker=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);tracker.feed(delta);tracker.update_request(view['request']);request=view['request']
                if not request or request.get('wait'):continue
                decisions+=1
                if all(v['request'] and v['request'].get('active') and not v['request'].get('wait') for v in state['views']):
                    try:
                        projected_tracker=inference_view(tracker)
                        world=correct_choice(correct_context(build_world(projected_tracker,request,seed*100000+decisions,teams[1-i]),projected_tracker),projected_tracker)
                        native=convert_context(world.frame);result=monte_carlo_tree_search(native,iterations=1,threads=1)
                        for projected_index,side_result in enumerate((result.side_one,result.side_two)):
                            actual_index=i if projected_index==0 else 1-i
                            actual_request=state['views'][actual_index]['request']
                            expected={a.move_id+('-tera' if 'terastallize' in a.command else '') for a in legal_actions(actual_request) if a.command.startswith('move ')}
                            observed={m.move_choice for m in side_result if not m.move_choice.startswith('switch ')}
                            if observed=={'No Move'} and expected=={'recharge'}:observed={'recharge'}
                            kind='own_private' if projected_index==0 else 'foe_public_with_oracle_set';counts[kind+'_checks']+=1
                            if observed==expected:counts[kind+'_matches']+=1
                            else:
                                raw=world.frame['sides'][projected_index];mon=raw['pokemon'][raw['active_index']];missing=sorted(expected-observed);extra=sorted(observed-expected)
                                actual_moves=actual_request['active'][0]['moves']
                                if len(actual_moves)==1 and actual_moves[0]['id'] in {'outrage','thrash','petaldance'}:reasons['public_rampage_lock']+=1
                                if any(m.get('pp')==0 and m['id'] in {x.removesuffix('-tera') for x in extra} for m in actual_moves):reasons['pp_projection_or_identity_history']+=1
                                for key in mon.get('volatiles',{}):reasons[key]+=1
                                if mon.get('choice_lock_projected'):reasons['choice_projected']+=1
                                if len(examples)<20:examples.append({'seed':seed,'turn':tracker.turn,'view':i,'side':kind,'species':mon['id'],'item':mon['item'],'volatiles':mon.get('volatiles',{}),'missing':missing,'extra':extra,'public_mechanics':copy.deepcopy(tracker.public_mechanics),'projected_moves':copy.deepcopy(mon['moves']),'actual_private_moves':copy.deepcopy(actual_moves),'actual_active_details':next((p['details'] for p in actual_request['side']['pokemon'] if p.get('active')),None)})
                    except BaseException as error:
                        if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
                        counts['conversion_or_search_errors']+=1
                        if len(examples)<20:examples.append({'seed':seed,'turn':tracker.turn,'error':type(error).__name__+': '+str(error)})
                pending.append((i,policies[i].choose(tracker,request)))
            if not pending:raise RuntimeError('No runnable request')
            for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
            if choices>5000:raise RuntimeError('Choice cap')
    return {'seed':seed,'decisions':decisions,'counts':dict(counts),'mismatch_contexts':dict(reasons),'examples':examples}


def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=10000);p.add_argument('--start-seed',type=int,default=75000);p.add_argument('--output',required=True);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));paths=SOURCES+[str(package/'__init__.py'),str(binary)];hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};settings={**vars(a),'source_hashes':hashes};config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Diagnostic settings changed')
    atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows)
    while n<a.decisions:
        seed=a.start_seed+len(rows);r=game(seed,a.decisions-n);atomic(out/f'game_{seed:05}.json',r);rows.append(r);n+=r['decisions'];print(json.dumps({'decisions':n,'games':len(rows)}),flush=True)
    counts=collections.Counter();reasons=collections.Counter()
    for r in rows:counts.update(r['counts']);reasons.update(r['mismatch_contexts'])
    result={'diagnostic_only':True,'native_damage_gate':'FAILED; this audit does not clear or replace it','decisions':n,'games':len(rows),'counts':dict(counts),'mismatch_contexts':dict(reasons),'examples':[e for r in rows for e in r['examples']][:100],'source_hashes':hashes,'source_unchanged':all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items()),'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'snapshot_note':'Occurrence-time copied context; hardened public identity/history view. Same seeds and random choices as v2 enable comparison of native root availability, independent of strategic strength.',
            'oracle_scope':'Only this diagnostic receives original opponent sets/private requests. Candidate runtime modules remain frozen and public-only.'};atomic(out/'report.json',result);print(json.dumps({k:v for k,v in result.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()

"""Exercise the production spawned initializer without loading another bot."""
import argparse,json,multiprocessing
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor


def main():
    p=argparse.ArgumentParser();p.add_argument('--target',default='runs/engine/versions/struggle_pr29');p.add_argument('--output',required=True);a=p.parse_args()
    # Imports that load the parent's engine stay inside main: spawn must select
    # its own pinned engine in the initializer before any native import.
    import poke_engine
    from cynthia.client.pinned_initializer import initialize,package_identity
    from cynthia.client.worker import policy_snapshot,choose_result
    from cynthia.engine.mechanics import MechanicsTracker
    from cynthia.eval.simulator import Simulator,ROOT
    from cynthia.battle.actions import legal_actions
    parent=package_identity(Path(poke_engine.__file__).parent);target=str((ROOT/a.target).resolve());expected=package_identity(Path(target)/'poke_engine');results=[]
    for kind in ['mechanics','stratified','speed','bayes','contextbayes']:
        with Simulator() as sim:
            state=sim.call(op='init',seed=[444,0,7,6],p1={'seed':[444,0,2026,1]},p2={'seed':[444,0,2026,2]});view=state['views'][0]
            from cynthia.engine.context_v4 import ContextTracker
            tracker=(ContextTracker if kind=='contextbayes' else MechanicsTracker)('p1');tracker.feed(view['log']);tracker.update_request(view['request']);snapshot=policy_snapshot(tracker);snapshot.update(policy_episode='one',policy_public_delta=view['log'])
            with ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn'),initializer=initialize,initargs=(kind,0,None,{'budget_ms':10,'worlds':1},target)) as pool:
                result=pool.submit(choose_result,snapshot,view['request']).result(timeout=30)
            assert result['command'] in {a.command for a in legal_actions(view['request'])}
            assert result['diagnostics']['native_identity']==expected
            assert package_identity(Path(poke_engine.__file__).parent)==parent
            results.append({'kind':kind,'legal':True,'native_identity':result['diagnostics']['native_identity']})
    record={'passed':True,'parent_identity':parent,'target_identity':expected,'parent_environment_unchanged':True,'results':results};Path(a.output).write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))

if __name__=='__main__':main()

"""Separate simultaneous-choice evaluation protocol; policy code stays unchanged.

Both independent public/private views are updated before either choice is
submitted. Each bot keeps its one existing native worker and one native thread.
"""
import time
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
from scripts import evaluate as base

def choose_batch(executor,policies,trackers,ready,times,diagnostics,concurrency):
    def choose(i,request):
        with concurrency['lock']:
            concurrency['active']+=1;concurrency['peak']=max(concurrency['peak'],concurrency['active'])
        try:
            start=time.perf_counter();action=policies[i].choose(trackers[i],request);seconds=time.perf_counter()-start
            diag=dict(getattr(policies[i],'last_diagnostics',{}));return i,action,seconds,diag
        finally:
            with concurrency['lock']:concurrency['active']-=1
    started=time.perf_counter()
    futures=[executor.submit(choose,i,request) for i,request in ready]
    completed=[future.result() for future in futures]
    if len(ready)==2:
        concurrency['paired_batches']+=1;concurrency['paired_batch_wall_seconds']+=time.perf_counter()-started;concurrency['paired_agent_seconds']+=sum(x[2] for x in completed)
    for i,action,seconds,diag in completed:
        times[i].append(seconds)
        if hasattr(policies[i],'last_diagnostics'):diagnostics[i].append(diag)
    return [(i,action) for i,action,seconds,diag in completed]

def game(task):
    seed,swap,one,two=task
    policies=[base.make_policy(two if swap else one,seed*2),base.make_policy(one if swap else two,seed*2+1)]
    trackers=[base.Tracker('p1'),base.Tracker('p2')];offsets=[0,0];times=[[],[]];diagnostics=[[],[]]
    # Fixed team seeds and battle seed; agents alone exchange sides in the second game.
    first={'seed':[seed&65535,(seed>>16)&65535,2026,1]}
    second={'seed':[seed&65535,(seed>>16)&65535,2026,2]}
    result={'seed':seed,'swap':swap,'winner':None,'turns':0,'crashes':0,'timeouts':0,'decision_seconds':[]}
    concurrency={'active':0,'peak':0,'lock':Lock(),'paired_batches':0,'paired_batch_wall_seconds':0.,'paired_agent_seconds':0.}
    try:
        with base.Simulator() as sim, ThreadPoolExecutor(max_workers=2) as executor:
            state=sim.call(op='init',seed=[seed&65535,(seed>>16)&65535,7,6],p1=first,p2=second)
            choices=0
            while not state['ended']:
                if choices>5000:raise TimeoutError('5000-choice limit')
                ready=[]
                for i,view in enumerate(state['views']):
                    request=view['request']
                    delta=view['log'][offsets[i]:]
                    if hasattr(policies[i],'observe_public'):policies[i].observe_public(delta,trackers[i].own)
                    trackers[i].feed(delta);offsets[i]=len(view['log'])
                    trackers[i].update_request(request)
                    if not request or request.get('wait'):continue
                    ready.append((i,request))
                pending=choose_batch(executor,policies,trackers,ready,times,diagnostics,concurrency)
                if not pending:raise RuntimeError('No requests before battle end')
                for i,a in pending:
                    state=sim.call(op='choose',side='p'+str(i+1),choice=a.command);choices+=1
            result.update(winner=state['winner'],turns=state['turn'])
            result['score']=.5 if not state['winner'] else int(state['winner']==('Cynthia 2' if swap else 'Cynthia 1'))
    except Exception as e:
        result['crashes']=1;result['error_type']=type(e).__name__;result['error']=str(e)
        result['timeouts']=int(isinstance(e,TimeoutError));result['score']=None
    result['checkpoint_feature_compatibility']={spec:getattr(policy,'feature_compatibility',getattr(getattr(policy,'neural',None),'feature_compatibility',[])) for spec,policy in zip((two,one) if swap else (one,two),policies)}
    result['decision_seconds']=[x for group in times for x in group]
    result['policy_timings']={spec:{'count':len(times[i]),'sum':sum(times[i]),'max':max(times[i],default=0)} for i,spec in enumerate((two,one) if swap else (one,two))}
    result['search_diagnostics']={spec:{'decisions':len(diagnostics[i]),'native_visits':sum(d.get('native_visits',0) for d in diagnostics[i]),'native_ms_requested':sum(d.get('native_ms_requested',0) for d in diagnostics[i]),'world_errors':[e for d in diagnostics[i] for e in d.get('world_errors',[])][:20],'error_contexts':[e for d in diagnostics[i] for e in d.get('error_contexts',[])][:3],'fallbacks':sum(bool(d.get('fallback_reason')) for d in diagnostics[i])} for i,spec in enumerate((two,one) if swap else (one,two)) if diagnostics[i]}
    result['decision_execution']='simultaneous_isolated_workers';result['max_simultaneous_choose_calls']=concurrency['peak'];result['paired_choose_batches']=concurrency['paired_batches'];result['paired_batch_wall_seconds']=concurrency['paired_batch_wall_seconds'];result['paired_agent_seconds']=concurrency['paired_agent_seconds'];result['policy_worker_pids']={spec:getattr(getattr(policy,'proc',None),'pid',None) for spec,policy in zip((two,one) if swap else (one,two),policies)}
    return result

"""Native assistance worker. Input is public state and private-own request only."""
import json,time
from pathlib import Path
import poke_engine
from cynthia.client.worker import restore
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest
from cynthia.eval.snow_gate_v133 import tracker_gate_passes
from cynthia.learn.native_helpers import make_helper as make_assistant

def main():
    policy=None;identity=None
    for line in __import__('sys').stdin:
        q=json.loads(line)
        if q['op']=='stop':break
        if q['op']=='init':
            assert tracker_gate_passes();binary=next(Path(poke_engine.__file__).parent.glob('*.so'));assert digest(binary)==NATIVE_SHA
            policy=make_assistant(q['kind'],ROOT/q['checkpoint'],q['budget_ms'],q['worlds'],q['seed'])
            identity=dict(component=q['kind'],binary_sha256=NATIVE_SHA,budget_ms=q['budget_ms'],worlds=q['worlds'],native_threads=1,decision_workers=1,checkpoint_sha256=digest(ROOT/q['checkpoint']),factory=type(policy).__module__+'.'+type(policy).__name__)
            response=dict(ready=True,native_identity=identity)
        else:
            start=time.perf_counter();tracker=restore(q['snapshot']);delta=getattr(tracker,'policy_public_delta','')
            if delta and hasattr(policy,'observe_public'):policy.observe_public(delta,tracker.own)
            action=policy.choose(tracker,q['request'])
            response=dict(command=action.command,diagnostics={**getattr(policy,'last_diagnostics',{}),'native_identity':identity,'worker_seconds':time.perf_counter()-start})
        print(json.dumps(response,default=list),flush=True)
if __name__=='__main__':main()

"""One isolated native worker; only a fixed allowlist of original policy modules."""
import hashlib,importlib,json,sys,time
from pathlib import Path
import poke_engine
from cynthia.client.worker import restore

FACTORIES={
    'floor':('cynthia.engine.floor','FloorPolicy'),
    'conditionalrecovery':('cynthia.engine.conditional_recovery_v48','ConditionalRecoveryFloor'),
    'berrydamage':('cynthia.engine.damage_search_v28','DamageSearchFloor'),
}



def main():
    policy=None;package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));identity={'module':str(package),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}
    for line in sys.stdin:
        message=json.loads(line)
        if message['op']=='stop':break
        if message['op']=='init':
            kind=message['kind']
            if kind in FACTORIES:
                from cynthia.eval.conditional_recovery_gate_v53 import tracker_gate_passes
                if not tracker_gate_passes():raise RuntimeError('Corrected tracker gate must pass before native search')
            module,name=FACTORIES[kind];factory=getattr(importlib.import_module(module),name)
            policy=factory(seed=message['seed'],**message['config']);identity['policy_kind']=kind;response={'ready':True,'native_identity':identity}
        else:
            start=time.perf_counter();tracker=restore(message['snapshot']);delta=getattr(tracker,'policy_public_delta','')
            if delta and hasattr(policy,'observe_public'):policy.observe_public(delta,tracker.own)
            action=policy.choose(tracker,message['request']);response={'command':action.command,'diagnostics':{**policy.last_diagnostics,'isolated_worker_seconds':time.perf_counter()-start,'native_identity':identity}}
        print(json.dumps(response,default=list),flush=True)

if __name__=='__main__':main()

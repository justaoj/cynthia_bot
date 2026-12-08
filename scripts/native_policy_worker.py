"""JSON-lines worker for an isolated permitted native-engine installation."""
import hashlib,json,sys,time
from pathlib import Path
import poke_engine
from cynthia.engine.mechanics import MechanicsFloor
from cynthia.engine.floor import FloorPolicy
from cynthia.client.worker import restore


def main():
    policy=None
    module=Path(poke_engine.__file__).parent;binary=next(module.glob('*.so'))
    identity={'module':str(module),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}
    for line in sys.stdin:
        message=json.loads(line)
        if message['op']=='stop':break
        if message['op']=='init':
            kind=message.get('kind','mechanics');factory=FloorPolicy if kind=='floor' else MechanicsFloor
            policy=factory(seed=message['seed'],**message['config']);identity['policy_kind']=kind;response={'ready':True,'native_identity':identity}
        else:
            start=time.perf_counter();tracker=restore(message['snapshot']);action=policy.choose(tracker,message['request'])
            response={'command':action.command,'diagnostics':{**policy.last_diagnostics,'isolated_worker_seconds':time.perf_counter()-start,'native_identity':identity}}
        print(json.dumps(response,default=list),flush=True)

if __name__=='__main__':main()

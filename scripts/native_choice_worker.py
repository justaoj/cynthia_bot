"""Isolated native worker for original public-evidence policy variants."""
import hashlib,json,sys,time
from pathlib import Path
import poke_engine
from cynthia.client.worker import restore
from cynthia.engine.floor import FloorPolicy
from cynthia.engine.mechanics import MechanicsFloor
from cynthia.engine.speed_evidence import SpeedFloor
from cynthia.engine.original_item_evidence import OriginalItemFloor
from cynthia.engine.bayes_evidence import BayesFloor
from cynthia.engine.stratified import StratifiedFloor
from cynthia.engine.context_v4 import ContextBayesFloor,ContextFloor
from cynthia.engine.choice_context_v5 import ChoiceBayesFloor,ChoiceFloor


def main():
    policy=None;package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));identity={'module':str(package),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}
    factories={'choicebayes':ChoiceBayesFloor,'choicemechanics':ChoiceFloor,'context':ContextFloor,'contextbayes':ContextBayesFloor,'floor':FloorPolicy,'mechanics':MechanicsFloor,'speed':SpeedFloor,'items':OriginalItemFloor,'bayes':BayesFloor,'stratified':StratifiedFloor}
    for line in sys.stdin:
        message=json.loads(line)
        if message['op']=='stop':break
        if message['op']=='init':
            kind=message.get('kind','mechanics');policy=factories[kind](seed=message['seed'],**message['config']);identity['policy_kind']=kind;response={'ready':True,'native_identity':identity}
        else:
            start=time.perf_counter();tracker=restore(message['snapshot']);delta=getattr(tracker,'policy_public_delta','')
            if delta and hasattr(policy,'observe_public'):policy.observe_public(delta,tracker.own)
            action=policy.choose(tracker,message['request']);response={'command':action.command,'diagnostics':{**policy.last_diagnostics,'isolated_worker_seconds':time.perf_counter()-start,'native_identity':identity}}
        print(json.dumps(response,default=list),flush=True)

if __name__=='__main__':main()

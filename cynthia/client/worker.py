"""One persistent CPU decision worker for controlled external benchmarks."""
from types import SimpleNamespace
from dataclasses import asdict
from cynthia.eval.policies import Policy

_POLICY=None


def initialize(kind,seed,checkpoint=None,search_config=None):
    global _POLICY
    if kind=='learned':
        from cynthia.learn.inference import NeuralPolicy
        _POLICY=NeuralPolicy(checkpoint,seed)
    elif kind=='mechanics':
        from cynthia.engine.mechanics import MechanicsFloor
        _POLICY=MechanicsFloor(seed=seed,**(search_config or {}))
    elif kind=='floor':
        from cynthia.engine.floor import FloorPolicy
        _POLICY=FloorPolicy(seed=seed,**(search_config or {}))
    else:_POLICY=Policy(kind,seed)


def ready():
    import os
    return os.getpid()


def policy_snapshot(tracker):
    snapshot=tracker.snapshot()
    snapshot['appearance_confirmed']=dict(tracker.appearance_confirmed)
    snapshot['appearance_moves']={sid:dict(moves) for sid,moves in tracker.appearance_moves.items()}
    snapshot['appearance_reveals']={sid:set(values) for sid,values in tracker.appearance_reveals.items()}
    snapshot['last_move']=dict(tracker.last_move)
    snapshot['appearance_before']={sid:[name,asdict(mon)] for sid,(name,mon) in tracker.appearance_before.items()}
    snapshot['turn_moves']=list(getattr(tracker,'turn_moves',[]))
    snapshot['remaining_seconds']=getattr(tracker,'remaining_seconds',None)
    return snapshot


def restore(snapshot):
    sides={}
    for sid,side in snapshot['sides'].items():
        sides[sid]=SimpleNamespace(**{**side,'pokemon':{name:SimpleNamespace(**mon) for name,mon in side['pokemon'].items()}})
    before={sid:(name,SimpleNamespace(**mon)) for sid,(name,mon) in snapshot.get('appearance_before',{}).items()}
    return SimpleNamespace(**{**snapshot,'sides':sides,'appearance_before':before})


def choose(snapshot,request):
    return _POLICY.choose(restore(snapshot),request).command


def choose_result(snapshot,request):
    action=_POLICY.choose(restore(snapshot),request)
    return {'command':action.command,'diagnostics':getattr(_POLICY,'last_diagnostics',{})}

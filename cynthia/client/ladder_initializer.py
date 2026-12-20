"""Initialize the unchanged native package with the ladder-only timing wrapper."""
import json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def initialize(seed,config,target,trace_path=None):
    for key in list(os.environ):
        if 'PASSWORD' in key.upper() or key=='CYNTHIA_PS_USERNAME':os.environ.pop(key,None)
    target=Path(target).resolve()
    if not target.is_relative_to(ROOT/'runs/engine/versions'):raise ValueError('Unapproved native target')
    if 'poke_engine' in sys.modules and Path(sys.modules['poke_engine'].__file__).resolve().parent!=target/'poke_engine':raise RuntimeError('Native package already loaded from another target')
    sys.path.insert(0,str(target))
    from cynthia.eval.assistance_protocol import NATIVE_SHA
    from cynthia.eval.gate import tracker_gate_passes
    from cynthia.client.snow_initializer_v134 import package_identity,PinnedPolicy
    from cynthia.engine.ladder_time import LadderFloor
    from cynthia.client import worker
    import poke_engine
    assert tracker_gate_passes();identity=package_identity(Path(poke_engine.__file__).parent);assert identity['binary_sha256']==NATIVE_SHA
    identity.update(time_control='ladder8s8percent',factory='cynthia.engine.ladder_time.LadderFloor',native_threads=1,decision_workers=1)
    # Parent emits one authoritative row after the action is actually sent.
    worker._POLICY=PinnedPolicy(LadderFloor(budget_ms=8000,worlds=config['worlds'],seed=seed),identity)

def identity():
    from cynthia.client import worker
    return worker._POLICY.identity

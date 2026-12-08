"""Spawned-worker initializer for the actual named native assistant."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def initialize_assistance(assistant,seed,checkpoint,config,native_target):
    import os
    for key in list(os.environ):
        if 'PASSWORD' in key.upper() or key=='CYNTHIA_PS_USERNAME':os.environ.pop(key,None)
    target=Path(native_target).resolve()
    if not target.is_relative_to(ROOT/'runs/engine/versions'):
        raise ValueError('Native target must remain inside the project')
    if 'poke_engine' in sys.modules and Path(sys.modules['poke_engine'].__file__).resolve().parent!=target/'poke_engine':
        raise RuntimeError('Another native package was already imported')
    sys.path.insert(0,str(target))
    from cynthia.eval.assistance_protocol import NATIVE_SHA,digest
    from cynthia.eval.snow_gate_v133 import tracker_gate_passes
    from cynthia.client.snow_initializer_v134 import PinnedPolicy,package_identity
    from cynthia.learn.native_helpers import make_helper as make_assistant
    from cynthia.client import worker
    import poke_engine
    assert tracker_gate_passes()
    identity=package_identity(Path(poke_engine.__file__).parent)
    assert identity['binary_sha256']==NATIVE_SHA
    assert not config.get('adaptive') and config.get('choice')=='argmax' and config['worlds']==4
    policy=make_assistant(assistant,checkpoint,config['budget_ms'],config['worlds'],seed)
    identity.update(assistant=assistant,checkpoint_sha256=digest(checkpoint),factory=type(policy).__module__+'.'+type(policy).__name__,native_threads=1,decision_workers=1)
    worker._POLICY=PinnedPolicy(policy,identity)

def identity():
    from cynthia.client import worker
    return worker._POLICY.identity

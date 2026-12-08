"""Select a permitted native binary only inside Cynthia's spawned worker.

No environment variable or opponent process is changed. The requested package
must be inside this project's isolated engine-build directory.
"""
import hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]


def package_identity(package):
    package=Path(package);binary=next(package.glob('*.so'))
    return {'module':str(package.resolve()),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}


class PinnedPolicy:
    def __init__(self,policy,identity):self.policy=policy;self.identity=identity;self.episode=None;self.last_diagnostics={}

    def choose(self,tracker,request):
        episode=getattr(tracker,'policy_episode',None)
        if episode!=self.episode:
            self.episode=episode;self.policy.turn_moves=[]
            if hasattr(self.policy,'reset_episode'):self.policy.reset_episode()
            elif hasattr(self.policy,'speed_memory'):
                from cynthia.engine.speed_evidence import SpeedMemory
                self.policy.speed_memory=SpeedMemory()
        delta=getattr(tracker,'policy_public_delta','')
        if delta and hasattr(self.policy,'observe_public'):self.policy.observe_public(delta,tracker.own)
        action=self.policy.choose(tracker,request)
        self.last_diagnostics={**self.policy.last_diagnostics,'native_identity':self.identity}
        return action


def initialize(kind,seed,checkpoint,config,native_target=None):
    target=Path(native_target).resolve() if native_target else None
    if target is not None:
        if not target.is_relative_to(ROOT/'runs/engine/versions'):raise ValueError('Native target must be an isolated permitted project build')
        if 'poke_engine' in sys.modules and Path(sys.modules['poke_engine'].__file__).resolve().parent!=target/'poke_engine':raise RuntimeError('A different native engine was already imported in the worker')
        sys.path.insert(0,str(target))
    if kind=='conditionalrecovery':
        from cynthia.eval.conditional_recovery_gate_v53 import tracker_gate_passes
        if not tracker_gate_passes():raise RuntimeError('Corrected tracker gate must pass before native search')
    import poke_engine
    from cynthia.client import worker
    from cynthia.engine.floor import FloorPolicy
    from cynthia.engine.mechanics import MechanicsFloor
    from cynthia.engine.stratified import StratifiedFloor
    from cynthia.engine.speed_evidence import SpeedFloor
    from cynthia.engine.bayes_evidence import BayesFloor
    from cynthia.engine.context_v4 import ContextBayesFloor
    factories={'bayes':BayesFloor,'contextbayes':ContextBayesFloor,'floor':FloorPolicy,'mechanics':MechanicsFloor,'stratified':StratifiedFloor,'speed':SpeedFloor}
    if kind=='choicebayes':
        from cynthia.engine.choice_context_v5 import ChoiceBayesFloor
        factories[kind]=ChoiceBayesFloor
    elif kind=='expectedvalue':
        from cynthia.engine.expected_value_v6 import ExpectedValueBayesFloor
        factories[kind]=ExpectedValueBayesFloor
    elif kind=='identity':
        from cynthia.engine.identity_history_v7 import IdentityBayesFloor
        factories[kind]=IdentityBayesFloor
    elif kind=='conditionalitem':
        from cynthia.engine.conditional_items_v14 import ConditionalItemFloor
        factories[kind]=ConditionalItemFloor
    elif kind=='conditionalorigin':
        from cynthia.engine.conditional_origins_v15 import ConditionalOriginFloor
        factories[kind]=ConditionalOriginFloor
    elif kind=='conditionalmoves':
        from cynthia.engine.conditional_moves_v16 import ConditionalMovesFloor
        factories[kind]=ConditionalMovesFloor
    elif kind=='conditionalrecovery':
        from cynthia.engine.conditional_recovery_v48 import ConditionalRecoveryFloor
        factories[kind]=ConditionalRecoveryFloor
    if kind not in factories:raise ValueError('Unsupported pinned-worker policy')
    actual=Path(poke_engine.__file__).resolve().parent
    if target is not None and actual!=target/'poke_engine':raise RuntimeError('Worker native engine target mismatch')
    policy=factories[kind](seed=seed,**config)
    worker._POLICY=PinnedPolicy(policy,package_identity(actual))

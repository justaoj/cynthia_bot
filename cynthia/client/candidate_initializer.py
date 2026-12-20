"""Worker initializer for candidate engines in local benchmarks. Not used for ladder play or by the default.

Same checks as the pinned initializer (isolated engine build, tracker gate), but builds a named candidate
engine and applies engine numbers once. Selected by scripts/candidate_client.py through two environment
variables: CYNTHIA_CANDIDATE ('default' or 'pivot') and CYNTHIA_CANDIDATE_PARAMS (JSON, tunable build only).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def initialize(kind, seed, checkpoint, config, native_target=None):
    from cynthia.client.snow_initializer_v134 import PinnedPolicy, package_identity
    target = Path(native_target).resolve() if native_target else None
    if target is not None:
        if not target.is_relative_to(ROOT / 'runs/engine/versions'):
            raise ValueError('Native target must be an isolated permitted project build')
        sys.path.insert(0, str(target))
    from cynthia.eval.gate import tracker_gate_passes
    if not tracker_gate_passes():
        raise RuntimeError('Corrected tracker gate must pass before native search')
    import poke_engine
    actual = Path(poke_engine.__file__).resolve().parent
    if target is not None and actual != target / 'poke_engine':
        raise RuntimeError('Worker native engine target mismatch')
    params = json.loads(os.environ.get('CYNTHIA_CANDIDATE_PARAMS') or 'null')
    if params:
        if not hasattr(poke_engine, 'set_params'):
            raise RuntimeError('Engine numbers need a tunable engine build')
        poke_engine.reset_params()
        poke_engine.set_params(params)
    name = os.environ.get('CYNTHIA_CANDIDATE', 'default')
    if name == 'pivot':
        from cynthia.engine.pivot_fix import PivotEngine as Engine
    elif name == 'default':
        from cynthia.engine.default_engine import DefaultEngine as Engine
    else:
        raise ValueError('Unknown candidate engine: ' + name)
    from cynthia.client import worker
    worker._POLICY = PinnedPolicy(Engine(seed=seed, **config), package_identity(actual))

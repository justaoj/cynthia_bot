"""Versioned experiment transport reusing the original public IPC contract."""
import os,selectors,subprocess,sys
from pathlib import Path
from .remote_native import RemoteNativePolicy
ROOT=Path(__file__).resolve().parents[2]


class ConditionalRecoveryNativePolicy(RemoteNativePolicy):
    def __init__(self,target='current',budget_ms=500,worlds=4,adaptive=False,choice='argmax',seed=0,kind='conditionalrecovery'):
        if target=='current-original':kind='floor'
        target=None if target in {'current','current-original'} else (ROOT/target).resolve()
        if target is not None and not target.is_relative_to(ROOT/'runs/engine/versions'):raise ValueError('Only isolated permitted engine targets are accepted')
        env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper()};env['PYTHONPATH']=(str(target)+os.pathsep if target else '')+str(ROOT)
        self.proc=subprocess.Popen([sys.executable,'-u','scripts/native_conditional_recovery_worker_v53.py'],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.selector=selectors.DefaultSelector();self.selector.register(self.proc.stdout,selectors.EVENT_READ)
        self.turn_moves=[];self.last_diagnostics={};self.public_delta=''
        try:ready=self._call({'op':'init','kind':kind,'config':{'budget_ms':budget_ms,'worlds':worlds,'adaptive':adaptive,'choice':choice},'seed':seed},60)
        except BaseException:self.close();raise
        self.native_identity=ready['native_identity']

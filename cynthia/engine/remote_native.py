"""One CPU decision lane in a persistent process with a pinned engine binary."""
import json,os,selectors,subprocess,sys
from pathlib import Path
from cynthia.client.worker import policy_snapshot
from cynthia.battle.actions import Action
ROOT=Path(__file__).resolve().parents[2]


class RemoteNativePolicy:
    def __init__(self,target='current',budget_ms=100,worlds=1,adaptive=False,choice='argmax',seed=0,kind='mechanics',worker_script='scripts/native_policy_worker.py'):
        if target=='current-original':kind='floor'
        if worker_script not in {'scripts/native_policy_worker.py','scripts/native_variant_worker.py'}:raise ValueError('Unsupported original worker script')
        target=None if target in {'current','current-original'} else (ROOT/target).resolve()
        if target is not None and not target.is_relative_to(ROOT/'runs/engine/versions'):raise ValueError('Only isolated permitted engine targets are accepted')
        env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper()}
        env['PYTHONPATH']=(str(target)+os.pathsep if target else '')+str(ROOT)
        self.proc=subprocess.Popen([sys.executable,'-u',worker_script],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.selector=selectors.DefaultSelector();self.selector.register(self.proc.stdout,selectors.EVENT_READ)
        self.turn_moves=[];self.last_diagnostics={};self.public_delta=''
        ready=self._call({'op':'init','kind':kind,'config':{'budget_ms':budget_ms,'worlds':worlds,'adaptive':adaptive,'choice':choice},'seed':seed},60)
        self.native_identity=ready['native_identity']

    def _call(self,message,timeout=3):
        self.proc.stdin.write(json.dumps(message,default=list)+'\n');self.proc.stdin.flush()
        if not self.selector.select(timeout):raise TimeoutError('Isolated native policy exceeded its wall guard')
        line=self.proc.stdout.readline()
        if not line:raise RuntimeError('Isolated native policy exited unexpectedly')
        return json.loads(line)

    def observe_public(self,text,own_side=None):
        self.public_delta+=text+'\n'
        for line in text.splitlines():
            if line.startswith('|turn|'):self.turn_moves=[]
            elif line.startswith('|move|') and '[from]' not in line:self.turn_moves.append(line.split('|')[2][:2])

    def choose(self,tracker,request):
        tracker.turn_moves=list(self.turn_moves)
        snapshot=policy_snapshot(tracker);snapshot['policy_public_delta']=self.public_delta;self.public_delta=''
        result=self._call({'op':'choose','snapshot':snapshot,'request':request})
        self.last_diagnostics=result['diagnostics']
        command=result['command'];move=''
        if command.startswith('move '):
            index=int(command.split()[1])-1;move=request['active'][0]['moves'][index]['id']
        return Action(command,move)

    def close(self):
        proc=getattr(self,'proc',None)
        if proc is None:return
        try:
            if proc.poll() is None:
                proc.stdin.write('{"op":"stop"}\n');proc.stdin.flush();proc.wait(timeout=2)
        except (BrokenPipeError,subprocess.TimeoutExpired):
            proc.terminate()
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        finally:
            proc.stdin.close();proc.stdout.close();self.selector.close();self.proc=None

"""Five actual loopback accept-mode games to verify the replay/trace plumbing.

Uses a 100ms native ladder wrapper only to keep this infrastructure check short;
it is not a strength test or a replacement for the approved 50-game timer gate.
"""
import argparse,asyncio,json,os,socket,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PYTHON=str(ROOT/'.venv/bin/python3')

def local_initialize(*args):
    from cynthia.client.ladder_initializer import initialize
    initialize(*args)
    from cynthia.client import worker
    from cynthia.engine.time_manager import TimeManager
    worker._POLICY.policy.maximum_ms=100
    worker._POLICY.policy.time=TimeManager(100,False)

def candidate(uri,out):
    import cynthia.client.ladder_main as ladder
    ladder.initialize=local_initialize
    client=ladder.Client(uri=uri,username='replay_accept',mode='accept',games=5,results=out/'candidate.csv')
    asyncio.run(client.run())

def run():
    from scripts.benchmark_snow_child_v134 import stop,wait_user
    out=ROOT/'runs/eval/part0/local5';out.mkdir(parents=True,exist_ok=True)
    env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper() and k!='CYNTHIA_PS_USERNAME'}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(ROOT/'runs/engine/versions/struggle_pr29')+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    uri=f'ws://127.0.0.1:{port}/showdown/websocket';server=bot=control=None
    handles=[(out/(n+'.log')).open('w') for n in ['server','candidate_console','control_console']]
    try:
        server=subprocess.Popen(['node','pokemon-showdown','start','--skip-build','--no-security',str(port)],cwd=ROOT/'vendor/pokemon-showdown',env=env,stdout=handles[0],stderr=subprocess.STDOUT)
        end=time.monotonic()+45
        while time.monotonic()<end:
            if server.poll() is not None:raise RuntimeError('Loopback server exited')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2):break
            except OSError:time.sleep(.2)
        else:raise TimeoutError('Loopback startup')
        bot=subprocess.Popen([PYTHON,str(Path(__file__).resolve()),'--candidate','--uri',uri,'--output',str(out)],cwd=ROOT,env=env,stdout=handles[1],stderr=subprocess.STDOUT)
        asyncio.run(wait_user(uri,bot,target='replay_accept'))
        control=subprocess.Popen([PYTHON,'-m','cynthia.client.main','--uri',uri,'--username','replay_challenger','--mode','challenge','--opponent','replay_accept','--games','5','--policy','maxdamage','--processes','0','--results',str(out/'control.csv')],cwd=ROOT,env=env,stdout=handles[2],stderr=subprocess.STDOUT)
        deadline=time.monotonic()+600
        while bot.poll() is None and time.monotonic()<deadline:
            if server.poll() is not None:raise RuntimeError('Loopback server exited')
            time.sleep(1)
        if bot.poll() is None:raise TimeoutError('Local replay check')
        assert bot.returncode==0,'Candidate failed; see candidate_console.log'
        control.wait(timeout=20);assert control.returncode==0
        rows=[json.loads(x) for x in (out/'candidate.jsonl').read_text().splitlines()];assert len(rows)==5
        indices=[json.loads(x) for x in (ROOT/'runs/replays/index.jsonl').read_text().splitlines()]
        ids={r['battle_id'] for r in rows};saved={r['battle_id'] for r in indices};assert ids<=saved
        requests=0
        for row in rows:
            base=ROOT/'runs/replays'/row['result']/row['battle_id'].removeprefix('battle-')
            for ext in ['.html','.log','.requests.jsonl']:assert base.with_suffix(ext).is_file()
            log=base.with_suffix('.log').read_text();page=base.with_suffix('.html').read_text()
            for bad in ['|c|','|c:|','|pm|','|error|','|popup|','|request|','|challstr|','|/trn ']:assert bad not in log and bad not in page,bad
            requests+=len(base.with_suffix('.requests.jsonl').read_text().splitlines())
        traces=[json.loads(x) for x in (out/'candidate.decisions.jsonl').read_text().splitlines()]
        assert len(traces)==sum(r['decision_count'] for r in rows)
        report={'passed':True,'games':5,'mode':'accept','opponent':'local maxdamage, infrastructure check only','candidate_native_cap_ms':100,'native_threads':1,'parallel_games':1,'games_saved':len(ids&saved),'request_records':requests,'decision_trace_rows':len(traces),'chat_errors_in_replay_files':False,'decision_timeouts':sum(r['decision_timeouts'] for r in rows),'budget_overruns':sum(r['budget_overruns'] for r in rows),'choice_retries':sum(r['choice_retries'] for r in rows),'strength_evidence':False}
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
    finally:
        for process in [control,bot,server]:stop(process)
        for handle in handles:handle.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--candidate',action='store_true');p.add_argument('--uri');p.add_argument('--output',type=Path);a=p.parse_args()
    if a.candidate:candidate(a.uri,a.output)
    else:run()

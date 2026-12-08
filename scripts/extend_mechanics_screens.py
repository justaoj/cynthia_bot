"""Finish finite candidate screens and extend eligible runs to 400 paired games.

The first 100 fixtures are retained byte-for-byte. No candidate is promoted by
this coordinator; it only enforces the existing screening/extension protocol.
"""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]
STUDIES=[('stratified_v3b_vs_floor_screen_100','stratified_v3b_vs_floor_400','scripts/evaluate_stratified.py'),('expectimax_v3_vs_floor_screen_100','expectimax_v3_vs_floor_400','scripts/evaluate_expectimax.py')]


def read(path):
    try:return json.loads(path.read_text())
    except (FileNotFoundError,ValueError):return {}


def main():
    out=ROOT/'runs/pipeline/mechanics_screen_extensions.json';lock=out.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state=read(out) or {'finished':False,'studies':{}};running={};streams=[]
    while True:
        if not tracker_gate_passes():raise RuntimeError('Current tracker gate failed')
        for screen_name,full_name,script in STUDIES:
            previous=state['studies'].get(screen_name,{})
            if previous.get('finished'):continue
            screen=ROOT/'runs/eval'/f'{screen_name}.json';full=screen.with_name(full_name+'.json')
            result=read(full)
            if result:
                if result['games']!=400 or result['crashes'] or not result['source_unchanged']:raise RuntimeError('Invalid full extension')
                state['studies'][screen_name]={'finished':True,'result':str(full),'games':result['games'],'score':result['score'],'ci95_paired':result['ci95_paired'],'promotion_gate_pass':result['promotion_gate_pass']};continue
            if screen_name in running:
                code=running[screen_name].poll()
                if code is not None and not full.exists():raise RuntimeError('Extension exited without a full result: '+str(code))
                continue
            result=read(screen)
            if not result:continue
            if result['games']!=100 or result['crashes'] or result['timeouts'] or not result['source_unchanged']:raise RuntimeError('Invalid screening result')
            hashes={**result['source_hashes'],**result['adapter_source_hashes']}
            if any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in hashes.items()):raise RuntimeError('Candidate sources changed after screen')
            if result['ci95_paired'][1]<.5:
                state['studies'][screen_name]={'finished':True,'result':str(screen),'games':100,'score':result['score'],'ci95_paired':result['ci95_paired'],'promotion_gate_pass':False,'reason':'clear loser at allowed screen'};continue
            journal=screen.with_suffix('.games.jsonl');target=full.with_suffix('.games.jsonl');encoded=journal.read_bytes();rows=[json.loads(line) for line in encoded.splitlines()]
            if {(r['seed'],r['swap']) for r in rows}!={(s,b) for s in range(50) for b in (False,True)} or len(rows)!=100:raise RuntimeError('Invalid screening fixtures')
            if not target.exists():target.write_bytes(encoded)
            elif target.read_bytes()[:len(encoded)]!=encoded:raise RuntimeError('Extension prefix differs')
            atomic(full.with_suffix('.extension.json'),{'screen':str(screen),'screen_code_version':result['code_version'],'retained_games':100,'journal_prefix_sha256':hashlib.sha256(encoded).hexdigest(),'source_hashes':hashes,'rule':'Drop only clear losers at 100; promotion still requires full 400 and all gates.'})
            one,two=result['settings']['policies'];log=full.with_suffix('.log').open('a');streams.append(log)
            running[screen_name]=subprocess.Popen([sys.executable,'-u',script,'--one',one,'--two',two,'--games','400','--workers','2','--output',str(full.relative_to(ROOT))],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT)
            state['studies'][screen_name]={'finished':False,'stage':'400-game extension','output':str(full),'retained_games':100}
        state['finished']=len(state['studies'])==len(STUDIES) and all(s.get('finished') for s in state['studies'].values());atomic(out,state)
        if state['finished']:break
        time.sleep(5)
    print(json.dumps(state,indent=2))

if __name__=='__main__':main()

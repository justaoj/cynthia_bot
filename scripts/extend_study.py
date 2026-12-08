"""Resume one source-pinned 100-game screen into the required 400-game gate."""
import argparse,fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads(path.read_text())
    except (FileNotFoundError,ValueError):return {}


def main():
    p=argparse.ArgumentParser();p.add_argument('--screen',required=True);p.add_argument('--output',required=True);p.add_argument('--script',required=True);a=p.parse_args()
    if a.script not in {'scripts/evaluate_conditional_v14.py','scripts/evaluate_projection_v13.py','scripts/evaluate_experiments.py','scripts/evaluate_choice_variants.py','scripts/evaluate_native_variants.py','scripts/evaluate_native_ab.py','scripts/evaluate_speed.py','scripts/evaluate_mechanics.py','scripts/evaluate_stratified.py'}:raise ValueError('Unsupported evaluator')
    screen=ROOT/a.screen;output=ROOT/a.output;lock=output.with_suffix('.extension_coordinator.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state=output.with_suffix('.extension_state.json');atomic(state,{'stage':'waiting_for_source_pinned_screen','finished':False})
    while True:
        result=read(screen)
        if result and 'adapter_source_hashes' in result:break
        time.sleep(5)
    if not tracker_gate_passes() or result['games']!=100 or result['crashes'] or result['timeouts'] or not result['source_unchanged']:raise RuntimeError('Screen failed prerequisite checks')
    hashes={**result['source_hashes'],**result['adapter_source_hashes']}
    if any(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest for path,digest in hashes.items()):raise RuntimeError('Screen sources changed')
    if result['ci95_paired'][1]<.5:
        atomic(state,{'stage':'dropped_clear_loser','finished':True,'result':str(screen),'score':result['score'],'ci95_paired':result['ci95_paired'],'games':100,'promotion_gate_pass':False});return
    journal=screen.with_suffix('.games.jsonl');target=output.with_suffix('.games.jsonl');encoded=journal.read_bytes();rows=[json.loads(line) for line in encoded.splitlines()]
    if len(rows)!=100 or {(r['seed'],r['swap']) for r in rows}!={(s,b) for s in range(50) for b in (False,True)}:raise RuntimeError('Invalid paired screening prefix')
    if not target.exists():target.write_bytes(encoded)
    elif target.read_bytes()[:len(encoded)]!=encoded:raise RuntimeError('Extension prefix differs')
    atomic(output.with_suffix('.extension.json'),{'screen':str(screen),'screen_code_version':result['code_version'],'retained_games':100,'journal_prefix_sha256':hashlib.sha256(encoded).hexdigest(),'source_hashes':hashes})
    atomic(state,{'stage':'extending_to_400','finished':False,'retained_games':100})
    one,two=result['settings']['policies']
    with output.with_suffix('.log').open('a') as log:subprocess.run([sys.executable,'-u',a.script,'--one',one,'--two',two,'--games','400','--workers',str(result['settings']['workers']),'--output',str(output.relative_to(ROOT))],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT,check=True)
    full=read(output)
    if full.get('games')!=400 or not full.get('source_unchanged') or 'adapter_source_hashes' not in full:raise RuntimeError('Invalid extension result')
    atomic(state,{'stage':'finished','finished':True,'result':str(output),'score':full['score'],'ci95_paired':full['ci95_paired'],'games':400,'promotion_gate_pass':full['promotion_gate_pass']})

if __name__=='__main__':main()

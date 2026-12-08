"""Resume unchanged K16 settings after the user's prioritized mechanics work."""
import json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):
    try:return json.loads((ROOT/p).read_text())
    except (FileNotFoundError,ValueError):return {}
while not all(read(p).get('finished') for p in ('runs/pipeline/projection_strength_studies_v13.json','runs/pipeline/conditional_moves_studies_v16.json')):time.sleep(5)
for prefix in ('conditional_item','conditional_origins','conditional_moves'):
    external={'conditional_item':'conditional_bayes','conditional_origins':'conditional_origins','conditional_moves':'conditional_moves'}[prefix]
    if read(f'runs/eval/{external}_500_vs_foulplay_400.json').get('external_better_than_foulplay_gate_pass') and all(read(f'runs/eval/{prefix}_vs_{name}_400.json').get('promotion_gate_pass') for name in ('parent','floor')):
        print('Existing candidate satisfied target; primary review before more parameter studies',flush=True);raise SystemExit(0)
subprocess.run([sys.executable,'-u','scripts/launch_world_count_studies_v12.py'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},check=True)

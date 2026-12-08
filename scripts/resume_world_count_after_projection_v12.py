"""Resume unchanged preregistered K16 studies after prioritized mechanics studies."""
import json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
while True:
    try:state=json.loads((ROOT/'runs/pipeline/projection_strength_studies_v13.json').read_text())
    except (FileNotFoundError,ValueError):state={}
    if state.get('finished'):break
    time.sleep(5)
if state.get('stage')!='finished_studies_review_required':raise RuntimeError('Projection studies need primary review before more parameter trials')
subprocess.run([sys.executable,'-u','scripts/launch_world_count_studies_v12.py'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},check=True)

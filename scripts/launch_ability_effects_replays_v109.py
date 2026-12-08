"""Validate actual unselected PP tracker against every strict replay,unchanged checks."""
import json,os,subprocess,sys
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/ability_effects_replays_v109.json';state={'finished':False,'runtime_unselected':True,'reports':[]};env={**os.environ,'PYTHONPATH':str(ROOT)}
 for label,directory,n in [('refresh','runs/reconstructed_refresh_20261207',3256),('original','runs/reconstructed_strict',3499),('previous_new','runs/reconstructed_new',24898)]:
  state['stage']=label;atomic(status,state);out=f'runs/tracker/ability_effects_v109_{label}.json'
  with (ROOT/out).with_suffix('.log').open('a') as log:subprocess.run([sys.executable,'-u','-m','scripts.validate_ability_effects_v109','--reconstructed',directory,'--expected-battles',str(n),'--output',out,'--workers','4'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  r=json.loads((ROOT/out).read_text());state['reports'].append(out)
  if not r['passed']:state.update(finished=True,stage='failed_'+label);atomic(status,state);return
 state.update(finished=True,stage='all_replays_complete_independent_review_required');atomic(status,state)
if __name__=='__main__':main()

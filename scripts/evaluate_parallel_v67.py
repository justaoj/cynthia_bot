"""Explicit new protocol; never resumes a serial-prefix study."""
import hashlib,importlib,json,sys
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.simultaneous_v67 import game
ROOT=Path(__file__).resolve().parents[1]
MODULES={'remote41:':'scripts.evaluate_cached_pp_v41','remote49:':'scripts.evaluate_known_clocks_v49','remote53:':'scripts.evaluate_conditional_recovery_v53','remote64:':'scripts.evaluate_supported_k1_v64'}

def configure():
 if '--one' not in sys.argv or '--two' not in sys.argv:return None
 one=sys.argv[sys.argv.index('--one')+1];two=sys.argv[sys.argv.index('--two')+1];prefix=next((p for p in MODULES if one.startswith(p) and two.startswith(p)),None)
 if prefix is None:raise ValueError('Only matched source-frozen isolated worker families accepted')
 wrapper=importlib.import_module(MODULES[prefix]);wrapper.base_game=game;return wrapper
WRAPPER=configure()

def main():
 if WRAPPER is None:raise ValueError('Specify matched --one/--two isolated policies')
 out=ROOT/sys.argv[sys.argv.index('--output')+1];hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['cynthia/eval/simultaneous_v67.py','scripts/evaluate_parallel_v67.py']};config=out.with_suffix('.parallel.settings.json')
 if config.exists():assert json.loads(config.read_text())==hashes
 atomic(config,hashes)
 journal=out.with_suffix('.games.jsonl')
 if journal.exists():
  rows=[json.loads(line) for line in journal.read_text().splitlines()];assert all(r.get('decision_execution')=='simultaneous_isolated_workers' for r in rows),'Cannot mix serial andparallelcohorts'
 WRAPPER.main();r=json.loads(out.read_text());assert all(row.get('decision_execution')=='simultaneous_isolated_workers' and row.get('max_simultaneous_choose_calls') in {1,2} for row in r['results'])
 r['adapter_source_hashes'].update(hashes);r['settings']['decision_execution']='simultaneous_isolated_workers';r['settings']['native_workers_per_player']=1;r['parallel_source_hashes_verified']=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());r['source_unchanged'] &= r['parallel_source_hashes_verified'];r['promotion_gate_pass'] &= r['source_unchanged'];atomic(out,r)
if __name__=='__main__':main()

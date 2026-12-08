"""Current-source full replay validation of the corrected runtime tracker class."""
import hashlib,json,sys
from pathlib import Path
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.data.collect import atomic
from scripts import validate_tracker as audit
ROOT=Path(__file__).resolve().parents[1]
SOURCES=['scripts/validate_borrowed_tracker_v32.py','scripts/validate_tracker.py','cynthia/battle/borrowed_items_v32.py','cynthia/battle/tracker.py','cynthia/battle/actions.py','data/dex_gen9.json','cynthia/engine/live_pressure_v17.py','cynthia/engine/conditional_moves_v16.py','cynthia/engine/conditional_origins_v15.py','cynthia/engine/conditional_items_v14.py','cynthia/engine/tera_return_v11.py','cynthia/engine/bench_recovery_v9.py','cynthia/engine/identity_history_v7.py','cynthia/engine/context_v4.py','cynthia/engine/mechanics.py','cynthia/client/worker.py','data/illusion_legal_moves_gen9.json']

def main():
 output=ROOT/sys.argv[sys.argv.index('--output')+1];output.parent.mkdir(parents=True,exist_ok=True);hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in SOURCES};lock=output.with_suffix('.runtime.settings.json')
 if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Corrected runtime changed; new output required')
 atomic(lock,hashes);audit.Tracker=BorrowedMovesTracker;audit.main();r=json.loads(output.read_text());r['runtime_tracker']='cynthia.battle.borrowed_items_v32.BorrowedMovesTracker';r['runtime_source_hashes']=hashes;r['source_unchanged']=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());r['passed'] &= r['source_unchanged'];atomic(output,r)

if __name__=='__main__':main()

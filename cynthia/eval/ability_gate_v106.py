"""Additional actual-class prerequisite; no strength or native-parity waiver."""
import hashlib,json
from pathlib import Path
from cynthia.eval.supported_input_gate_v63 import tracker_gate_passes as supported_gate
ROOT=Path(__file__).resolve().parents[2]
def tracker_gate_passes():
 try:
  if not supported_gate():return False
  r=json.loads((ROOT/'runs/tracker/ability_effects_gate_v106.json').read_text())
  if r.get('passed') is not True or r.get('runtime_tracker')!='cynthia.engine.ability_effects_v108.AbilityMovesTracker' or r.get('battles')!=31653 or r.get('mismatches')!=0:return False
  if not r.get('source_hashes') or not r.get('report_hashes'):return False
  return all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in {**r['source_hashes'],**r['report_hashes']}.items())
 except (OSError,ValueError,KeyError):return False

"""Snow constructor proof in addition to unchanged validated public tracker."""
import hashlib,json
from pathlib import Path
from .ability_gate_v106 import tracker_gate_passes as ability_gate
ROOT=Path(__file__).resolve().parents[2]
def tracker_gate_passes():
 try:
  if not ability_gate():return False
  r=json.loads((ROOT/'runs/tracker/snow_input_gate_v133.json').read_text())
  if r.get('passed') is not True or r.get('runtime_policy')!='cynthia.engine.snow_state_v130.SnowAbilityDamageFloor' or r.get('positions')!=10000 or r.get('nonweather_differences')!=0:return False
  if not r.get('source_hashes') or not r.get('report_hashes'):return False
  return all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in {**r['source_hashes'],**r['report_hashes']}.items())
 except (OSError,ValueError,KeyError):return False

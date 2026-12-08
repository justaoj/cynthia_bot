"""Experimental corrected-input prerequisite only; native99/release not cleared."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def tracker_gate_passes():
 try:
  r=json.loads((ROOT/'runs/tracker/supported_input_gate_v63.json').read_text())
  if r.get('passed') is not True or r.get('runtime_tracker')!='cynthia.battle.no_target_v45.NoTargetMovesTracker' or r.get('battles')!=31653 or not r.get('accepted_native_support_calibration_and_holdouts_verified'):return False
  if not r.get('source_hashes') or not r.get('report_hashes'):return False
  return all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in {**r['source_hashes'],**r['report_hashes']}.items())
 except (OSError,ValueError,KeyError):return False

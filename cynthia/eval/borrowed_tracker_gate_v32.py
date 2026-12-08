"""Source-specific validation for the corrected tracker; legacy gate stays held."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def tracker_gate_passes():
 path=ROOT/'runs/tracker/borrowed_v32_gate.json'
 if not path.exists():return False
 try:
  r=json.loads(path.read_text())
  if not r.get('passed') or r.get('runtime_tracker')!='cynthia.battle.borrowed_items_v32.BorrowedMovesTracker' or r.get('battles')!=31653:return False
  if not r.get('source_hashes') or any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in r['source_hashes'].items()):return False
  return all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in r['report_hashes'].items())
 except (OSError,ValueError,KeyError):return False

"""Ladder timing becomes available only after its real50-game safety check."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/'runs/eval/ladder_timer_deadline_50/report.json'
def approved():
 path=REPORT;proof=path.with_name('verification.json')
 try:
  r=json.loads(path.read_text());v=json.loads(proof.read_text())
  return bool(r['passed'] and r['games']==50 and v['verified'] and v['passed'] and v['report_sha256']==hashlib.sha256(path.read_bytes()).hexdigest() and all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in r['settings']['sources'].items()))
 except (OSError,ValueError,KeyError):return False

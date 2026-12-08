"""Count-only observer of the requested frozen benchmark; never reads scores."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def complete_rows(path):
 raw=path.read_bytes();end=raw.rfind(b'\n')+1
 return [json.loads(s) for s in raw[:end].splitlines()],{'bytes':end,'sha256':hashlib.sha256(raw[:end]).hexdigest(),'partial_tail_bytes':len(raw)-end}
def snapshot():
 job=json.loads((ROOT/'runs/pipeline/ability_external_job_v124.json').read_text());folder=(ROOT/job['output']).with_suffix('');parts={};prefixes={};operations={k:0 for k in ['crashes','decision_timeouts','budget_overruns','choice_retries']};metadata_errors=[]
 for part in sorted(folder.glob('partition_*')):
  if not part.is_dir():continue
  rows={}
  for p in sorted(part.glob('client_attempt_*.jsonl')):
   values,proof=complete_rows(p);prefixes[str(p.relative_to(ROOT))]=proof
   for row in values:rows[row['battle_id']]=row
  parts[part.name]=len(rows)
  for row in rows.values():
   for key in operations:operations[key]+=int(row.get(key,0))
   if row.get('code_version')!=job['snapshot_head'] or row.get('native_identity',{}).get('binary_sha256')!='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c':metadata_errors.append(row['battle_id'])
 report={}
 try:report=json.loads((ROOT/job['output']).read_text())
 except (FileNotFoundError,ValueError):pass
 alive={}
 for key,module in [('pid',job['module']),('supervisor_pid',job['supervisor_module'])]:
  q=subprocess.run(['ps','-p',str(job[key]),'-o','command='],capture_output=True,text=True);alive[key]=module in q.stdout
 done=report.get('games')==400 and report.get('supervision',{}).get('finished') is True
 value={'completed_games':sum(parts.values()),'target':400,'partition_counts':parts,'operations':operations,'metadata_mismatch_rooms':metadata_errors,'owned_controller_alive':alive,'finished_and_supervised':done,'complete_report_awaiting_supervision':report.get('games')==400 and not done,'requires_postprocess_review':report.get('games')==400 and not done and not any(alive.values()),'elapsed_seconds':round(time.time()-job['started_epoch']),'journal_prefixes':prefixes,'partial_strength_scores_not_inspected':True,'snapshot_head':job['snapshot_head'],'no_signals_or_launches_by_observer':True}
 (ROOT/'runs/pipeline/ability_external_progress_v124.json').write_text(json.dumps(value,indent=2)+'\n')
 return value
def main():
 p=argparse.ArgumentParser();p.add_argument('--once',action='store_true');a=p.parse_args()
 while True:
  r=snapshot();print(json.dumps({k:v for k,v in r.items() if k!='journal_prefixes'}),flush=True)
  if a.once or r['finished_and_supervised'] or r['requires_postprocess_review']:break
  time.sleep(30)
if __name__=='__main__':main()

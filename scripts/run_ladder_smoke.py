"""Resumable 20-game Part 0 ladder smoke; credentials come only from the environment."""
import argparse,asyncio,fcntl,hashlib,json,os,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TARGET=20

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(path):return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
def write(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,indent=2)+'\n');temp.replace(path)
def results(out):
    return {row['battle_id']:row for p in out.glob('client_*.jsonl') if not p.name.endswith(('.ratings.jsonl','.decisions.jsonl')) for row in read(p)}

def completed_review(out):
    """Review a finished cohort without logging in or rewriting its saved report."""
    rows = list(results(out).values())
    if len(rows) < TARGET:
        return None
    report_path = out / 'report.json'
    files = sorted(out.glob('client_*.jsonl'))
    if report_path.exists(): files.append(report_path)
    replay_paths = {}
    for row in rows:
        base = ROOT / 'runs/replays' / row['result'] / row['battle_id'].removeprefix('battle-')
        if not base.resolve().is_relative_to((ROOT / 'runs/replays').resolve()):
            raise ValueError('Replay path outside project replay directory')
        replay_paths[row['battle_id']] = [base.with_suffix(ext) for ext in ('.html', '.log', '.requests.jsonl')]
    signatures = {str(p.relative_to(ROOT)): sha(p) for p in files}
    signatures.update({str(p.relative_to(ROOT)): sha(p) if p.is_file() else None for paths in replay_paths.values() for p in paths})
    cached = out / 'completion_review.json'
    if cached.exists():
        previous = json.loads(cached.read_text())
        if previous.get('input_sha256') == signatures:
            return previous
    saved = json.loads(report_path.read_text()) if report_path.exists() else {}
    from cynthia.eval.statistics import wilson
    wins = sum(r['result'] == 'win' for r in rows)
    losses = sum(r['result'] == 'loss' for r in rows)
    ties = sum(r['result'] == 'tie' for r in rows)
    score = (wins + .5 * ties) / len(rows)
    ci = wilson(wins, losses, ties)
    counts_match = all(saved.get(k) == v for k, v in dict(games=len(rows), wins=wins, losses=losses, ties=ties, score=score).items())
    ci_matches = 'ci95_wilson' not in saved or all(abs(a-b) < 1e-12 for a,b in zip(saved['ci95_wilson'], ci))
    traces = [r for p in out.glob('client_*.decisions.jsonl') for r in read(p)]
    workers_valid = all(r.get('policy_cpu_workers') == 1 and r.get('native_identity', {}).get('native_threads') == 1 and r.get('native_identity', {}).get('decision_workers') == 1 for r in rows)
    allocation = workers_valid and len(traces) == sum(r['decision_count'] for r in rows) and all(
        0 <= r.get('native_ms_requested', 0) <= r.get('ladder_cap_ms', -1) <= min(8000, int(r.get('timer_bank_bound_seconds', 0) * 80)) for r in traces)
    missing = [battle for battle, paths in replay_paths.items() if not all(p.is_file() for p in paths)]
    own_failures = {k: sum(r.get(k, 0) for r in rows) for k in ('crashes', 'decision_timeouts', 'budget_overruns', 'choice_retries')}
    verified = counts_match and ci_matches and allocation
    reasons = []
    if len(rows) != TARGET: reasons.append('Unexpected number of completed games')
    if not verified: reasons.append('Saved score, interval or compute allocation did not verify')
    if missing: reasons.append('Missing saved replay files')
    if saved.get('popup_exit_count', 0): reasons.append('Popup exits occurred in this cohort')
    if any(own_failures.values()): reasons.append('Own crashes, decision failures or overruns occurred')
    if not saved.get('source_unchanged'): reasons.append('Source integrity was not established at completion')
    if saved.get('failure'): reasons.append('Client ended with a failure')
    # A later bookkeeping review cannot turn a rejected historical cohort into a pass.
    if not saved.get('passed', saved.get('complete', False)): reasons.append('Original smoke success requirement was not met')
    review = dict(complete=True, games_complete=True, passed=not reasons, terminal=True,
                  status='passed' if not reasons else 'failed', games=len(rows), target=TARGET,
                  wins=wins, losses=losses, ties=ties, score=score, ci95_wilson=ci,
                  popup_exit_count=saved.get('popup_exit_count', 0), missing_replays=missing,
                  operations=own_failures, failure_reasons=reasons,
                  historical_complete=saved.get('complete'), historical_report_sha256=sha(report_path) if report_path.exists() else None,
                  source_integrity_scope='Saved completion report; current runtime may have changed afterward',
                  input_sha256=signatures, verification=dict(verified=verified, compute_allocation_verified=allocation, raw_recompute_count=1))
    write(cached, review)
    return review


def run(output, review_only=False):
    out=(ROOT/output).resolve()
    if not out.is_relative_to(ROOT/'runs/ladder') or out.name=='time_manager_100':raise ValueError('Smoke needs a fresh project ladder folder')
    out.mkdir(parents=True,exist_ok=True);lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    completed=completed_review(out)
    if completed is not None:return completed
    if review_only:return {'complete':False,'games_complete':False,'passed':False,'review_only':True,'games':len(results(out)),'target':TARGET}
    if not all(os.environ.get(k) for k in ['CYNTHIA_PS_USERNAME','CYNTHIA_PS_PASSWORD']):
        write(out/'preflight.json',{'ready':False,'reason':'Environment credentials missing; public play skipped','games':len(results(out)),'target':TARGET,'secret_values_recorded':False})
        return {'complete':False,'skipped':True,'games':len(results(out)),'target':TARGET,'reason':'Environment credentials missing'}
    from cynthia.client.snow_main_v134 import userid,PUBLIC
    from cynthia.eval.gate import approved
    from cynthia.client.search_recovery import sanitized,login_failure
    from cynthia.eval.statistics import wilson
    if userid(os.environ['CYNTHIA_PS_USERNAME'])==userid(os.environ.get('CYNTHIA_PS_PROHIBITED_USERID','')) !='':raise ValueError('Prohibited account')
    if not approved():raise RuntimeError('Approved timer and infrastructure identity required')
    sources={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'cynthia').rglob('*.py')}
    for name in ('scripts/run_ladder_smoke.py','scripts/supervise_ladder.py'):sources[name]=sha(ROOT/name)
    settings={'target':TARGET,'format':'gen9randombattle','profile':'promoted floor, approved adaptive ladder timer','threads':1,'decision_workers':1,'sources':sources}
    path=out/'settings.json'
    if path.exists():assert json.loads(path.read_text())==settings,'Runtime changed during smoke run'
    else:write(path,settings)
    remaining=TARGET-len(results(out));failure=None
    if remaining>0:
        attempt=len(list(out.glob('client_*.csv')))+1
        from cynthia.client.main import Client
        client=Client(uri=PUBLIC,username=os.environ['CYNTHIA_PS_USERNAME'],mode='ladder',games=remaining,time_control='ladder',results=out/f'client_{attempt}.csv')
        write(out/'job.json',{'pid':os.getpid(),'attempt':attempt,'remaining':remaining})
        try:asyncio.run(client.run())
        except Exception as error:
            failure={'error_type':type(error).__name__,'message':sanitized(str(error)),'fatal_authentication':login_failure(str(error))}
        write(out/f'attempt_{attempt}.json',{'exit_code':1 if failure else 0,'failure':failure,'finished_games':len(results(out)),'at':time.time()})
    rows=list(results(out).values());w=sum(r['result']=='win' for r in rows);l=sum(r['result']=='loss' for r in rows);t=sum(r['result']=='tie' for r in rows)
    missing=[]
    for row in rows:
        base=ROOT/'runs/replays'/row['result']/row['battle_id'].removeprefix('battle-')
        if not all(base.with_suffix(ext).is_file() for ext in ['.html','.log','.requests.jsonl']):missing.append(row['battle_id'])
    popups=[r for p in (out/'telemetry').glob('*.server_events.jsonl') for r in read(p) if r['event']=='outside_battle_search_rejection']
    attempts=[json.loads(p.read_text()) for p in out.glob('attempt_*.json')]
    popup_exits=sum(bool((r.get('failure') or {}).get('message','').startswith('Showdown rejected a client operation')) for r in attempts)
    complete=len(rows)>=TARGET
    passed=len(rows)==TARGET and not failure and not missing and popup_exits==0 and all(sha(ROOT/p)==h for p,h in sources.items()) and not any(sum(r.get(k,0) for r in rows) for k in ('crashes','decision_timeouts','budget_overruns','choice_retries'))
    report={'complete':complete,'games_complete':complete,'passed':passed,'games':len(rows),'target':TARGET,'wins':w,'losses':l,'ties':t,'score':(w+.5*t)/len(rows) if rows else None,'ci95_wilson':wilson(w,l,t) if rows else None,'opponent':'unpaired public ladder population; infrastructure smoke, not Foul Play evidence','games_saved':len(rows)-len(missing),'missing_replays':missing,'sanitized_popup_texts':[r['server_text'] for r in popups],'popup_exit_count':popup_exits,'client_failed_attempts':sum(r['exit_code']!=0 for r in attempts),'decision_timeouts':sum(r['decision_timeouts'] for r in rows),'budget_overruns':sum(r['budget_overruns'] for r in rows),'choice_retries':sum(r['choice_retries'] for r in rows),'source_unchanged':all(sha(ROOT/p)==h for p,h in sources.items()),'failure':failure}
    write(out/'report.json',report)
    if complete:return completed_review(out)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=Path('runs/ladder/part0_smoke20'));p.add_argument('--review-only',action='store_true');a=p.parse_args();r=run(a.output,review_only=True) if a.review_only else run(a.output)
    print(json.dumps(r),flush=True)
    if not r.get('passed',r.get('complete',False)) and not r.get('skipped'):
        if r.get('complete'):raise SystemExit(79)
        raise SystemExit(78 if (r.get('failure') or {}).get('fatal_authentication') else 1)
if __name__=='__main__':main()

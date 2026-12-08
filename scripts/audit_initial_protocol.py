"""Verify presentation normalization preserves tracker state on generated starts."""
import collections
import hashlib
import json
from pathlib import Path
import subprocess
from cynthia.battle.tracker import Tracker
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]

def main():
    cases=0;failures=[]
    child=subprocess.Popen(['node','scripts/audit_initial_protocol.cjs'],cwd=ROOT,stdout=subprocess.PIPE,text=True)
    for line in child.stdout:
        row=json.loads(line);snapshots=[]
        if collections.Counter(row['original'].splitlines())!=collections.Counter(row['adapted'].splitlines()):raise ValueError('Changed protocol events')
        for key in ('original','adapted'):
            tracker=Tracker(row['side']);tracker.feed(row[key]);tracker.update_request(row['request']);snapshots.append(tracker.snapshot())
        cases+=1
        if snapshots[0]!=snapshots[1]:failures.append({'seed':row['seed'],'side':row['side']})
    code=child.wait()
    report={'cases':cases,'battles':cases//2,'mismatches':failures,'node_exit':code,'passed':cases==400 and not failures and not code,
            'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ('scripts/initial_protocol.cjs','cynthia/battle/tracker.py')}}
    atomic(ROOT/'runs/eval/initial_protocol_audit.json',report);print(json.dumps(report))
    if not report['passed']:raise SystemExit(1)

if __name__=='__main__':main()

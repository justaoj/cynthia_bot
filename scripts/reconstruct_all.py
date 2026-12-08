"""Resumable exact-commit reconstructions, cached builds, no source-data edits."""
import collections
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time
from cache_simulator import cache,ROOT

SOURCE=Path.home()/'Downloads/data/replays'
OUT=ROOT/'runs/reconstructed_strict'
REPORT=ROOT/'runs/reconstruction/report.json'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((SOURCE/'accepted-manifest.json').read_text())
    groups=collections.defaultdict(list)
    for r in manifest['records']:groups[r['recordedVersion']].append(r)
    report={'source_battles':len(manifest['records']),'versions':len(groups),'completed':0,'strict_passed':0,'strict_failed':0,'cache_errors':[],
            'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'results':[]}
    for commit,records in sorted(groups.items(),key=lambda item:-len(item[1])):
        pending=[]
        for r in records:
            target=OUT/(r['id']+'.json.gz')
            if target.exists():
                try:
                    old=json.loads(gzip.decompress(target.read_bytes()))
                    if old.get('strict_validation',{}).get('passed') and old.get('audit_schema',0)>=3:
                        report['results'].append({'id':r['id'],'passed':True,'decisions':len(old['decisions']),'resumed':True});report['completed']+=1;report['strict_passed']+=1;continue
                except (OSError,ValueError):pass
            pending.append({'id':r['id'],'raw':str(SOURCE/'raw'/(r['id']+'.json')),'output':str(target)})
        if not pending:continue
        try:built=cache(commit)
        except Exception as e:
            report['cache_errors'].append({'commit':commit,'battles':len(pending),'error':str(e)});REPORT.write_text(json.dumps(report,indent=2));continue
        job=ROOT/'runs/reconstruction'/('jobs_'+commit+'.json');job.write_text(json.dumps(pending))
        with (ROOT/'runs/reconstruction'/('node_'+commit+'.stderr')).open('w') as err:
            proc=subprocess.Popen(['node',str(ROOT/'scripts/reconstruct.cjs'),str(built),'--batch',str(job)],stdout=subprocess.PIPE,stderr=err,text=True)
            for line in proc.stdout:
                result=json.loads(line);report['results'].append(result);report['completed']+=1
                report['strict_passed' if result.get('passed') else 'strict_failed']+=1
                REPORT.write_text(json.dumps(report,indent=2))
            if proc.wait():report['cache_errors'].append({'commit':commit,'error':'Node batch exited nonzero'})
        print(json.dumps({k:report[k] for k in ('completed','strict_passed','strict_failed')}),flush=True)
    report['finished']=True;report['passed']=report['strict_passed']==report['source_battles'];REPORT.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()

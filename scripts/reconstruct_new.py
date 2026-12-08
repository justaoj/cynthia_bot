"""Consume new public downloads into strict snapshots while collection continues."""
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from cache_simulator import ROOT,cache

SOURCE=ROOT/'runs/collection/top200'
OUT=ROOT/'runs/reconstructed_new'
STATE=ROOT/'runs/reconstruction/new'


def write(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,separators=(',',':'))+'\n');tmp.replace(path)


def main():
    OUT.mkdir(parents=True,exist_ok=True);STATE.mkdir(parents=True,exist_ok=True)
    journal=STATE/'results.jsonl';rows={}
    if journal.exists():
        for line in journal.read_text().splitlines():
            try:r=json.loads(line);rows[r['id']]=r
            except ValueError:pass
    started=time.monotonic();driver=ROOT/'scripts/reconstruct.cjs';codehash=hashlib.sha256(driver.read_bytes()).hexdigest()
    def save(finished=False):
        accepted=[r for r in rows.values() if r.get('passed')]
        report={'processed':len(rows),'strict_passed':len(accepted),'strict_failed':sum(not r.get('passed') for r in rows.values()),
                'reconstructor_sha256':codehash,'finished':finished,'seconds_this_run':time.monotonic()-started}
        write(STATE/'report.json',report);write(STATE/'accepted.json',accepted)
        return report
    with journal.open('a') as log:
        while True:
            groups=collections.defaultdict(list);rawpaths=sorted((SOURCE/'raw').glob('*.json'))
            for path in rawpaths:
                old=rows.get(path.stem)
                if old and (old.get('passed') and Path(old['snapshot']).exists() or not old.get('passed') and old.get('driver_hash')==codehash):continue
                data=json.loads(path.read_text());version=re.search(r'^>version ([0-9a-f]{40})',data.get('inputlog',''),re.M)
                start=next((l[7:] for l in data.get('inputlog','').splitlines() if l.startswith('>start ')),None)
                valid_format=start is not None and json.loads(start).get('formatid')=='gen9randombattle'
                metadata={'id':data['id'],'raw':str(path),'snapshot':str(OUT/(data['id']+'.json.gz')),
                          'raw_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'uploadtime':data.get('uploadtime'),
                          'players':data.get('players'),'driver_hash':codehash}
                if not version or not valid_format:
                    metadata.update(passed=False,error='missing exact version or nonstandard format');rows[path.stem]=metadata;log.write(json.dumps(metadata)+'\n');log.flush();continue
                metadata['commit']=version.group(1);groups[version.group(1)].append(metadata)
            if not groups:
                complete=SOURCE/'download.json'
                finished=complete.exists() and json.loads(complete.read_text()).get('finished',False)
                save(finished)
                if finished:break
                time.sleep(10);continue
            for commit,pending in sorted(groups.items(),key=lambda x:-len(x[1])):
                try:built=cache(commit)
                except Exception as error:
                    for r in pending:
                        r.update(passed=False,error='cache build: '+str(error));rows[r['id']]=r;log.write(json.dumps(r)+'\n')
                    log.flush();save();continue
                for offset in range(0,len(pending),20):
                    batch=pending[offset:offset+20];job=STATE/'jobs.json';write(job,[{'id':r['id'],'raw':r['raw'],'output':r['snapshot']} for r in batch])
                    lookup={r['id']:r for r in batch}
                    with (STATE/'stderr.log').open('a') as errors:
                        proc=subprocess.Popen(['node',str(driver),str(built),'--batch',str(job)],cwd=ROOT,stdout=subprocess.PIPE,stderr=errors,text=True)
                        for line in proc.stdout:
                            result=json.loads(line);metadata=lookup[result['id']];metadata.update(passed=bool(result.get('passed')),decisions=result.get('decisions'),
                                error=result.get('error'),first_differences=result.get('first_differences',[]))
                            rows[metadata['id']]=metadata;log.write(json.dumps(metadata)+'\n');log.flush()
                        proc.wait()
                    report=save()
                    print(json.dumps(report),flush=True)


if __name__=='__main__':main()

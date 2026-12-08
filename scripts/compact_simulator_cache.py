"""Deduplicate identical immutable cache files without changing their bytes or paths."""
import hashlib
import json
import os
from pathlib import Path
import time
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]

def main():
    started=time.monotonic();seen={};linked=freed=checked=0
    for version in sorted((ROOT/'runs/simulators').iterdir()):
        if not (version/'CYNTHIA_SIMULATOR_COMMIT').exists():continue
        for parent,dirs,files in os.walk(version,followlinks=False):
            dirs[:]=[d for d in dirs if d!='node_modules']
            for name in files:
                path=Path(parent)/name
                if path.is_symlink() or name in {'setup.log','CYNTHIA_SIMULATOR_COMMIT'}:continue
                stat=path.stat()
                if stat.st_size<4096:continue
                digest=hashlib.sha256(path.read_bytes()).digest();key=(stat.st_size,digest);checked+=1
                previous=seen.get(key)
                if previous and previous.stat().st_ino!=stat.st_ino:
                    temp=path.with_name(path.name+'.dedup-tmp')
                    try:
                        os.link(previous,temp);os.replace(temp,path);linked+=1;freed+=stat.st_blocks*512
                    finally:
                        if temp.exists():temp.unlink()
                else:seen[key]=path
        report={'versions_through':version.name,'files_checked':checked,'files_linked':linked,'logical_bytes_reclaimed':freed,'seconds':time.monotonic()-started,'finished':False}
        atomic(ROOT/'runs/setup/cache_compaction.json',report)
    report['finished']=True;atomic(ROOT/'runs/setup/cache_compaction.json',report);print(json.dumps(report))

if __name__=='__main__':main()

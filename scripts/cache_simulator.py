"""Cache an exact permitted MIT simulator commit without changing the working vendor tree."""
import argparse
import os
import re
import subprocess
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def cache(commit):
    if not re.fullmatch(r'[0-9a-f]{40}',commit):raise ValueError('Expected a full commit SHA')
    destination=ROOT/'runs/simulators'/commit
    if (destination/'CYNTHIA_SIMULATOR_COMMIT').exists() and (destination/'dist/sim/battle.js').exists():return destination
    destination.mkdir(parents=True,exist_ok=True)
    with (destination/'setup.log').open('a') as log:
        subprocess.run(['git','fetch','--depth','1','origin',commit],cwd=ROOT/'vendor/pokemon-showdown',stdout=log,stderr=log,check=True)
        archive=destination/'source.tar'
        with archive.open('wb') as output:
            subprocess.run(['git','archive',commit],cwd=ROOT/'vendor/pokemon-showdown',stdout=output,stderr=log,check=True)
        with tarfile.open(archive) as tar:tar.extractall(destination,filter='data')
        archive.unlink()
        if not (destination/'node_modules').exists():(destination/'node_modules').symlink_to(ROOT/'vendor/pokemon-showdown/node_modules',target_is_directory=True)
        guard=ROOT/'runs/setup/no-auto-install';guard.mkdir(parents=True,exist_ok=True)
        blocker=guard/'npm'
        if not blocker.exists():blocker.write_text('#!/bin/sh\necho "Automatic dependency installation is disabled; audit dependencies first" >&2\nexit 1\n');blocker.chmod(0o755)
        env=dict(os.environ);env['PATH']=str(ROOT/'runs/setup/no-auto-install')+os.pathsep+env['PATH']
        subprocess.run(['node','build'],cwd=destination,stdout=log,stderr=log,check=True,env=env)
        (destination/'CYNTHIA_SIMULATOR_COMMIT').write_text(commit+'\n')
    return destination


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args();print(cache(a.commit))

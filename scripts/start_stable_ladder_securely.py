"""Start script-only ladder recovery with memory-only credential injection."""
import getpass,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 if not sys.stdin.isatty():raise RuntimeError('Non-echo terminal required')
 secret=getpass.getpass('Dedicated Showdown password (not echoed): ')
 if not secret:raise ValueError('Empty credential')
 env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CYNTHIA_PS_USERNAME':os.environ['CYNTHIA_PS_USERNAME'],'CYNTHIA_PS_PASSWORD':secret,'PYTHONPATH':str(ROOT),'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'};del secret
 folder=ROOT/'runs/pipeline/ladder_stability';folder.mkdir(parents=True,exist_ok=True)
 with (folder/'runner.log').open('a') as log:p=subprocess.Popen([str(ROOT/'.venv/bin/python3'),'-u','-m','scripts.run_stable_ladder'],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 del env
 print('Started stable ladder runner PID',p.pid,flush=True)
if __name__=='__main__':main()

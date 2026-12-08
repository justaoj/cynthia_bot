"""Memory-only credential injection; the secret never becomes a file or argument."""
import getpass,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 if not sys.stdin.isatty():raise RuntimeError('A non-echo terminal is required')
 secret=getpass.getpass('Dedicated Showdown password (not echoed): ')
 if not secret:raise ValueError('Empty credential')
 env={**os.environ,'CYNTHIA_PS_USERNAME':'your_bot_account','CYNTHIA_PS_PASSWORD':secret,'PYTHONPATH':str(ROOT),'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
 del secret
 out=ROOT/'runs/pipeline';out.mkdir(parents=True,exist_ok=True)
 with (out/'native_helpers.log').open('a') as log:
  p=subprocess.Popen([str(ROOT/'.venv/bin/python3'),'-u','-m','scripts.run_native_helpers'],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 del env
 print('Started checkpointed coordinator PID',p.pid,flush=True)
if __name__=='__main__':main()

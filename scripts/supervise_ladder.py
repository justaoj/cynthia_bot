"""Own a ladder runner process group and recover crashes without orphan workers."""
import argparse,fcntl,json,os,signal,subprocess,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PYTHON=str(ROOT/'.venv/bin/python3')


def backoff(restarts):return min(300,30*2**min(restarts,4))

def event(path,kind,**fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as stream:stream.write(json.dumps({'at':time.time(),'event':kind,**fields})+'\n')

def group_exists(pgid):
    try:os.killpg(pgid,0);return True
    except ProcessLookupError:return False
    except PermissionError:
        # macOS can report EPERM for a disappearing group after its leader
        # exits. Inspect process IDs/groups/states only; never process arguments.
        rows=subprocess.check_output(['ps','-axo','pid=,pgid=,stat='],text=True).splitlines()
        return any(int(parts[1])==pgid and not parts[2].startswith('Z') for line in rows if len(parts:=line.split())==3)

def stop_group(proc,grace=5):
    # The leader can already have exited while a worker still owns the group.
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:pass
    until=time.monotonic()+grace
    while group_exists(proc.pid) and time.monotonic()<until:
        proc.poll();time.sleep(.02)
    if group_exists(proc.pid):
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    proc.wait()  # Popen.wait invokes waitpid and reaps the direct runner child.
    # Reap any other direct children in this group; macOS reaps orphaned
    # grandchildren through launchd rather than Linux's subreaper facility.
    while True:
        try:
            pid,_=os.waitpid(-proc.pid,os.WNOHANG)
            if not pid:break
        except ChildProcessError:break


def fatal_login_failure(output):
    report=output/'report.json'
    if report.exists():
        try:
            failure=json.loads(report.read_text()).get('failure') or {}
            if failure.get('fatal_authentication'):return True
        except (OSError,ValueError):pass
    # Legacy runner reports only an exit code. Inspect its most recent client
    # diagnostic internally; never echo or copy server/login text into this log.
    logs=list(output.glob('client_*.log'))
    if logs:
        with max(logs,key=lambda p:p.stat().st_mtime_ns).open('rb') as stream:
            stream.seek(0,2);stream.seek(max(0,stream.tell()-8192));tail=stream.read().decode(errors='replace')
        return any(marker in tail for marker in ['Showdown authentication failed','Showdown login/authentication failure','This account is prohibited'])
    return False


def supervise(command,output,max_restarts=40,wait=None,stop=None):
    if not 0<=max_restarts<=40:raise ValueError('Restart limit must be between 0 and 40')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);log=output/'supervisor.jsonl'
    lock=(output/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stop=stop or threading.Event();wait=wait or stop.wait;received={'signal':None};old={};proc=None;awake=None
    def request(signum,frame):received['signal']=signum;stop.set()
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT,signal.SIGTERM):old[sig]=signal.signal(sig,request)
    try:
        if sys.platform=='darwin':
            awake=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],env={'PATH':'/usr/bin:/bin'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for restart in range(max_restarts+1):
            if stop.is_set():break
            proc=subprocess.Popen(command,cwd=ROOT,start_new_session=True)
            event(log,'started',pid=proc.pid,restart=restart)
            while proc.poll() is None and not stop.wait(.1):pass
            if stop.is_set():
                signum=received['signal'] or signal.SIGTERM
                event(log,'forwarded_signal',signal=signum,pgid=proc.pid)
                try:os.killpg(proc.pid,signum)
                except ProcessLookupError:pass
                stop_group(proc);return 128+signum
            code=proc.wait();stop_group(proc)
            event(log,'exited',returncode=code,restart=restart)
            if code==0:return 0
            if code==79:
                event(log,'terminal_completed_smoke_failure');return 79
            if code==78 or fatal_login_failure(output):
                event(log,'terminal_authentication_or_configuration_failure');return 78
            if restart==max_restarts:event(log,'restart_limit',restarts=restart);return code if code>0 else 1
            delay=backoff(restart);event(log,'retry_wait',seconds=delay,restart=restart+1)
            if wait(delay):break
        return 128+(received['signal'] or signal.SIGTERM)
    finally:
        if proc is not None and (proc.poll() is None or group_exists(proc.pid)):stop_group(proc)
        if awake is not None:
            awake.terminate();awake.wait()
        for sig,handler in old.items():signal.signal(sig,handler)
        event(log,'supervisor_stopped')
        lock.close()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);p.add_argument('--smoke',action='store_true');p.add_argument('--max-restarts',type=int,default=40);a=p.parse_args()
    if not all(os.environ.get(k) for k in ['CYNTHIA_PS_USERNAME','CYNTHIA_PS_PASSWORD']):
        print('Environment credentials missing; public runner not started',flush=True);raise SystemExit(78)
    from cynthia.client.snow_main_v134 import userid
    if userid(os.environ['CYNTHIA_PS_USERNAME'])==userid(os.environ.get('CYNTHIA_PS_PROHIBITED_USERID','')) !='':raise SystemExit(78)
    module='scripts.run_ladder_smoke' if a.smoke else 'scripts.run_public_ladder'
    command=[PYTHON,'-u','-m',module,'--output',str(a.output)]
    raise SystemExit(supervise(command,a.output,a.max_restarts))
if __name__=='__main__':main()

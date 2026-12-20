import json,os,signal,subprocess,sys,time
from pathlib import Path
from scripts.supervise_ladder import supervise,backoff


def test_crashing_runner_restarts_then_clean_exit_reaps_children(tmp_path):
    count=tmp_path/'count';waits=[]
    code="from pathlib import Path;import sys;p=Path(sys.argv[1]);n=int(p.read_text()) if p.exists() else 0;p.write_text(str(n+1));raise SystemExit(7 if n<2 else 0)"
    assert supervise([sys.executable,'-c',code,str(count)],tmp_path,wait=lambda delay:waits.append(delay) or False)==0
    assert count.read_text()=='3' and waits==[30,60]
    events=[json.loads(x) for x in (tmp_path/'supervisor.jsonl').read_text().splitlines()]
    assert [x['returncode'] for x in events if x['event']=='exited']==[7,7,0]
    for row in events:
        if row['event']=='started':
            try:os.waitpid(row['pid'],os.WNOHANG)
            except ChildProcessError:pass
            else:raise AssertionError('Runner was not reaped')
    assert [backoff(i) for i in range(7)]==[30,60,120,240,300,300,300]


def test_hung_runner_and_worker_receive_signal_and_supervisor_exits(tmp_path):
    # Exercise the actual signal handler, not a mocked kill or fake process.
    pidfile=tmp_path/'worker.pid'
    child="import subprocess,sys,time;from pathlib import Path;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(999)']);Path(sys.argv[1]).write_text(str(p.pid));time.sleep(999)"
    harness="from scripts.supervise_ladder import supervise;import sys;raise SystemExit(supervise([sys.executable,'-c',sys.argv[1],sys.argv[2]],sys.argv[3]))"
    proc=subprocess.Popen([sys.executable,'-c',harness,child,str(pidfile),str(tmp_path)])
    try:
        until=time.monotonic()+10
        while not pidfile.exists() and time.monotonic()<until:time.sleep(.02)
        assert pidfile.exists();proc.send_signal(signal.SIGTERM);assert proc.wait(timeout=15)==143
        events=[json.loads(x) for x in (tmp_path/'supervisor.jsonl').read_text().splitlines()]
        assert any(x['event']=='forwarded_signal' and x['signal']==signal.SIGTERM for x in events)
        worker=int(pidfile.read_text())
        result=subprocess.run(['ps','-p',str(worker),'-o','stat='],capture_output=True,text=True)
        assert not result.stdout.strip(),'Worker survived supervised shutdown'
    finally:
        if proc.poll() is None:proc.kill();proc.wait()


def test_clean_runner_does_not_restart_and_logs_no_environment_secret(tmp_path,monkeypatch):
    monkeypatch.setenv('CYNTHIA_PS_PASSWORD','synthetic-never-log')
    assert supervise([sys.executable,'-c','raise SystemExit(0)'],tmp_path)==0
    text=(tmp_path/'supervisor.jsonl').read_text()
    assert 'synthetic-never-log' not in text and 'retry_wait' not in text


def test_smoke_missing_credentials_skips_before_login_or_source_changes(tmp_path,monkeypatch):
    from scripts import run_ladder_smoke as smoke
    monkeypatch.setattr(smoke,'ROOT',tmp_path)
    monkeypatch.delenv('CYNTHIA_PS_USERNAME',raising=False);monkeypatch.delenv('CYNTHIA_PS_PASSWORD',raising=False)
    r=smoke.run(Path('runs/ladder/part0_smoke20'))
    assert r['skipped'] and r['games']==0 and not r['complete']
    assert json.loads((tmp_path/'runs/ladder/part0_smoke20/preflight.json').read_text())['secret_values_recorded'] is False


def test_fatal_authentication_exit_is_not_restarted(tmp_path):
    waits=[]
    code=supervise([sys.executable,'-c','raise SystemExit(78)'],tmp_path,max_restarts=2,wait=lambda delay:waits.append(delay) or False)
    assert code==78 and waits==[]
    rows=[json.loads(x) for x in (tmp_path/'supervisor.jsonl').read_text().splitlines()]
    assert len([r for r in rows if r['event']=='started'])==1


def test_legacy_runner_authentication_failure_is_terminal_without_logging_text(tmp_path):
    waits=[];legacy=tmp_path/'client_1.log'
    code="from pathlib import Path;import sys;Path(sys.argv[1]).write_text('RuntimeError: Showdown authentication failed');raise SystemExit(1)"
    result=supervise([sys.executable,'-c',code,str(legacy)],tmp_path,max_restarts=2,wait=lambda delay:waits.append(delay) or False)
    assert result==78 and waits==[]
    text=(tmp_path/'supervisor.jsonl').read_text()
    assert 'Showdown authentication failed' not in text

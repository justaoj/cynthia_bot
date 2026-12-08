"""Interleaved own-engine microbenchmark, never playing-strength evidence."""
import argparse,hashlib,json,os,random,selectors,statistics,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TARGETS={'pr29':'runs/engine/versions/struggle_pr29','overlay':'runs/engine/versions/lompta_overlay_7d50','perf':'runs/engine/versions/lompta_perf_2034'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,indent=2)+'\n')
def worker():
 import poke_engine
 from poke_engine import State,monte_carlo_tree_search
 package=Path(poke_engine.__file__).parent;identity={'module':str(package),'binary_sha256':digest(next(package.glob('*.so')))}
 print(json.dumps({'ready':True,'identity':identity}),flush=True)
 for line in sys.stdin:
  q=json.loads(line)
  if q.get('stop'):return
  try:
   state=State.from_string(q['state']);wall=time.perf_counter();cpu=time.process_time()
   options={'iterations':q['iterations']} if q.get('iterations') else {'duration_ms':q['duration_ms']}
   result=monte_carlo_tree_search(state,threads=1,**options);elapsed=time.perf_counter()-wall;cpu_seconds=time.process_time()-cpu
   answer={'visits':result.total_visits,'root_visits':sum(m.visits for m in result.side_one),'seconds':elapsed,'process_cpu_seconds':cpu_seconds,'side_one_options':sorted(m.move_choice for m in result.side_one),'side_two_options':sorted(m.move_choice for m in result.side_two)}
  except BaseException as e:
   if isinstance(e,(KeyboardInterrupt,SystemExit)):raise
   answer={'error':type(e).__name__+': '+str(e)}
  print(json.dumps(answer),flush=True)
def rpc(proc,message=None):
 if message is not None:proc.stdin.write(json.dumps(message)+'\n');proc.stdin.flush()
 with selectors.DefaultSelector() as selector:
  selector.register(proc.stdout,selectors.EVENT_READ)
  if not selector.select(20):raise TimeoutError('Own native microbenchmark worker did not respond')
 line=proc.stdout.readline()
 if not line:raise RuntimeError('Own native microbenchmark worker exited')
 return json.loads(line)
def fixtures(path):
 if path.exists():return json.loads(path.read_text())
 from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
 from cynthia.eval.simulator import Simulator
 from cynthia.eval.gates import tracker_gate_passes
 assert tracker_gate_passes();rows=[]
 for seed in range(55000,55010):
  with Simulator() as sim:
   state=sim.call(op='init',seed=[seed,2026,12,7],p1={'seed':[seed,0,2026,1]},p2={'seed':[seed,0,2026,2]})
   view=state['views'][0];t=LivePressureMovesTracker('p1');t.feed(view['log']);t.update_request(view['request']);p=LivePressureMovesFloor(500,4,seed=seed);world=p.build_world(t,view['request'],seed*1000);rows.append({'seed':seed,'state':p.convert_world(world).to_string()})
 save(path,rows);return rows
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',default='runs/engine/native_throughput_v19.json');a=p.parse_args();output=ROOT/a.output
 while not all((ROOT/TARGETS[name]/'source_provenance.json').exists() and json.loads((ROOT/TARGETS[name]/'source_provenance.json').read_text()).get('build_complete') for name in ('overlay','perf')):time.sleep(5)
 cases=fixtures(ROOT/'runs/engine/native_throughput_fixtures_v19.json');children={};identities={};files=[];rows=[];rng=random.Random(20261207)
 try:
  for name,target in TARGETS.items():
   log=(ROOT/f'runs/engine/native_throughput_{name}_v19.log').open('a');files.append(log);env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper()};env['PYTHONPATH']=str(ROOT/target)+os.pathsep+str(ROOT)
   proc=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'--worker'],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,bufsize=1);children[name]=proc;ready=rpc(proc);assert ready['ready'];identities[name]=ready['identity'];assert identities[name]['binary_sha256']==digest(next((ROOT/target/'poke_engine').glob('*.so')))
  for repetition in range(3):
   for index,case in enumerate(cases):
    names=list(TARGETS);rng.shuffle(names)
    for name in names:
     r=rpc(children[name],{'state':case['state'],'duration_ms':250});rows.append({'variant':name,'fixture':index,'repetition':repetition,**r})
  iteration_checks={name:rpc(proc,{'state':cases[0]['state'],'iterations':1000}) for name,proc in children.items()}
 finally:
  for proc in children.values():
   if proc.poll() is None:
    try:proc.stdin.write(json.dumps({'stop':True})+'\n');proc.stdin.flush();proc.wait(timeout=3)
    except (BrokenPipeError,subprocess.TimeoutExpired):proc.kill();proc.wait()
  for f in files:f.close()
 summary={}
 for name in TARGETS:
  group=[r for r in rows if r['variant']==name];good=[r for r in group if 'error' not in r];visits=sum(r['visits'] for r in good);wall=sum(r['seconds'] for r in good);cpu=sum(r['process_cpu_seconds'] for r in good)
  summary[name]={'searches':len(group),'errors':len(group)-len(good),'total_visits':visits,'native_wall_seconds':wall,'native_process_cpu_seconds':cpu,'visits_per_wall_second':visits/wall if wall else None,'visits_per_process_cpu_second':visits/cpu if cpu else None}
 menu_differences=[]
 for repetition in range(3):
  for index in range(len(cases)):
   group={r['variant']:r for r in rows if r['fixture']==index and r['repetition']==repetition}
   for name in ('overlay','perf'):
    if any(group[name].get(k)!=group['pr29'].get(k) for k in ('side_one_options','side_two_options')):menu_differences.append({'variant':name,'fixture':index,'repetition':repetition})
 record={'diagnostic_only':True,'no_promotion':True,'scope':'Ten fixed public-only sampled initial6v6 states; interleaved serial250ms own-library calls,1persistent CPU worker/1native thread per variant. Throughput and API sanity only,not strength or complete mechanics. No opponent source or process used.','identities':identities,'summary':summary,'iteration_checks':iteration_checks,'root_menu_differences':menu_differences,'source_sha256':digest(Path(__file__)),'fixture_sha256':digest(ROOT/'runs/engine/native_throughput_fixtures_v19.json'),'rows':rows}
 save(output,record);print(json.dumps({k:v for k,v in record.items() if k not in {'rows'}},indent=2))
if __name__=='__main__':
 if '--worker' in sys.argv:worker()
 else:main()

"""Direct selected-native root options versus independent simulator requests."""
import copy,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'runs/engine/versions/struggle_pr29'))
import poke_engine
from poke_engine import monte_carlo_tree_search
from cynthia.engine.context_v4 import convert_context
from cynthia.engine.mechanics import correct_frame
from cynthia.engine.worlds import World
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.eval.simulator import Simulator
rows=[]
for restriction in ('encore','disable','taunt','torment','lockedmove'):
 with Simulator() as sim:
  move='splash' if restriction=='lockedmove' else restriction
  state=sim.call(op='init',seed=[29,101,23,71],p1={'team':[{'species':'Mew','ability':'Synchronize','moves':[move,'splash']}]},p2={'team':[{'species':'Garchomp' if restriction=='lockedmove' else 'Mew','ability':'Rough Skin' if restriction=='lockedmove' else 'Synchronize','moves':['outrage' if restriction=='lockedmove' else 'tackle','splash']}]})
  for one in (['move 2'] if restriction=='lockedmove' else ['move 2','move 1']):
   state=sim.call(op='choose',side='p1',choice=one);state=sim.call(op='choose',side='p2',choice='move 1')
  view=state['views'][0];t=LivePressureMovesTracker('p1');t.feed(view['log']);t.update_request(view['request']);frame=sim.call(op='frame')
  for i,sid in enumerate(('p1','p2')):frame['sides'][i]['last_move']=t.last_move.get(sid,'none')
  foe=frame['sides'][1];active=foe['pokemon'][foe['active_index']]
  for m in active['moves']:m['disabled']=False
  for i,sid in enumerate(('p1','p2')):
   side=frame['sides'][i];side['pokemon'][side['active_index']]['volatiles']=copy.deepcopy(t.sides[sid].pokemon[t.sides[sid].active].volatiles)
  frame=correct_frame(World(frame,0,{}),t,view['request']).frame
  native=convert_context(frame);result=monte_carlo_tree_search(native,iterations=50,threads=1);options=[m.move_choice for m in result.side_two];actual=sorted(set(x.removesuffix('-tera') for x in options));request=state['views'][1]['request'];expected=sorted(m['id'] for m in request['active'][0]['moves'] if not m.get('disabled') and m.get('pp',1)>0)
  rows.append({'restriction':restriction,'oracle_allowed_moves':expected,'native_allowed_moves':actual,'native_options':options,'matched':expected==actual,'public_last_move':t.last_move.get('p2'),'public_log':view['log'],'oracle_request':request,'native_volatiles':sorted(native.side_two.volatile_statuses)})
package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));assert hashlib.sha256(binary.read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
record={'diagnostic_only':True,'no_runtime_change':True,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'scope':'Simulator truth is fixture/score only. Native foe move disabled flags are reset as in the current adapter. Tera variants ignored for move-ID comparison. No native99% or strength pass.','rows':rows};Path('runs/engine/root_restrictions_v29b.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps([{k:v for k,v in r.items() if k not in ('public_log','oracle_request')} for r in rows]))

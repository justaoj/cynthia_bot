"""Actual simulator labels for conditional bench recovery; never policy inputs."""
import copy,json
from pathlib import Path
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.engine.worlds import priors,canonical
from cynthia.eval.simulator import Simulator
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]

def probe(kind):
 species='mienshao' if kind=='regenerator' else 'altaria'
 sets=priors().data['species'][species]['sets']
 candidate=next(c for c in sets if c['ability']==kind and (kind!='naturalcure' or 'willowisp' in c['moves']))
 team=copy.deepcopy(candidate);team['teraType']=team.pop('tera_type');team['moves']=candidate['moves']
 own={'species':'Snorlax','ability':'Immunity','moves':['tackle','splash','glare'],'item':''}
 with Simulator() as sim:
  s=sim.call(op='init',seed=[48,19,37,11],p1={'team':[own]},p2={'team':[team,{'species':'Kingambit','ability':'Defiant','moves':['splash']}]})
  t=BorrowedMovesTracker('p1');p=DamageSearchFloor(5,1,seed=480019);offset=0
  def feed():
   nonlocal offset
   v=s['views'][0];delta=v['log'][offset:];offset=len(v['log']);t.feed(delta);t.update_request(v['request']);p.observe_public(delta,'p1');return v['request']
  r=feed()
  plans=[('move 1','move '+str(team['moves'].index('knockoff')+1))]*2+[('move 2','move '+str(team['moves'].index('uturn')+1))] if kind=='regenerator' else [('move 3','move '+str(team['moves'].index('willowisp')+1)),('move 2','switch 2')]
  for one,two in plans:
   s=sim.call(op='choose',side='p1',choice=one);s=sim.call(op='choose',side='p2',choice=two);r=feed()
   if s['views'][1]['request'].get('forceSwitch'):
    s=sim.call(op='choose',side='p2',choice='switch 2');r=feed()
  truth=sim.call(op='frame');real=next(m for m in truth['sides'][1]['pokemon'] if canonical(m['id'])==species)
  for memory in (p.speed_memory,p.item_memory,p.damage_memory):memory.start(t,r)
  rows=[]
  for seed in range(480000,480050):
   try:w=p.build_world(t,r,seed)
   except ValueError:continue
   if any(c['ability']=='illusion' for c in w.sampled_sets):continue
   mon=next((m for m in w.frame['sides'][1]['pokemon'] if canonical(m['id'])==species and m.get('ability')==kind),None)
   if mon:
    rows.append({'world_seed':seed,'parent':mon,'actual_label':real,'sampled_sets':w.sampled_sets});break
  return {'kind':kind,'public_log':s['views'][0]['log'],'own_request':r,'identity_confirmed':t.inference.appearance_confirmed,'confirmed_exit_facts':t.public_mechanics.get('bench_recovery'),'examples':rows}

def main():
 rows=[probe(kind) for kind in ['regenerator','naturalcure']];out=ROOT/'runs/engine/bench_conversion_development_v48.json';atomic(out,rows)
 for row in rows:
  print(row['kind'],'identity',row['identity_confirmed'],'confirmed_exit',row['confirmed_exit_facts'])
  for x in row['examples']:print(json.dumps({'seed':x['world_seed'],'parent':{k:x['parent'].get(k) for k in ['name','hp','maxhp','status','ability','hp_interval']},'actual':{k:x['actual_label'].get(k) for k in ['name','hp','maxhp','status','ability']}}))
if __name__=='__main__':main()

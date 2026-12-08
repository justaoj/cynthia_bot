"""Refine fixed audit cases; keep root damage rankings distinct from native MCTS."""
import collections,gzip,hashlib,json,subprocess,time
from pathlib import Path
from poke_engine import calculate_damage
from cynthia.engine.convert import convert
ROOT=Path(__file__).resolve().parents[1]
def norm(value):return [[row[0],row[0]] if row is not None and len(row)==1 else row for row in value]
def native(frame,moves,order):return norm([list(x) if x is not None else None for x in calculate_damage(convert(frame),*moves,order)])
def main():
 out=ROOT/'runs/engine/damage_causes_v102';out.mkdir(exist_ok=True);path=out/'cases.jsonl';old=[json.loads(x) for x in (ROOT/'runs/engine/damage_causes_v98/cases.jsonl').read_text().splitlines()];saved={}
 if path.exists():saved={r['index']:r for r in map(json.loads,path.read_text().splitlines())}
 process=subprocess.Popen(['node','scripts/damage_numeric_oracle_v102.cjs'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);cache={};start=time.time()
 try:
  with path.open('a') as stream:
   for r in old:
    if not r['legacy_mismatch'] or r['index'] in saved:continue
    if r['file'] not in cache:cache[r['file']]=json.loads(gzip.decompress((ROOT/r['file']).read_bytes()))
    case=cache[r['file']]['positions'][r['within_file']];aligned=norm(r['native_api_order_aligned']);want=r['showdown_first_hit_repaired'];labels=[];proofs=[];order=case['side_one_moves_first']
    if r['move_metadata'][0]['priority']!=r['move_metadata'][1]['priority']:order=r['move_metadata'][0]['priority']>r['move_metadata'][1]['priority']
    for i in range(2):
     if r['showdown_legacy'][i] is None or any(v is None for v in r['showdown_legacy'][i]):label='audit_missing_reference'
     elif norm([r['native_legacy'][i]])[0]==r['showdown_legacy'][i] and r['native_legacy'][i]!=r['showdown_legacy'][i]:label='audit_fixed_damage_shape'
     elif aligned[i]==want[i]:label='audit_order' if r['native_legacy'][i]!=r['showdown_legacy'][i] else 'matched'
     elif not r['oracle_roundtrip_matches']:label='unresolved_missing_saved_state'
     elif any(v[i]==aligned[i] for v in r['rounding_interventions'].values()):label='rounding'
     else:
      groups=[g for g,v in r['controlled_feature_ablations'].items() if g!='stat' and norm(v['native'])[i]==v['showdown'][i]]
      label=groups[0] if groups else 'unresolved'
     labels.append(label)
    q={'frame':case['frame'],'moves':case['moves'],'refine':'unresolved' in labels,'rank':r['oracle_roundtrip_matches']}
    process.stdin.write(json.dumps(q)+'\n');process.stdin.flush();extra=json.loads(process.stdout.readline());assert 'error' not in extra,extra
    if r['oracle_roundtrip_matches']:
     for i in range(2):
      if labels[i]!='unresolved':continue
      matched=[mode for mode,v in extra['rounding'].items() if v[i]==aligned[i]]
      if matched:labels[i]='rounding';proofs.append({'side':i,'rounding_modes':matched});continue
      for g,modes in extra['ablated_rounding'].items():
       target=norm(r['controlled_feature_ablations'][g]['native'])[i]
       matching=[mode for mode,value in modes.items() if value[i]==target]
       if matching:labels[i]=g;proofs.append({'side':i,'group_plus_rounding':g,'rounding_modes':matching});break
    rankings=[]
    for i,options in enumerate(extra['rankings']):
     vals=[]
     for opt in options:
      if any(v is None for v in opt['damage']):continue
      ids=case['moves'][:];ids[i]=opt['id'];prio=[r['move_metadata'][j]['priority'] for j in range(2)];prio[i]=opt['priority'];acts_first=order if prio[0]==prio[1] else prio[0]>prio[1]
      got=native(case['frame'],ids,acts_first)[i]
      if got is not None and len(got)==2:vals.append({'id':opt['id'],'native':got[0],'showdown':opt['damage'][0]})
     if vals:
      native_best={x['id'] for x in vals if x['native']==max(v['native'] for v in vals)};ps_best={x['id'] for x in vals if x['showdown']==max(v['showdown'] for v in vals)}
      rankings.append({'side':i,'options':vals,'native_best':sorted(native_best),'showdown_best':sorted(ps_best),'disjoint_best_damage_actions':not bool(native_best&ps_best),'best_set_changed':native_best!=ps_best})
    ko=[]
    for i in range(2):
     foe=case['frame']['sides'][1-i];hp=foe['pokemon'][int(foe['active_index'])]['hp']
     if aligned[i] and want[i] and len(aligned[i])==2 and None not in want[i]:ko.append({'side':i,'normal_max_ko_changed':(aligned[i][0]>=hp)!=(want[i][0]>=hp),'critical_max_ko_changed':(aligned[i][1]>=hp)!=(want[i][1]>=hp)})
    row={'index':r['index'],'side_labels':labels,'supplementary_intervention_proofs':proofs,'raw_damage_rankings':rankings,'maximum_damage_ko_checks':ko,'native_mcts_counterfactual':'UNMEASURED; damage ranking is not native MCTS, excludes status/switch/Tera/multiturn effects','oracle_roundtrip_matches':r['oracle_roundtrip_matches']}
    stream.write(json.dumps(row,separators=(',',':'))+'\n');stream.flush();saved[row['index']]=row
    if len(saved)%50==0:
     status={'complete_mismatches':len(saved),'target':5373,'finished':False,'elapsed_this_run':time.time()-start};(out/'status.json').write_text(json.dumps(status)+'\n');print(json.dumps(status),flush=True)
  (out/'status.json').write_text(json.dumps({'complete_mismatches':len(saved),'target':5373,'finished':True,'elapsed_this_run':time.time()-start})+'\n')
 finally:process.stdin.close();process.wait(timeout=30)
if __name__=='__main__':main()

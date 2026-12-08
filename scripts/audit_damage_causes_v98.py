"""Original, checkpointed cause audit of the fixed 10,000 historical positions.
Attribution uses controlled feature removal, not feature occurrence counts.
Unexplained cases and incomplete oracle reconstructions remain explicit.
"""
import argparse,collections,gzip,hashlib,json,subprocess,time
from pathlib import Path
import poke_engine
from poke_engine import calculate_damage
from cynthia.engine.convert import convert
ROOT=Path(__file__).resolve().parents[1]
GROUPS=['stat','item','ability','volatile','field','Tera']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def native(f,m,order):return [list(x) if x is not None else None for x in calculate_damage(convert(f),*m,order)]
def normalized(value):
 result=[]
 for row in value:
  if row is not None and len(row)>2 and len(set(row))==1:row=[row[0],row[0]]
  result.append(row)
 return result
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--positions',type=int,default=10000);a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
 journal=out/'cases.jsonl';seen={}
 if journal.exists():
  for line in journal.read_text().splitlines():
   r=json.loads(line);assert r['index'] not in seen;seen[r['index']]=r
 process=subprocess.Popen(['node',str(ROOT/'scripts/damage_frame_oracle_v98.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
 started=time.time();counts=collections.Counter();n=0
 try:
  with journal.open('a') as stream:
   for path in sorted((ROOT/'runs/engine/positions_v2').glob('game_*.json.gz')):
    data=json.loads(gzip.decompress(path.read_bytes()))
    for within,case in enumerate(data['positions']):
     if n>=a.positions:break
     index=n;n+=1
     if index in seen:continue
     raw=native(case['frame'],case['moves'],case['side_one_moves_first']);expected=case['showdown_damage'];mismatch=raw!=expected
     q={'frame':case['frame'],'moves':case['moves'],'rounding':mismatch,'ablations':GROUPS if mismatch else []}
     process.stdin.write(json.dumps(q)+'\n');process.stdin.flush();oracle=json.loads(process.stdout.readline())
     if 'error' in oracle:raise RuntimeError(oracle['error'])
     meta=oracle['move_metadata'];priority=[x['priority'] for x in meta];order=case['side_one_moves_first'] if priority[0]==priority[1] else priority[0]>priority[1]
     aligned=normalized(native(case['frame'],case['moves'],order));reference=oracle['repaired_first_hit'];roundtrip=oracle['baseline']==expected
     groups={}
     if mismatch:
      for group,value in oracle.get('ablations',{}).items():
       got=normalized(native(value['frame'],case['moves'],order))
       groups[group]={'native':got,'showdown':value['damage'],'full_residual_eliminated':got==value['damage'],'side_residual_eliminated':[got[i]==value['damage'][i] and aligned[i]!=reference[i] for i in range(2)]}
     row={'index':index,'file':str(path.relative_to(ROOT)),'within_file':within,'game_seed':data['seed'],'turn':case['turn'],'legacy_mismatch':mismatch,'native_legacy':raw,'showdown_legacy':expected,'oracle_roundtrip_matches':roundtrip,'native_api_order_aligned':aligned,'showdown_first_hit_repaired':reference,'priority_order_corrected':order!=case['side_one_moves_first'],'native_shape_normalized':normalized(raw)!=raw,'oracle_first_hit_repaired':reference!=oracle['baseline'],'rounding_interventions':oracle['rounding'] if mismatch else {},'controlled_feature_ablations':groups,'move_metadata':meta,'no_search_counterfactual_claim':True}
     stream.write(json.dumps(row,separators=(',',':'))+'\n');stream.flush();seen[index]=row
    counts=collections.Counter({'complete_cases':len(seen),'legacy_mismatches':sum(r['legacy_mismatch'] for r in seen.values()),'oracle_roundtrip_matches':sum(r['oracle_roundtrip_matches'] for r in seen.values())})
    status={**counts,'target':a.positions,'finished':len(seen)==a.positions,'elapsed_this_run':time.time()-started,'source_sha256':sha(__file__),'oracle_source_sha256':sha(ROOT/'scripts/damage_frame_oracle_v98.cjs'),'selected_binary':str(next(Path(poke_engine.__file__).parent.glob('*.so'))),'no_alternative_builds':True,'no_policy_changes':True}
    (out/'status.json').write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status),flush=True)
    if n>=a.positions:break
 finally:
  process.stdin.close();process.wait(timeout=30)
if __name__=='__main__':main()

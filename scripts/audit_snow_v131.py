"""Checkpointed Snow alias proof on the frozen10k; unchanged selected native only."""
import collections,gzip,hashlib,inspect,json,time
from pathlib import Path
import poke_engine
from poke_engine import State,calculate_damage
from cynthia.engine.convert import convert
from cynthia.engine.snow_state_v130 import normalize_weather_frame
ROOT=Path(__file__).resolve().parents[1]
def canonical(value):
 if isinstance(value,(str,int,float,bool,type(None))):return value
 if isinstance(value,(list,tuple,set)):return [canonical(v) for v in value]
 return {k:canonical(getattr(value,k)) for k in inspect.signature(type(value)).parameters}
def norm(v):return [[x[0],x[0]] if x is not None and len(x)==1 else x for x in v]
def native(state,moves,order):return [list(x) if x is not None else None for x in calculate_damage(state,*moves,order)]
def main():
 binary=next(Path(poke_engine.__file__).parent.glob('*.so'));sha=hashlib.sha256(binary.read_bytes()).hexdigest();assert sha=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
 rows=list(map(json.loads,(ROOT/'runs/engine/damage_causes_v98/cases.jsonl').read_text().splitlines()));assert len(rows)==10000
 cache={};counts=collections.Counter();changed=[];out=ROOT/'runs/engine/snow_audit_v131';out.mkdir(exist_ok=True);start=time.time()
 for b in rows:
  file=b['file']
  if file not in cache:cache[file]=json.loads(gzip.decompress((ROOT/file).read_bytes()))
  case=cache[file]['positions'][b['within_file']];frame=case['frame'];fixed=normalize_weather_frame(frame);state=convert(frame);raw=native(state,case['moves'],case['side_one_moves_first']);assert raw==b['native_legacy'],b['index'];counts['positions']+=1
  if fixed is frame:counts['non_snow_frames_identical']+=1;corrected=raw
  else:
   counts['snow_positions']+=1;after=convert(fixed);assert state.weather=='none' and after.weather=='snow';before_fields=canonical(state);after_fields=canonical(after);before_fields['weather']='snow';assert before_fields==after_fields,b['index'];counts['only_native_weather_field_changed']+=1
   corrected=native(after,case['moves'],case['side_one_moves_first']);order=case['side_one_moves_first'];p=[m['priority'] for m in b['move_metadata']]
   if p[0]!=p[1]:order=p[0]>p[1]
   aligned=norm(native(after,case['moves'],order));damage_changed=aligned!=norm(b['native_api_order_aligned']);counts['snow_damage_changed']+=damage_changed;counts['original_mismatches_with_snow']+=b['legacy_mismatch']
   changed.append({'index':b['index'],'legacy_mismatch':b['legacy_mismatch'],'before':norm(b['native_api_order_aligned']),'after':aligned,'reference':b['showdown_first_hit_repaired'],'damage_changed':damage_changed,'oracle_roundtrip_matches':b['oracle_roundtrip_matches'],'exact_after_aligned':aligned==b['showdown_first_hit_repaired']})
  counts['raw_exact_after']+=corrected==b['showdown_legacy']
  if counts['positions']%100==0:(out/'progress.json').write_text(json.dumps({'positions':counts['positions'],'target':10000,'finished':False})+'\n')
 report={'finished':True,'passed':True,'counts':dict(counts),'snow_cases':changed,'native_binary_sha256':sha,'all_10000_original_native_outputs_reproduced':True,'no_nonweather_constructor_differences':True,'no_tracker_changes':True,'scope':'Only snowscape -> snow in final candidate world. Existing active-weather damage-evidence abstention is preserved. Raw exact parity remains a separate gate; no MCTS counterfactual measured.','source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['cynthia/engine/snow_state_v130.py','scripts/audit_snow_v131.py','tests/test_snow_state_v130.py','scripts/snow_fixture_v130.cjs']},'elapsed_seconds':time.time()-start};(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'progress.json').write_text(json.dumps({'positions':10000,'target':10000,'finished':True})+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ['snow_cases','source_hashes']},indent=2))
if __name__=='__main__':main()

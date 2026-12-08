"""Post-benchmark reference review. No native builds or strength-score reads."""
import collections,gzip,hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def primary(labels):
 if any(x.startswith('unresolved') for x in labels):return 'unresolved'
 if any(x.startswith('audit_') for x in labels):return 'audit_semantics'
 return next((g for g in ['item','ability','volatile','field','Tera','rounding'] if g in labels),'audit_semantics')

def main():
 complete=json.loads((ROOT/'runs/eval/ability_damage_v106_vs_foulplay_400.json').read_text())
 assert complete.get('games')==400 and complete.get('supervision',{}).get('finished') is True,'Wait for complete supervised400; no concurrent diagnostic CPU load'
 del complete
 base={r['index']:r for r in map(json.loads,(ROOT/'runs/engine/damage_causes_v98/cases.jsonl').read_text().splitlines())}
 refined=list(map(json.loads,(ROOT/'runs/engine/damage_causes_v102/cases.jsonl').read_text().splitlines()))
 original=json.loads((ROOT/'runs/engine/damage_cause_summary_v110.json').read_text());counts=collections.Counter();witnesses=[];errors=[];cache={};start=time.time()
 process=subprocess.Popen(['node','scripts/damage_prehit_oracle_v127.cjs'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,cwd=ROOT)
 try:
  for row in refined:
   b=base[row['index']];labels=row['side_labels'][:];eligible=[]
   if b['oracle_roundtrip_matches']:
    for i,(native,ref) in enumerate(zip(b['native_api_order_aligned'],b['showdown_first_hit_repaired'])):
     if native==[0,0] and ref and all(isinstance(v,(int,float)) for v in ref) and ref[0]>0:eligible.append(i)
   if eligible:
    file=b['file']
    if file not in cache:cache[file]=json.loads(gzip.decompress((ROOT/file).read_bytes()))
    case=cache[file]['positions'][b['within_file']];order=case['side_one_moves_first'];p=[m['priority'] for m in b['move_metadata']]
    if p[0]!=p[1]:order=p[0]>p[1]
    request={'frame':case['frame'],'moves':case['moves'],'sides':eligible,'side_one_moves_first':order}
    process.stdin.write(json.dumps(request)+'\n');process.stdin.flush();answer=json.loads(process.stdout.readline())
    if isinstance(answer,dict) and 'error' in answer:errors.append({'index':row['index'],**answer})
    else:
     for side in answer:
      gates=[g for g in side['gates'] if g.get('blocked')]
      if gates:
       i=side['side'];foe=case['frame']['sides'][1-i];target=foe['pokemon'][int(foe['active_index'])]
       witnesses.append({'index':row['index'],'side':i,'move':case['moves'][i],'target_ability':target['ability'],'old_label':labels[i],'gates':gates,'native':b['native_api_order_aligned'][i],'old_on_hit_reference':b['showdown_first_hit_repaired'][i]});labels[i]='audit_pre_hit_gate'
   counts[primary(labels)]+=1
 finally:process.stdin.close();process.wait(timeout=30)
 counts['stat']=0;assert sum(counts.values())==5373
 report={
  'positions':10000,'original_mismatches':5373,'primary_categories':dict(counts),
  'top_five_requested_feature_categories':sorted([(k,v) for k,v in counts.items() if k not in ['audit_semantics','unresolved']],key=lambda x:-x[1])[:5],
  'assignment':original['primary_assignment_order'],
  'classification_change':'Only native-zero versus positive on-hit references, with exact reconstruction and an explicit independent pre-hit failure witness, are relabeled audit_pre_hit_gate. This is a comparator contract correction, not a native fix.',
  'before':original['primary_categories'],'blocked_side_witnesses':len(witnesses),'positions_with_blocked_witness':len({x['index'] for x in witnesses}),'witnesses':witnesses,'oracle_errors':errors,
  'limitations':['Feature dependencies can interact; primary categories are mutually exclusive accounting, not proof of unique implementation defects.','No historical MCTS counterfactual is measured.','Intrinsic history-sensitive Try callbacks are not called without required saved state.','Rounding interventions are evidence of numeric staging, not an independent full-turn simulator.'],
  'no_strength_scores_accessed':True,'no_candidate_changes':True,'elapsed_seconds':time.time()-start,
  'sources':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['scripts/damage_prehit_oracle_v127.cjs','scripts/review_damage_prehit_v127.py','scripts/damage_frame_oracle_v98.cjs','runs/engine/damage_cause_summary_v110.json']}}
 out=ROOT/'runs/engine/damage_cause_summary_v127.json';out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['primary_categories','top_five_requested_feature_categories','blocked_side_witnesses','positions_with_blocked_witness','oracle_errors','elapsed_seconds']}))
if __name__=='__main__':main()

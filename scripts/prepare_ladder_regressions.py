"""Extract historical public facts without inventing missing private requests."""
import collections,hashlib,json,re
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.battle.tracker import to_id
from cynthia.engine.worlds import priors
from cynthia.beliefs.model import Evidence
ROOT=Path(__file__).resolve().parents[1]
SPECS=[('Gen9RandomBattle-2026-12-08-bot_account-opponent_a.html','gen9randombattle-2726020274',[1,2,3,4,11,12,13]),('Gen9RandomBattle-2026-12-08-opponent_c-bot_account.html','gen9randombattle-2726032344',[18]),('Gen9RandomBattle-2026-12-08-opponent_b-bot_account.html','gen9randombattle-2726023591',[8,9,10,11,12])]
from scripts.replay_html import ReplayParser, extract

def gameplay(line):
 if not line.startswith('|'):return False
 event=line.split('|',2)[1]
 return (event.startswith('-') and event not in {'-message','-hint','-anim'}) or event in {'player','teamsize','gametype','gen','tier','start','turn','switch','drag','replace','move','faint','cant','upkeep','win','tie','detailschange'}

def active_facts(t,sid):
 side=t.sides[sid];m=side.pokemon.get(side.active)
 return {'species':m.species,'hp':m.hp,'maxhp':m.maxhp,'exact_hp':m.exact_hp,'boosts':dict(m.boosts),'revealed_moves':sorted(m.moves),'substitute':any('substitute' in k for k in m.volatiles),'item':m.item,'ability':m.ability} if m else None

def prepare():
 out=ROOT/'runs/positions/ladder_regressions';out.mkdir(parents=True,exist_ok=True);cases=[];sources=[]
 for filename,replay,turns in SPECS:
  source=Path.home()/'Downloads'/filename;log=extract(source);assert replay in source.read_text();lines=[l for l in log.splitlines() if gameplay(l)];own=next(l.split('|')[2] for l in lines if l.startswith('|player|') and to_id(l.split('|')[3])=='bot_account');foe='p2' if own=='p1' else 'p1'
  # Own-team facts revealed later may describe information the bot knew from its
  # initial private request; keep them separate from all opponent/prefix inputs.
  species={};own_moves=collections.defaultdict(set);own_tera={}
  for line in lines:
   p=line.split('|');event=p[1]
   if event in {'switch','drag','replace'} and p[2].startswith(own):species[p[2].split(': ',1)[1]]=p[3].split(',')[0]
   if event=='move' and p[2].startswith(own):own_moves[p[2].split(': ',1)[1]].add(to_id(p[3]))
   if event=='-terastallize' and p[2].startswith(own):own_tera[p[2].split(': ',1)[1]]=p[3]
  forensic=[]
  for name,sp in species.items():
   try:candidates=priors().posterior(to_id(sp),Evidence(moves=own_moves[name],tera_type=own_tera.get(name)))
   except (KeyError,ValueError):candidates=[]
   forensic.append({'name':name,'species':sp,'own_moves_observed_any_time':sorted(own_moves[name]),'own_tera_revealed':own_tera.get(name),'compatible_catalog_sets':len(candidates),'original_private_set_exact':False,'unique_catalog_candidate':len(candidates)==1,'catalog_is_not_an_original_request':True})
  t=AbilityMovesTracker(own);current_turn=0;prefix=[];battle_cases=[]
  for i,line in enumerate(lines):
   t.line(line);prefix.append(line)
   if line.startswith('|turn|'):
    current_turn=int(line.split('|')[2])
    if current_turn not in turns:continue
    future=[]
    for later in lines[i+1:]:
     if later.startswith('|turn|'):break
     p=later.split('|')
     if p[1] in {'move','switch','drag','cant'} and len(p)>2 and p[2].startswith(own):
      future.append({'kind':p[1],'name':p[3] if len(p)>3 else None});break
    case={'id':replay+':turn'+str(current_turn),'replay':replay,'turn':current_turn,'own_side':own,'prefix_lines':len(prefix),'public_prefix':'\n'.join(prefix)+'\n','snapshot':t.snapshot(),'own_active_public_facts':active_facts(t,own),'opponent_public_facts':active_facts(t,foe),'weather':t.weather,'weather_since':t.weather_since,'weather_turns_elapsed':t.snapshot().get('weather_turns_elapsed'),'historical_actual_action':future[0] if future else None,'exact_public_projection':True,'exact_private_request_available':False,'eligible_for_full_search_regression_gate':False,'missing_information':['original private-own request with full move slots/PP, items, abilities, Tera types, stats and switch order','original per-decision belief-memory and stochastic-search state'],'own_private_forensic_constraints':forensic}
    path=out/(replay+'_turn'+str(current_turn)+'.json');atomic(path,json.loads(json.dumps(case,default=list)));battle_cases.append(case['id']);cases.append(case)
  text='\n'.join(lines)+'\n';(out/(replay+'.public.log')).write_text(text)
  sources.append({'replay':replay,'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'requested_turns':turns,'cases':battle_cases,'original_private_requests_present':'|request|' in log,'own_private_forensic_constraints':forensic})
 assert len(cases)==13
 manifest={'prepared':True,'exact_full_search_positions':0,'public_state_cases':len(cases),'all_requested_turns_accounted_for':True,'sources':sources,'promotion_gate_ready':False,'reason':'Public replay projections are recovered, but the HTMLs omit original private-own requests and old timing logs omit information snapshots. Do not treat catalog inference as an exact historical private state.'};atomic(out/'manifest.json',manifest)
 return manifest
if __name__=='__main__':
 r=prepare();print(json.dumps({'public_state_cases':r['public_state_cases'],'exact_full_search_positions':r['exact_full_search_positions'],'promotion_gate_ready':r['promotion_gate_ready'],'sources':[{'replay':x['replay'],'own_set_ambiguities':[m for m in x['own_private_forensic_constraints'] if not m['unique_catalog_candidate']]} for x in r['sources']]}),flush=True)

"""Reproduce third-attempt failure; record only public/own-private diagnostic state.

No runtime repair or fourth model attempt. The failed family remains deferred.
"""
import json
from pathlib import Path
from scripts.audit_clean_episodes_v46 import configure
from cynthia.data.collect import atomic
from cynthia.engine.clean_episodes_v45 import CleanEpisodeFloor,episode_inference_view,episode_model
from scripts.audit_appearance_episodes_v31b import signature
ROOT=Path(__file__).resolve().parents[1]
SEED=620693

def moninfo(side):
 return {'active':side.active,'tera_used':side.tera_used,'pokemon':{n:{k:getattr(m,k) for k in ('species','hp','maxhp','tera','tera_type')} for n,m in side.pokemon.items()},'history':[{'name':h['apparent_name'],'species':h['observations'].get('species'),'tera':h['observations'].get('tera'),'moves':list(h['observations'].get('moves',{}))} for h in side.identity_history]}

def main():
 audit=configure();base_sim=audit.EpisodeSimulator;original=CleanEpisodeFloor.build_world;latest={};out=ROOT/'runs/engine/clean_episodes_failure_v54'
 class Capture(base_sim):
  def call(self,**query):
   value=super().call(**query)
   if 'views' in value:latest['views']=value['views']
   return value
 def capture(policy,tracker,request,draw):
  try:return original(policy,tracker,request,draw)
  except ValueError as error:
   if draw==SEED*100000+50 and tracker.own=='p2':
    view,hypothesis=episode_inference_view(tracker,draw);foe='p1';out.mkdir(parents=True,exist_ok=True);atomic(out/'public_fixture.json',{'seed':SEED,'draw':draw,'side':tracker.own,'public_log':latest['views'][1]['log'],'own_request':request,'error':str(error),'diagnostic_only':True});facts={'error':str(error),'model':signature(episode_model(tracker)),'hypothesis':hypothesis,'core':moninfo(tracker.sides[foe]),'inference':moninfo(tracker.inference.sides[foe]),'hypothesis_view':moninfo(view.sides[foe]),'public_mechanics':tracker.public_mechanics};atomic(out/'state_diagnosis.json',facts)
   raise
 audit.EpisodeSimulator=Capture;CleanEpisodeFloor.build_world=capture
 try:row=audit.game(SEED,500)
 finally:audit.EpisodeSimulator=base_sim;CleanEpisodeFloor.build_world=original
 old=json.loads((ROOT/'runs/engine/clean_episodes_random_calibration_v46/game_620693.json').read_text());assert row['decisions']==old['decisions']==50 and row['counts']==old['counts'];atomic(out/'exact_reproduction.json',{'verified':True,'decisions':row['decisions'],'counts':row['counts'],'same_saved_failure':True,'runtime_unchanged':True,'family_deferred_after_third_attempt':True});d=json.loads((out/'state_diagnosis.json').read_text());print(json.dumps({k:d[k] for k in ('error','hypothesis','core','inference','hypothesis_view')},indent=2))
if __name__=='__main__':main()

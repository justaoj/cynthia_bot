import copy

def test_successful_predecessor_prevents_followup_games(tmp_path,monkeypatch):
 from scripts import launch_cached_pp_studies_v41 as launch
 (tmp_path/'runs/pipeline').mkdir(parents=True);saved=[]
 monkeypatch.setattr(launch,'ROOT',tmp_path)
 monkeypatch.setattr(launch,'atomic',lambda p,d:saved.append(copy.deepcopy(d)))
 monkeypatch.setattr(launch,'prerequisites',lambda pre:True)
 def read(path):
  if path.endswith('cached_pp_trials_v41.json'):return {'trials':[]}
  if path.endswith('borrowed_damage_500_vs_foulplay_400.json'):return {'external_better_than_foulplay_gate_pass':True}
  return {'finished':True}
 monkeypatch.setattr(launch,'read',read);monkeypatch.setattr(launch,'previous_completed_gate',lambda *a:True)
 def forbidden(*a,**kw):raise AssertionError('A successful predecessor must not start follow-up games')
 monkeypatch.setattr(launch.subprocess,'Popen',forbidden);launch.main()
 assert saved[-1]['finished'] and saved[-1]['no_strength_games_started'] and saved[-1]['stage']=='predecessor_satisfied_target_no_followup'


def test_unstarted_followup_closes_external_guard(tmp_path,monkeypatch):
 from scripts import launch_verified_cached_pp_external_v41 as launch
 (tmp_path/'runs/pipeline').mkdir(parents=True);saved=[]
 monkeypatch.setattr(launch,'ROOT',tmp_path);monkeypatch.setattr(launch,'atomic',lambda p,d:saved.append(copy.deepcopy(d)))
 monkeypatch.setattr(launch,'read',lambda p:{'external':{'output':'runs/eval/unused.json'}} if p.endswith('cached_pp_trials_v41.json') else {'finished':True,'no_strength_games_started':True})
 def forbidden(*a,**kw):raise AssertionError('No full gate should be awaited when follow-up never starts')
 monkeypatch.setattr(launch,'wait_full_gates',forbidden);launch.main()
 assert saved[-1]['finished'] and saved[-1]['no_external_games_started'] and saved[-1]['stage']=='followup_not_started'

import copy
import pytest

@pytest.mark.parametrize('winner',['borrowed_damage','cached_pp','known_clocks','conditional_recovery'])
def test_either_qualified_predecessor_prevents_redundant_study(winner,monkeypatch):
 from scripts import launch_supported_k1_studies_v64 as launch,internal_review_v33,internal_review_v41,internal_review_v49,internal_review_v53
 monkeypatch.setattr(launch,'read',lambda p:{'external_better_than_foulplay_gate_pass':winner in p})
 monkeypatch.setattr(internal_review_v33,'completed_gate',lambda *a:True);monkeypatch.setattr(internal_review_v41,'completed_gate',lambda *a:True);monkeypatch.setattr(internal_review_v49,'completed_gate',lambda *a:True);monkeypatch.setattr(internal_review_v53,'completed_gate',lambda *a:True)
 assert launch.predecessor_goal_reached()


def test_successful_predecessor_starts_no_followup_games(tmp_path,monkeypatch):
 from scripts import launch_supported_k1_studies_v64 as launch
 (tmp_path/'runs/pipeline').mkdir(parents=True);saved=[];monkeypatch.setattr(launch,'ROOT',tmp_path);monkeypatch.setattr(launch,'atomic',lambda p,d:saved.append(copy.deepcopy(d)));monkeypatch.setattr(launch,'prerequisites',lambda pre:True);monkeypatch.setattr(launch,'predecessor_goal_reached',lambda:True)
 monkeypatch.setattr(launch,'read',lambda p:{'trials':[]} if p.endswith('supported_k1_trials_v64.json') else {'finished':True})
 def forbidden(*a,**kw):raise AssertionError('A successful predecessor must not start follow-up games')
 monkeypatch.setattr(launch.subprocess,'Popen',forbidden);launch.main();assert saved[-1]['finished'] and saved[-1]['no_strength_games_started'] and saved[-1]['stage']=='predecessor_satisfied_target_no_followup'


def test_unstarted_followup_closes_external_guard(tmp_path,monkeypatch):
 from scripts import launch_verified_supported_k1_external_v64 as launch
 (tmp_path/'runs/pipeline').mkdir(parents=True);saved=[];monkeypatch.setattr(launch,'ROOT',tmp_path);monkeypatch.setattr(launch,'atomic',lambda p,d:saved.append(copy.deepcopy(d)));monkeypatch.setattr(launch,'read',lambda p:{'external':{'output':'runs/eval/unused.json'}} if p.endswith('supported_k1_trials_v64.json') else {'finished':True,'no_strength_games_started':True})
 def forbidden(*a,**kw):raise AssertionError('No full gate should be awaited when follow-up never starts')
 monkeypatch.setattr(launch,'wait_full_gates',forbidden);launch.main();assert saved[-1]['finished'] and saved[-1]['no_external_games_started'] and saved[-1]['stage']=='followup_not_started'


def test_rejected_internal_gate_cannot_launch_external(tmp_path,monkeypatch):
 from scripts import launch_verified_supported_k1_external_v64 as launch
 (tmp_path/'runs/pipeline').mkdir(parents=True);monkeypatch.setattr(launch,'ROOT',tmp_path);monkeypatch.setattr(launch,'read',lambda p:{'external':{'output':'runs/eval/unused.json'}} if p.endswith('supported_k1_trials_v64.json') else {'jobs':[1]});monkeypatch.setattr(launch,'wait_full_gates',lambda *a:False)
 def forbidden(*a,**kw):raise AssertionError('No external game is allowed after failed internal gate')
 monkeypatch.setattr(launch.subprocess,'Popen',forbidden);launch.main()

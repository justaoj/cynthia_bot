"""Hard barriers around new cohort extensions and external spending."""
import json
from pathlib import Path
import pytest
from scripts import parallel_study_queue_v69 as queue

@pytest.mark.parametrize('states',[
 [{'finished':False},{'finished':True,'result':'full','games':400}],
 [{'finished':True,'result':'screen','games':100,'stage':'dropped_clear_loser'},{'finished':True,'result':'full','games':400}],
 [{'finished':True,'result':'failed','games':400},{'finished':True,'result':'full','games':400}],
])
def test_no_external_process_before_both_full_gates(monkeypatch,states):
 entries={'a.extension_state.json':states[0],'b.extension_state.json':states[1],'screen':{'ci95_paired':[.3,.45]},'failed':{},'full':{}}
 monkeypatch.setattr(queue,'read',lambda p:entries[str(Path(p))]);monkeypatch.setattr(queue,'verify',lambda r,n:n==400 and r is entries['full'])
 monkeypatch.setattr(queue.subprocess,'Popen',lambda *a,**kw:pytest.fail('Launched external before mandatory gates'))
 with pytest.raises(AssertionError,match='Both strict full400'):queue.start_external({'trials':[{'full':'a.json'},{'full':'b.json'}]},lambda:None)

def test_a_changed_screening_prefix_cannot_be_extended(tmp_path,monkeypatch):
 monkeypatch.setattr(queue,'ROOT',tmp_path)
 rows=[{'seed':i,'swap':b} for i in range(50) for b in (False,True)]
 (tmp_path/'screen.games.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows));(tmp_path/'full.games.jsonl').write_text('{"different":true}\n')
 (tmp_path/'screen.json').write_text(json.dumps({'ci95_paired':[.4,.6],'settings':{'policies':['one','two']}}))
 monkeypatch.setattr(queue,'verify',lambda *a:False);monkeypatch.setattr(queue.subprocess,'run',lambda *a,**k:pytest.fail('Tampered prefix launched evaluation'))
 with pytest.raises(AssertionError,match='Changed screen prefix'):queue.execute_trial({'screen':'screen.json','full':'full.json','one':'one','two':'two'},lambda:None)

def test_completed_screen_is_never_sufficient_for_promotion(monkeypatch):
 state={'finished':True,'result':'screen','games':100,'stage':'dropped_clear_loser'}
 monkeypatch.setattr(queue,'read',lambda p:{'ci95_paired':[.2,.4]} if str(p)=='screen' else state)
 monkeypatch.setattr(queue,'verify',lambda *a:True)
 assert not queue.both_full_gates({'trials':[{'full':'one.json'},{'full':'two.json'}]})

"""Strict existing damage likelihood on standalone corrected public input."""
import hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from scripts import audit_conditional_damage_v22 as audit
from cynthia.battle.no_target_v45 import NoTargetMovesTracker,NoTargetItemTracker
from cynthia.battle.tracker import Tracker as LegacyCore
from cynthia.data.collect import atomic
class CorrectedCoreReference(NoTargetItemTracker):
 def snapshot(self):return LegacyCore.snapshot(self)
def configure():
 package=Path(poke_engine.__file__).parent;assert package.resolve()==TARGET/'poke_engine' and hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
 audit.LivePressureMovesTracker=NoTargetMovesTracker;audit.Tracker=CorrectedCoreReference;audit.PARENT_SOURCES=list(dict.fromkeys(audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/battle/no_target_v45.py','scripts/audit_no_target_damage_v55.py']))
 assert audit.game.__globals__['LivePressureMovesTracker'] is NoTargetMovesTracker
 assert not any('Episode' in c.__name__ for c in NoTargetMovesTracker.__mro__)
 return audit

def main():
 os.nice(15);configure().main();p=Path(sys.argv[sys.argv.index('--output')+1])/'report.json';r=json.loads(p.read_text());r.update(runtime_tracker='cynthia.battle.no_target_v45.NoTargetMovesTracker',standalone_parser_only=True,deferred_appearance_model_used=False,runtime_unselected=True);atomic(p,r)
if __name__=='__main__':main()

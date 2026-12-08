"""Fresh exact-native damage calibration with the actual corrected tracker."""
import hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from scripts import audit_conditional_damage_v22 as audit
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker,BorrowedItemTracker
from cynthia.battle.tracker import Tracker as LegacyCore

class CorrectedCoreReference(BorrowedItemTracker):
 def snapshot(self):return LegacyCore.snapshot(self)

def main():
 package=Path(poke_engine.__file__).parent;assert package.resolve()==(TARGET/'poke_engine').resolve() and hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
 audit.LivePressureMovesTracker=BorrowedMovesTracker;audit.Tracker=CorrectedCoreReference;audit.PARENT_SOURCES=audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','scripts/audit_borrowed_damage_v32b.py'];audit.main()

if __name__=='__main__':main()

"""Frozen new Tera-linked appearance runtime,selected-native random audit."""
import json,sys
from pathlib import Path
from cynthia.data.collect import atomic
from scripts import audit_appearance_episodes_v31b as audit
from cynthia.engine.tera_episodes_v37 import TeraEpisodeTracker,TeraEpisodeFloor,episode_model,episode_inference_view
from cynthia.battle.borrowed_items_v32 import BorrowedItemTracker
from cynthia.battle.tracker import Tracker as LegacyCore

class CorrectedCoreReference(BorrowedItemTracker):
 def snapshot(self):return LegacyCore.snapshot(self)

def configure():
 audit.AppearanceEpisodeTracker=TeraEpisodeTracker;audit.AppearanceEpisodeFloor=TeraEpisodeFloor;audit.episode_model=episode_model;audit.episode_inference_view=episode_inference_view;audit.Tracker=CorrectedCoreReference
 audit.PARENT_SOURCES=list(dict.fromkeys(audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/engine/tera_episodes_v37.py','scripts/audit_tera_episodes_v37.py']))
 return audit

def main():
 configure().main();out=Path(sys.argv[sys.argv.index('--output')+1]);path=out/'report.json';r=json.loads(path.read_text());r.update(runtime_tracker='cynthia.engine.tera_episodes_v37.TeraEpisodeTracker',runtime_policy='cynthia.engine.tera_episodes_v37.TeraEpisodeFloor',corrected_borrowed_item_core=True,runtime_unselected=True,audit_role=('random_negative_only' if '--minimum-refutations' in sys.argv and sys.argv[sys.argv.index('--minimum-refutations')+1]=='0' else 'random_full_appearance_calibration'));atomic(path,r)
if __name__=='__main__':main()

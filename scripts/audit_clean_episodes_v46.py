"""Final appearance-family diagnostic: corrected no-target input,unchanged model."""
import json,sys
from pathlib import Path
from cynthia.data.collect import atomic
from scripts import audit_appearance_episodes_v31b as audit
from cynthia.engine.clean_episodes_v45 import CleanEpisodeTracker,CleanEpisodeFloor,episode_model,episode_inference_view
from cynthia.battle.no_target_v45 import NoTargetItemTracker
from cynthia.battle.tracker import Tracker as LegacyCore
class CorrectedCoreReference(NoTargetItemTracker):
 def snapshot(self):return LegacyCore.snapshot(self)
def configure():
 audit.AppearanceEpisodeTracker=CleanEpisodeTracker;audit.AppearanceEpisodeFloor=CleanEpisodeFloor;audit.episode_model=episode_model;audit.episode_inference_view=episode_inference_view;audit.Tracker=CorrectedCoreReference
 audit.PARENT_SOURCES=list(dict.fromkeys(audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/battle/no_target_v45.py','cynthia/engine/tera_episodes_v37.py','cynthia/engine/clean_episodes_v45.py','scripts/audit_clean_episodes_v46.py']))
 return audit
def main():
 configure().main();path=Path(sys.argv[sys.argv.index('--output')+1])/'report.json';r=json.loads(path.read_text());r.update(runtime_tracker='cynthia.engine.clean_episodes_v45.CleanEpisodeTracker',runtime_policy='cynthia.engine.clean_episodes_v45.CleanEpisodeFloor',audit_role=('random_negative_only' if '--minimum-refutations' in sys.argv and sys.argv[sys.argv.index('--minimum-refutations')+1]=='0' else 'random_full_appearance_calibration'),runtime_unselected=True);atomic(path,r)
if __name__=='__main__':main()

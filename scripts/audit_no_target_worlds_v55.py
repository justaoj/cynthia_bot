"""Validate unchanged damage policy on standalone no-target-corrected input.

No deferred appearance-family model is imported, changed or retried.
"""
import json,os,sys
from pathlib import Path
from scripts import audit_damage_worlds_v28c as audit
from cynthia.battle.no_target_v45 import NoTargetMovesTracker
from cynthia.data.collect import atomic

def configure():
 audit.LivePressureMovesTracker=NoTargetMovesTracker;audit.PARENT_SOURCES=list(dict.fromkeys(audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/battle/no_target_v45.py','scripts/audit_no_target_worlds_v55.py']))
 assert audit.game.__globals__['LivePressureMovesTracker'] is NoTargetMovesTracker
 assert not any('Episode' in c.__name__ for c in NoTargetMovesTracker.__mro__)
 return audit

def main():
 os.nice(15);configure().main();p=Path(sys.argv[sys.argv.index('--output')+1])/'report.json';r=json.loads(p.read_text());r.update(runtime_tracker='cynthia.battle.no_target_v45.NoTargetMovesTracker',runtime_policy='cynthia.engine.damage_search_v28.DamageSearchFloor',standalone_parser_only=True,deferred_appearance_model_used=False,runtime_unselected=True);atomic(p,r)
if __name__=='__main__':main()

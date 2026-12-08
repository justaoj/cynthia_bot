import copy,json,subprocess
from pathlib import Path
from types import SimpleNamespace
from poke_engine import calculate_damage
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker,correct_ability_effects
from cynthia.engine.context_v4 import convert_context

def test_frozen_fixture_preserves_earlier_stats_and_numerical_improvement():
 rows=json.loads(subprocess.check_output(['node','scripts/ability_effect_fixtures_v121.cjs'],text=True))
 assert set(rows[0]['frame']['sides'][0]['pokemon'][0]['stats'].values())=={100}
 t=AbilityMovesTracker('p1');row=rows[0];t.feed(row['log']);t.update_request(row['request'])
 before=calculate_damage(convert_context(row['frame']),'tackle','splash',True)[0][0]
 fixed=correct_ability_effects(SimpleNamespace(frame=copy.deepcopy(row['frame'])),t)
 after=calculate_damage(convert_context(fixed.frame),'tackle','splash',True)[0][0]
 expected=row['damage_reference'][0][0]
 assert expected==27 and before==52
 assert abs(after-expected)<abs(before-expected)
 # Do not turn the remaining native arithmetic difference into a false parity pass.
 assert after==26 and after!=expected

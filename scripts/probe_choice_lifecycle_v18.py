"""Small public-API diagnostic for root and post-item-loss move availability."""
import hashlib,json
from pathlib import Path
import poke_engine
from poke_engine import State,Side,Pokemon,Move,VolatileStatusDurations,monte_carlo_tree_search,generate_instructions
rows=[]
def fixture(disabled=False,last='move:0',locked=0):
 return State(side_one=Side(pokemon=[Pokemon(id='eevee',hp=1000,maxhp=1000,item='choicespecs' if not locked else 'none',moves=[Move(id='outrage' if locked else 'tackle',pp=16),Move(id='splash',pp=16,disabled=disabled)])],last_used_move=last,volatile_statuses={'lockedmove'} if locked else set(),volatile_status_durations=VolatileStatusDurations(lockedmove=locked)),side_two=Side(pokemon=[Pokemon(id='mew',hp=1000,maxhp=1000,moves=[Move(id='knockoff',pp=16),Move(id='splash',pp=16)])]))
for label,state in [('choice_without_mask',fixture()),('choice_with_mask',fixture(True)),('locked_with_duration',fixture(last='move:0',locked=2))]:
 result=monte_carlo_tree_search(state,iterations=20,threads=1);row={'fixture':label,'root_options':[m.move_choice for m in result.side_one]}
 if label=='choice_with_mask':
  branches=generate_instructions(state,'tackle','knockoff');post=state.apply_instructions(branches[0]);row['post_item']=post.side_one.pokemon[0].item;row['post_moves']=[{'id':m.id,'pp':m.pp,'disabled':m.disabled} for m in post.side_one.pokemon[0].moves];row['post_options']=[m.move_choice for m in monte_carlo_tree_search(post,iterations=20,threads=1).side_one]
 rows.append(row)
package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));out=Path('runs/engine/choice_lifecycle_v18_corrected_fixture.json');out.write_text(json.dumps({'diagnostic_only':True,'no_runtime_change':True,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'rows':rows},indent=2)+'\n');print(json.dumps(rows))

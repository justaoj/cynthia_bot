import random
from poke_engine import State,Side,Pokemon,Move
from cynthia.search.uct import Node,Arm
from cynthia.search.uct_batched import reserve_leaf,undo_reservations


def test_virtual_visits_diversify_paths_and_are_fully_reversible():
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='tackle'),Move(id='splash')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',moves=[Move(id='tackle'),Move(id='splash')])]))
    root=Node(state,options=[['tackle','splash'],['tackle','splash']],arms=[[Arm(.5),Arm(.5)],[Arm(.5),Arm(.5)]],expanded=True)
    rng=random.Random(7);paths=[]
    for _ in range(4):
        _,path=reserve_leaf(root,rng,2);paths.append(path)
    assert root.visits==4
    assert len({path[0][1:] for path in paths})>=2
    undo_reservations(paths)
    assert root.visits==0
    assert all(arm.visits==0 and arm.value==0 for group in root.arms for arm in group)


def test_partial_reservation_is_undone_if_a_deeper_transition_fails():
    import pytest
    from poke_engine import generate_instructions
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='splash')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',moves=[Move(id='splash')])]))
    root=Node(state,options=[['splash'],['splash']],arms=[[Arm(1.)],[Arm(1.)]],expanded=True)
    branches=generate_instructions(state,'splash','splash');root.transitions[(0,0)]=branches
    for index,branch in enumerate(branches):
        root.children[(0,0,index)]=Node(state.apply_instructions(branch),depth=1,options=[['invalidmove'],['splash']],arms=[[Arm(1.)],[Arm(1.)]],expanded=True)
    with pytest.raises(ValueError):reserve_leaf(root,random.Random(1),4)
    assert root.visits==0 and all(arm.visits==0 and arm.value==0 for group in root.arms for arm in group)

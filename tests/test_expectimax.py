from cynthia.engine.expectimax import safest_row,expectiminimax_result
from poke_engine import State,Side,Pokemon,Move


def test_row_selection_advances_columns_and_rejects_pruned_nan():
    assert safest_row([1,2,3,4],2,2)==1
    assert safest_row([1,2,0,float('nan')],2,2)==0
    assert safest_row([None,float('nan')],1,2) is None


def test_native_expectiminimax_returns_an_evaluated_option():
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='tackle'),Move(id='splash')])]),side_two=Side(pokemon=[Pokemon(id='eevee',moves=[Move(id='tackle')])]))
    result=expectiminimax_result(state,10)
    assert sum(m.visits for m in result.side_one)==1
    assert result.depth_searched>=1

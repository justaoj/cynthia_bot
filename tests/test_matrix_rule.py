"""The matrix rule only overrides search when the networks agree and the gain is clear."""
from cynthia.engine.matrix_rule import decide, row_values, top_options

ROWS = ['move 1', 'move 2']
OPPONENT = [0.75, 0.25]


def test_top_options_keep_the_search_move():
    shares = {'a': 0.5, 'b': 0.3, 'c': 0.15, 'd': 0.05}
    assert top_options(shares, 2) == ['a', 'b']
    assert top_options(shares, 2, always=['d']) == ['a', 'b', 'd']
    assert top_options(shares, 2, always=['a', 'zzz']) == ['a', 'b']


def test_row_value_mixes_expected_and_worst_case():
    assert row_values([[0.8, 0.0]], OPPONENT, 0.0) == [0.8 * 0.75]
    assert row_values([[0.8, 0.0]], OPPONENT, 1.0) == [0.0]
    assert abs(row_values([[0.6, 0.4]], [0, 0], 0.5)[0] - (0.5 * 0.5 + 0.5 * 0.4)) < 1e-12   # no prediction -> uniform


def test_override_needs_margin_agreement_and_coverage():
    better = [[0.50, 0.50], [0.60, 0.60]]
    assert decide('move 1', ROWS, better, OPPONENT, 0.05)[:2] == ('move 2', 'matrix override')
    assert decide('move 1', ROWS, better, OPPONENT, 0.20)[:2] == ('move 1', 'value networks disagree')
    assert decide('move 1', ROWS, [[0.50, 0.50], [0.52, 0.52]], OPPONENT, 0.05)[:2] == ('move 1', 'advantage below margin')
    assert decide('move 2', ROWS, better, OPPONENT, 0.05)[:2] == ('move 2', 'matrix agrees with search')
    assert decide('move 9', ROWS, better, OPPONENT, 0.05)[:2] == ('move 9', 'search move not in matrix')
    assert decide('move 1', ROWS, [[0.5]], OPPONENT, 0.05)[:2] == ('move 1', 'no usable matrix')


def test_caution_blocks_a_move_that_only_works_if_the_prediction_is_right():
    risky = [[0.55, 0.55], [0.90, 0.05]]          # move 2 is great against the likely reply, terrible otherwise
    assert decide('move 1', ROWS, risky, OPPONENT, 0.0, caution=0.0)[0] == 'move 2'
    assert decide('move 1', ROWS, risky, OPPONENT, 0.0, caution=0.5)[0] == 'move 1'

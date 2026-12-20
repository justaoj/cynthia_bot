"""Decision rule for the payoff-matrix candidate: pure functions, no engine import.

Rows are our candidate moves, columns the opponent's. ``matrix[i][j]`` is our win probability
after that pair of moves. The rule may replace the search's move only when three checks pass:
the value networks agree with each other, the matrix covers the search's own move, and the
alternative is better by a clear margin.
"""


def top_options(shares, limit, always=()):
    """The ``limit`` options with the largest share, plus any in ``always``, in descending order."""
    ranked = sorted(shares, key=lambda k: (-shares[k], k))
    chosen = ranked[:limit] + [k for k in always if k in shares and k not in ranked[:limit]]
    return chosen


def row_values(matrix, opponent, caution):
    """Score each row as (1 - caution) * expected value against the predicted opponent + caution * worst case."""
    total = sum(max(0.0, p) for p in opponent)
    weights = [max(0.0, p) / total for p in opponent] if total > 0 else [1 / len(opponent)] * len(opponent)
    return [(1 - caution) * sum(w * v for w, v in zip(weights, row)) + caution * min(row) for row in matrix]


def decide(search_best, rows, matrix, opponent, disagreement, caution=0.3, margin=0.03, max_disagreement=0.12):
    """Return (chosen row name, reason, values by row name).

    ``search_best`` is the move plain search picked; it stays unless the matrix clearly prefers another.
    """
    if not rows or not matrix or not matrix[0] or len(matrix) != len(rows) or any(len(r) != len(opponent) for r in matrix):
        return search_best, 'no usable matrix', {}
    values = dict(zip(rows, row_values(matrix, opponent, caution)))
    if search_best not in values:
        return search_best, 'search move not in matrix', values
    if disagreement > max_disagreement:
        return search_best, 'value networks disagree', values
    best = max(rows, key=lambda r: (values[r], r == search_best))
    if best == search_best:
        return search_best, 'matrix agrees with search', values
    if values[best] - values[search_best] < margin:
        return search_best, 'advantage below margin', values
    return best, 'matrix override', values

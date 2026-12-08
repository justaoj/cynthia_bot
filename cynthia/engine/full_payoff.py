"""Complete root payoff estimates, with unchanged native transitions and MCTS.

One probability-weighted native chance outcome per cell is an unbiased sample
of that transition, not exact integration over all chance branches. Every cell
gets the same continuation-search allowance. No expectimax pruning is used.
"""
import math
from poke_engine import generate_instructions,monte_carlo_tree_search
from cynthia.battle.tracker import to_id

def terminal(state):
 alive=[any(p.hp>0 for p in s.pokemon) for s in (state.side_one,state.side_two)]
 return None if all(alive) else .5 if not any(alive) else float(alive[0])

def transition_option(option):
 if to_id(option) in {'nomove','none'}:return 'none'
 return option[7:] if option.startswith('switch ') else option

def sampled_child(state,a,b,rng):
 branches=generate_instructions(state,transition_option(a),transition_option(b))
 if not branches:raise ValueError('No native transition branches')
 weights=[max(0.,float(x.percentage)) for x in branches]
 if sum(weights)<=0:raise ValueError('No native chance mass')
 return state.apply_instructions(rng.choices(branches,weights=weights,k=1)[0])

def continuation(state,duration_ms):
 value=terminal(state)
 if value is not None:return value,0,0
 if duration_ms<1:raise ValueError('A complete table needs at least1ms per nonterminal cell')
 result=monte_carlo_tree_search(state,duration_ms=duration_ms,threads=1)
 visits=sum(r.visits for r in result.side_one)
 if not visits:raise ValueError('No native continuation visits')
 value=sum(r.total_score for r in result.side_one)/visits
 if not math.isfinite(value) or not -1e-6<=value<=1.000001:raise ValueError('Invalid native continuation value')
 return min(1.,max(0.,value)),duration_ms,result.total_visits

def response_scores(matrix,rows,columns,prior,weight):
 if len(matrix)!=len(rows)*len(columns) or not rows or not columns or any(not math.isfinite(x) for x in matrix):raise ValueError('Incomplete full payoff table')
 mass=sum(max(0.,prior.get(b,0.)) for b in columns)
 prediction={b:(1-weight)/len(columns)+weight*(max(0.,prior.get(b,0.))/mass if mass else 1/len(columns)) for b in columns}
 return {a:sum(prediction[b]*matrix[i*len(columns)+j] for j,b in enumerate(columns)) for i,a in enumerate(rows)}

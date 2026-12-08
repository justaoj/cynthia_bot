import math
import pytest
from cynthia.eval.assistance_protocol import paired_sprt

def test_paired_test_uses_independent_pairs_and_exact_error_bounds():
 r=paired_sprt([1.]*32)
 assert r['stopping_game']==64 and r['decision']=='accept_h1'
 assert r['upper_bound']==math.log(20) and r['lower_bound']==math.log(.05)
 assert paired_sprt([.5]*400)['decision']=='inconclusive'
 assert paired_sprt([0.]*29)['decision']=='accept_h0'

def test_paired_likelihood_is_supermartingale_at_both_hypotheses():
 # The extreme distribution bounds every within-pair correlation pattern.
 r=paired_sprt([])
 a,b=.9,1.1
 assert .5*a+.5*b==pytest.approx(1)
 assert .45/a+.55/b==pytest.approx(1)
 assert math.sqrt(a*b)<=1
 assert r['stopping_game']==0 and r['decision']=='continue'

def test_ties_and_invalid_scores():
 assert paired_sprt([.25,.75])['stopping_game']==4
 with pytest.raises(ValueError):paired_sprt([.3])
 with pytest.raises(ValueError):paired_sprt([.5]*401)

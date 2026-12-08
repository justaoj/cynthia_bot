"""Precommitted native-assistance protocol and paired sequential test.

A pair is the independent observation. Fractional Bernoulli likelihood factors
are conservative for any distribution on pair scores in [0,1], including ties
and correlation between the two games. Ville bounds preserve alpha/beta under
continuous monitoring; ordinary Wald log(19) bounds do not provide that exact
finite-sample guarantee for fractional outcomes.
"""
import hashlib
import math
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT = 'runs/models/replays_full_pool_v2/model_100.pt'
NATIVE = 'runs/engine/versions/struggle_pr29'
NATIVE_SHA = 'f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
CANDIDATES = ['network', 'blend:0.05', 'blend:0.1', 'blend:0.2',
              'response:0', 'response:0.25', 'response:0.5']

def core_limit():
    cores = int(subprocess.check_output(['sysctl', '-n', 'hw.perflevel0.physicalcpu'], text=True))
    if cores < 2:
        raise RuntimeError('At least two performance cores required')
    return cores, cores // 2

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def paired_sprt(scores, p0=.5, p1=.55, alpha=.05, beta=.05, max_games=800):
    if len(scores) * 2 > max_games or any(x not in (0., .25, .5, .75, 1.) for x in scores):
        raise ValueError('Expected complete paired game scores within the maximum')
    upper = math.log(1 / alpha)
    lower = math.log(beta)
    llr = sum(x * math.log(p1 / p0) + (1-x) * math.log((1-p1)/(1-p0)) for x in scores)
    decision = 'accept_h1' if llr >= upper else 'accept_h0' if llr <= lower else 'inconclusive' if 2*len(scores) == max_games else 'continue'
    return dict(h0=p0, h1=p1, alpha=alpha, beta=beta, unit='independent side-swapped pair',
                log_likelihood_ratio=llr, lower_bound=lower, upper_bound=upper,
                bound_method='conservative paired-block fractional likelihood / Ville',
                stopping_game=2*len(scores), max_games=max_games, decision=decision)

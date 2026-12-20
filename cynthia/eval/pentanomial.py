"""Generalized sequential probability ratio test for side-swapped game pairs.

Each pair (same teams and seed, sides swapped) scores 0, 1/4, 1/2, 3/4 or 1. The existing
``paired_sprt`` treats that score as a Bernoulli outcome, which is valid but wastes information.
This test models the pair score with its five-outcome (pentanomial) distribution, as Stockfish's
fishtest does, and compares H0: mean = p0 against H1: mean = p1.

For each hypothesis mean s the likelihood is maximised over all five-outcome distributions with
mean s. With empirical frequencies f_i and centred scores d_i = x_i - s, the maximiser is
p_i = f_i / (1 + lam d_i), where lam solves sum_i f_i d_i / (1 + lam d_i) = 0 (one-dimensional,
monotone, solved by bisection). The log-likelihood ratio is N * sum_i f_i log(p1_i / p0_i) and is
compared with Wald's bounds log(beta / (1 - alpha)) and log((1 - beta) / alpha).
"""
import math

SCORES = (0.0, 0.25, 0.5, 0.75, 1.0)
REGULARIZATION = 1e-3  # pseudo-count per outcome so empty outcomes do not give infinite ratios


def _frequencies(scores):
    counts = [REGULARIZATION] * len(SCORES)
    for score in scores:
        counts[SCORES.index(score)] += 1
    total = sum(counts)
    return [c / total for c in counts]


def constrained_mle(freqs, mean):
    """Five-outcome distribution closest (max likelihood) to ``freqs`` with the given mean."""
    if not SCORES[0] < mean < SCORES[-1]:
        raise ValueError('Hypothesis mean must lie strictly between 0 and 1')
    d = [x - mean for x in SCORES]
    lo = -1 / max(d)
    hi = -1 / min(d)
    eps = 1e-12
    lo, hi = lo + eps * abs(lo) + eps, hi - eps * abs(hi) - eps

    def g(lam):
        return sum(f * di / (1 + lam * di) for f, di in zip(freqs, d))

    for _ in range(200):
        mid = (lo + hi) / 2
        if g(mid) > 0:
            lo = mid
        else:
            hi = mid
    lam = (lo + hi) / 2
    p = [f / (1 + lam * di) for f, di in zip(freqs, d)]
    total = sum(p)
    return [x / total for x in p]


def pentanomial_llr(scores, p0=0.5, p1=0.55):
    if not scores:
        return 0.0
    freqs = _frequencies(scores)
    q0 = constrained_mle(freqs, p0)
    q1 = constrained_mle(freqs, p1)
    return len(scores) * sum(f * math.log(a / b) for f, a, b in zip(freqs, q1, q0))


def pentanomial_sprt(scores, p0=0.5, p1=0.55, alpha=0.05, beta=0.05, max_games=800):
    """Same interface and decision labels as ``assistance_protocol.paired_sprt``."""
    if len(scores) * 2 > max_games or any(x not in SCORES for x in scores):
        raise ValueError('Expected complete paired game scores within the maximum')
    upper = math.log((1 - beta) / alpha)
    lower = math.log(beta / (1 - alpha))
    llr = pentanomial_llr(scores, p0, p1)
    if llr >= upper:
        decision = 'accept_h1'
    elif llr <= lower:
        decision = 'accept_h0'
    elif 2 * len(scores) == max_games:
        decision = 'inconclusive'
    else:
        decision = 'continue'
    return dict(h0=p0, h1=p1, alpha=alpha, beta=beta, unit='independent side-swapped pair',
                log_likelihood_ratio=llr, lower_bound=lower, upper_bound=upper,
                bound_method='pentanomial generalized likelihood ratio / Wald',
                stopping_game=2 * len(scores), max_games=max_games, decision=decision)

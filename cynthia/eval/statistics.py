"""Outcome statistics and conservative promotion decisions for paired games."""
import math
import random


def wilson(wins,losses,ties=0):
    n=wins+losses+ties
    if not n:return [0.0,1.0]
    p=(wins+.5*ties)/n;z=1.959963984540054
    center=(p+z*z/(2*n))/(1+z*z/n)
    margin=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [max(0,center-margin),min(1,center+margin)]


def paired_interval(pair_scores,seed=20261206,samples=5000):
    if not pair_scores:return [0.,1.]
    rng=random.Random(seed);n=len(pair_scores)
    means=sorted(sum(rng.choices(pair_scores,k=n))/n for _ in range(samples))
    return [means[int(.025*samples)],means[min(samples-1,int(.975*samples))]]


def promote(record):
    return (record.get('games',0)>=400 and record.get('paired_seeds') is True
            and record.get('sides_swapped') is True and record.get('equal_compute') is True
            and record.get('crashes',1)==0 and record.get('ci95_paired',[0])[0]>.5)

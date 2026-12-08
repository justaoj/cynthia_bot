import random
import pytest
from cynthia.beliefs.model import Beliefs, Evidence


def test_reveals_reweight_priors_and_contradictions_are_explicit():
    b=Beliefs({'species':{'pikachu':{'count':10,'sets':[
        {'species':'Pikachu','moves':['surf'],'item':'lightball','ability':'static','tera_type':'Water','count':1},
        {'species':'Pikachu','moves':['thunderbolt'],'item':'lightball','ability':'static','tera_type':'Electric','count':9}]}}})
    assert b.posterior('pikachu')[0][1]==0.1
    assert b.posterior('pikachu',Evidence(moves={'surf'}))[0][1]==1
    with pytest.raises(ValueError):b.sample('pikachu',Evidence(item='leftovers'),random.Random(1))

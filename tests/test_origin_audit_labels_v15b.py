from scripts.audit_conditional_origins_v15b import label_for_fact


def test_displayed_greninja_matches_battle_bond_hypothesis_without_conflating_species():
    fact={'species':'greninja','item':'lifeorb'};bond={'species':'greninjabond','ability':'battlebond','item':'lifeorb'}
    assert label_for_fact(fact,[{'species':'seviper'},bond])==bond
    assert label_for_fact(fact,[{'species':'seviper'}]) is None
    assert label_for_fact(fact,[bond,{'species':'greninja'}]) is None

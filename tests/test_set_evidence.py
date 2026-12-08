from cynthia.battle.tracker import Tracker
from cynthia.beliefs.evidence import original_set_evidence


def test_unresolved_illusion_observations_do_not_become_disguised_species_constraints():
    t=Tracker('p1')
    t.feed('|switch|p2a: Hydrapple|Hydrapple, L83|100/100\n|move|p2a: Hydrapple|Dark Pulse|p1a: Eevee\n|-damage|p2a: Hydrapple|90/100|[from] item: Life Orb')
    evidence=original_set_evidence(t,'p2','Hydrapple')
    assert evidence.moves==set() and evidence.item is None
    t.feed('|replace|p2a: Zoroark|Zoroark, L83|90/100\n|-ability|p2a: Zoroark|Illusion')
    evidence=original_set_evidence(t,'p2','Zoroark')
    assert evidence.moves=={'darkpulse'} and evidence.item=='lifeorb'


def test_trace_reveals_original_trace_rather_than_copied_ability():
    t=Tracker('p1')
    t.feed('|switch|p2a: Gardevoir|Gardevoir, L80|100/100\n|-ability|p2a: Gardevoir|Levitate|[from] ability: Trace|[of] p1a: Flygon')
    assert t.sides['p2'].pokemon['Gardevoir'].ability=='levitate'
    assert original_set_evidence(t,'p2','Gardevoir').ability=='trace'


def test_trick_received_item_is_not_treated_as_original_set_item():
    t=Tracker('p1')
    t.feed('|switch|p2a: Gothitelle|Gothitelle, L90|100/100\n|-ability|p2a: Gothitelle|Shadow Tag\n|move|p2a: Gothitelle|Trick|p1a: Eevee\n|-item|p2a: Gothitelle|Leftovers|[from] move: Trick')
    assert t.sides['p2'].pokemon['Gothitelle'].item=='leftovers'
    assert original_set_evidence(t,'p2','Gothitelle').item is None


def test_revealed_tera_type_is_retained_after_fainting():
    t=Tracker('p1')
    t.feed('|switch|p2a: Charizard|Charizard, L80|100/100\n|-ability|p2a: Charizard|Blaze\n|-terastallize|p2a: Charizard|Dragon\n|faint|p2a: Charizard')
    assert original_set_evidence(t,'p2','Charizard').tera_type=='Dragon'


def test_ogerpon_tera_ability_does_not_contradict_its_original_ability():
    t=Tracker('p1')
    t.feed('|switch|p2a: Ogerpon|Ogerpon-Wellspring, L76|100/100\n|-terastallize|p2a: Ogerpon|Water\n|-ability|p2a: Ogerpon|Embody Aspect (Wellspring)')
    assert original_set_evidence(t,'p2','Ogerpon').ability=='waterabsorb'


def test_struggle_does_not_become_a_candidate_set_move():
    t=Tracker('p1')
    t.feed('|switch|p2a: Charizard|Charizard, L80|100/100\n|-ability|p2a: Charizard|Blaze\n|move|p2a: Charizard|Struggle|p1a: Eevee')
    assert original_set_evidence(t,'p2','Charizard').moves==set()

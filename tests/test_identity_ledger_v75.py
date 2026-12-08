import json
from pathlib import Path
from dataclasses import FrozenInstanceError
import pytest
from cynthia.diagnostics.identity_ledger_v75 import PublicIdentityLedger


def test_later_same_named_disguise_cannot_erase_or_inherit_prior_cast():
 ledger=PublicIdentityLedger().feed('|switch|p1a: Drednaw|Drednaw, L81|100/100\n|-terastallize|p1a: Drednaw|Water\n|move|p1a: Drednaw|Shell Smash|p1a: Drednaw')
 prefix=ledger.facts
 ledger.feed('|switch|p1a: Latias|Latias, L79|100/100\n|switch|p1a: Drednaw|Drednaw, L81|100/100\n|move|p1a: Drednaw|Hyper Voice|p2a: Qwilfish\n|replace|p1a: Zoroark|Zoroark-Hisui, L80|100/100')
 assert ledger.facts[:len(prefix)]==prefix
 cast,=ledger.tera_history();assert cast['episode']==1 and cast['tera_type']=='Water' and cast['public_replacements']==[]
 assert [m['value'] for m in cast['moves_in_that_entry']]==['Shell Smash']
 assert cast['identity_claim'].startswith('Unresolved')
 with pytest.raises(FrozenInstanceError):prefix[0].value='Zoroark'


def test_replace_after_faint_still_binds_only_its_original_entry():
 ledger=PublicIdentityLedger().feed('|switch|p2a: Froslass|Froslass, L87, F|100/100\n|-terastallize|p2a: Froslass|Normal\n|faint|p2a: Froslass\n|replace|p2a: Zoroark|Zoroark-Hisui, L80, M|0 fnt')
 cast,=ledger.tera_history();assert cast['public_replacements'][0]['value']=='Zoroark-Hisui' and cast['displayed_species_at_entry']=='Froslass'


def test_called_move_and_transform_do_not_become_original_identity_proof():
 ledger=PublicIdentityLedger().feed('|switch|p1a: Ditto|Ditto, L90|100/100\n|-transform|p1a: Ditto|p2a: Drednaw\n|move|p1a: Ditto|Shell Smash|p1a: Ditto|[from] move: Sleep Talk\n|-terastallize|p1a: Ditto|Water')
 cast,=ledger.tera_history();assert cast['transform_or_form_change_observed'] and cast['moves_in_that_entry'][0]['called_or_modified']
 assert cast['identity_claim'].startswith('Unresolved')


def test_orphan_cast_does_not_invent_a_holder_and_private_requests_are_ignored():
 ledger=PublicIdentityLedger().feed('|request|{"side":{"pokemon":[{"species":"Drednaw"}]}}\n|-terastallize|p1a: Drednaw|Water')
 cast,=ledger.tera_history();assert cast['episode'] is None and cast['entry_line'] is None and ledger.issues
 with pytest.raises(TypeError):ledger.feed({'private':'request'})


def test_streaming_and_whole_log_have_identical_provenance():
 log='|switch|p1a: A|Drednaw, L81|100/100\n|switch|p2a: B|Mew, L80|100/100\n|-terastallize|p1a: A|Water\n|detailschange|p1a: A|Drednaw, L81, tera:Water\n|-terastallize|p2a: B|Steel'
 whole=PublicIdentityLedger().feed(log);stream=PublicIdentityLedger()
 for line in log.splitlines():stream.line(line)
 assert whole.facts==stream.facts and whole.tera_history()==stream.tera_history()
 assert len(whole.tera_history())==2


def test_real_failed_public_prefix_retains_the_original_water_cast():
 path=Path(__file__).resolve().parents[1]/'runs/engine/clean_episodes_failure_v54/public_fixture.json'
 if not path.exists():pytest.skip('Local diagnostic evidence is not distributed with repository')
 public=json.loads(path.read_text())['public_log'];ledger=PublicIdentityLedger().feed(public)
 cast=next(c for c in ledger.tera_history() if c['side']=='p1')
 assert cast['displayed_species_at_entry']=='Drednaw' and cast['tera_type']=='Water'
 assert {m['value'] for m in cast['moves_in_that_entry']}=={'Stone Edge','Shell Smash'}
 assert any(f.kind=='move' and f.value=='Hyper Voice' and f.side=='p1' and f.episode!=cast['episode'] for f in ledger.facts)
 assert not ledger.issues

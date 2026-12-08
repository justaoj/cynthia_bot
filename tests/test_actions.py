from cynthia.battle.actions import legal_actions


def request():
    return {"active": [{"moves": [{"id": "tackle", "pp": 5}, {"id": "rest", "disabled": True}],
                        "canTerastallize": "Normal"}],
            "side": {"pokemon": [{"active": True, "condition": "50/100"},
                                  {"active": False, "condition": "100/100"},
                                  {"active": False, "condition": "0 fnt"}]}}


def test_moves_tera_switch_and_fainted():
    assert [a.command for a in legal_actions(request())] == ["move 1", "move 1 terastallize", "switch 2"]


def test_forced_switch_and_wait():
    r = request(); r["forceSwitch"] = [True]
    assert [a.command for a in legal_actions(r)] == ["switch 2"]
    r["wait"] = True
    assert not legal_actions(r)


def test_trapped_and_exhausted_moves():
    r = request(); r["active"][0]["trapped"] = True
    r["active"][0]["moves"][0]["pp"] = 0
    assert not legal_actions(r)

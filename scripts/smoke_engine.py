"""Verify Gen 9 species, Tera choices, and a 100 ms MCTS search."""
import json
import subprocess
import time
from pathlib import Path
from poke_engine import State, Side, Pokemon, Move, monte_carlo_tree_search

ROOT = Path(__file__).resolve().parents[1]


def main():
    one = Pokemon(id="miraidon", level=80, types=("electric", "dragon"),
                  base_types=("electric", "dragon"), hp=300, maxhp=300,
                  ability="hadronengine", base_ability="hadronengine", tera_type="electric",
                  moves=[Move(id="electrodrift"), Move(id="dragonpulse")])
    two = Pokemon(id="koraidon", level=80, types=("fighting", "dragon"),
                  base_types=("fighting", "dragon"), hp=300, maxhp=300,
                  ability="orichalcumpulse", base_ability="orichalcumpulse", tera_type="fire",
                  moves=[Move(id="collisioncourse"), Move(id="dragonclaw")])
    state = State(side_one=Side(pokemon=[one]), side_two=Side(pokemon=[two]))
    started = time.monotonic()
    result = monte_carlo_tree_search(state, duration_ms=100, threads=1)
    options = [vars(r) for r in result.side_one]
    assert result.total_visits > 0
    assert any("tera" in r["move_choice"] for r in options), options
    record = {"passed": True, "duration_ms": 100, "threads": 1, "seconds": time.monotonic()-started,
              "total_visits": result.total_visits, "options": options,
              "build_flags": "--features poke-engine/terastallization --no-default-features",
              "code_version": subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT,text=True).strip()}
    (ROOT/"runs/setup/smoke_engine.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()

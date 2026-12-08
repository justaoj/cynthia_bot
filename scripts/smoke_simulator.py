import json
import random
import subprocess
import time
from cynthia.battle.actions import legal_actions
from cynthia.eval.simulator import Simulator, ROOT


def main():
    rng = random.Random(20261206)
    started = time.monotonic()
    choices = 0
    with Simulator() as sim:
        state = sim.call(op="init", seed=[1, 2, 3, 4])
        while not state["ended"]:
            if choices >= 5000:
                raise RuntimeError("Smoke game exceeded 5000 choices")
            pending = [(i, legal_actions(v["request"])) for i, v in enumerate(state["views"])]
            pending = [(i, a) for i, a in pending if a]
            if not pending:
                raise RuntimeError("No legal action in an unfinished game")
            for side, actions in pending:
                state = sim.call(op="choose", side=f"p{side+1}", choice=rng.choice(actions).command)
                choices += 1
    result = {"passed": True, "opponent": "random legal vs random legal", "seed": [1,2,3,4],
              "policy_seed": 20261206, "winner": state["winner"], "turns": state["turn"],
              "choices": choices, "seconds": time.monotonic()-started,
              "code_version": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()}
    (ROOT / "runs/setup/smoke_simulator.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

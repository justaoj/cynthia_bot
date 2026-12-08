import importlib.metadata as md
import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
record = {"python3": platform.python_version(), "node": subprocess.check_output(["node","--version"],text=True).strip(),
          "simulator_commit": subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT/"vendor/pokemon-showdown",text=True).strip(),
          "code_version": subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
          "packages": {d.metadata["Name"]:d.version for d in md.distributions()},
          "poke_engine_flags":"--features poke-engine/terastallization --no-default-features",
          "flag_verification": {"readme":"https://github.com/pmariglia/poke-engine/blob/main/README.md",
              "installation":"https://poke-engine.readthedocs.io/en/latest/installation.html",
              "features":"https://docs.rs/crate/poke-engine/0.0.48/features",
              "verified":"terastallization implies gen9; actual Tera MCTS choices verified by smoke test"}}
(ROOT/"runs/versions.json").write_text(json.dumps(record,indent=2)+"\n")
licenses = []
for d in md.distributions():
 m=d.metadata
 licenses.append({"name":m["Name"],"version":d.version,"license":m.get("License-Expression") or m.get("License"),
                  "classifiers":[x for x in m.get_all("Classifier",[]) if "License" in x]})
(ROOT/"runs/setup/python-licenses.json").write_text(json.dumps(licenses,indent=2)+"\n")

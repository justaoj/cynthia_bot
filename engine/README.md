# Engine patches (candidates, not used by the live bot)

The bot's move search is [poke-engine](https://github.com/pmariglia/poke-engine) (MIT). The live bot uses the
**unmodified pinned build**: `owlsowo/poke-engine` at commit `a3441bc080cf734a33b64986fed3f41e92d72037`.

The four patches in [`patches/`](patches/) are experimental changes for testing candidates. Apply them **in order** to
a checkout of that commit (from the repository root, `patch -p1 < file`; the patched tree was checked to match the
tree the numbers below were measured on):

| Patch | Adds |
|---|---|
| `01_tunable_params.patch` | Run-time parameters (`set_params`, `get_params`, `reset_params`, `evaluate`): every evaluation constant, the exploration constant and the sigmoid scale. |
| `02_speed_damage_terms.patch` | Two optional evaluation terms, `faster` and `damage` (weight 0 = off). |
| `03_learned_leaf_eval.patch` | Optional learned leaf evaluator (`load_net`, `net_features`, `net_value`; mixed in with `net_mix`, optionally relative to the root with `net_relative`). Off when `net_mix` is 0 or no model is loaded. |
| `04_seeded_search_gil.patch` | Optional `seed` argument for the search (reproducible with one thread and an iteration limit) and the Python GIL released during search. |

## Default behaviour is unchanged

Every addition is off by default. Each stage was compared with the one before it at default settings:

- Patch 01 vs the unmodified engine: byte-identical state strings and outputs on 2,734 logged decisions; payoff
  matrices bit-identical in the 97 of 100 states where both builds reached the same search depth.
- Patch 02 vs 01: identical on 400 positions (12,704 damage calls, 3,496 turn-generation calls, `evaluate`).
- Patch 03 vs 02: state strings and `evaluate` identical on 2,000 positions (no model, and model with `net_mix` 0).
  The search itself is randomly seeded, so unchanged search behaviour is argued from the code path (no network code runs).
- Patch 04 vs 03: identical on 300 positions (9,504 damage calls, 2,599 turn outcomes); unseeded search differs only
  by run-to-run noise.

Check a build yourself with `scripts/check_engine_variant.py`.

## Build

Apply the patches, then build the patched source (here `<patched-source>`) into its own folder:

```sh
pip install --target runs/engine/versions/<name> \
  --config-settings="build-args=--features poke-engine/terastallization --no-default-features" \
  ./<patched-source>/poke-engine-py
```

Select it with `PYTHONPATH=runs/engine/versions/<name>:.`. Nothing in the live ladder configuration points at these
builds; adopting one would be a separate decision.

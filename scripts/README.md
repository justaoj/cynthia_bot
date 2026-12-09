# `scripts/` – command-line tools

Most of the ~350 files here are launchers and checks for individual past experiments. You need a
handful of them. Run Python scripts from the repository root as modules, for example
`.venv/bin/python3 -m scripts.run_public_ladder`.

## The ones you are likely to use

| Script | What it does |
|---|---|
| `generate_sets.cjs` | Runs Showdown's team generator many times and counts every set (the belief prior) |
| `enrich_sets.cjs` | Adds derived data to the set counts |
| `simulator.cjs` | Local battle simulator used by paired-game tests |
| `run_public_ladder.py` | Plays 100 ladder games on a dedicated account; resumable |
| `benchmark_foulplay.py` | Paired games against a local, unmodified Foul Play |
| `verify_external.py` | Independent recheck of a benchmark's score, intervals and compute |
| `measure_ladder_budgets.py` | Position-agreement test at several thinking times |
| `reconstruct_all.py` | Rebuilds downloaded replays exactly in Showdown's simulator |
| `build_dataset.py` | Turns rebuilt replays into training examples |
| `train_policy_stream.py` | Trains the policy/value network on replay data |
| `selfplay_cycle.py` | Self-play training loop |
| `export_features_v2.cjs` | Exports move and species metadata from Showdown's data |

## Naming of the rest

| Prefix | Meaning |
|---|---|
| `audit_` | Checks one mechanic or data source against Showdown |
| `benchmark_`, `evaluate_`, `internal_` | Paired-game comparisons for one experiment |
| `launch_`, `supervise_`, `extend_`, `finalize_` | Start, monitor, lengthen or close an experiment run |
| `validate_`, `review_` | Independent rechecks of a finished result |
| `native_`, `probe_`, `measure_` | Measurements of the native engine |

A suffix like `_v64` ties a script to experiment 64. Each records the exact source hashes it ran
against, so results stay reproducible.

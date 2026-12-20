# Harness v2: measuring tools

Base: the code before this change (public `main` 08abfb2).
At default settings, no engine chooses moves any differently. The gated file `cynthia/engine/floor.py` is **not
modified**. `runs/gates/default.json` pins it, and changing it would stop live play. `gate.status()` still
returns `(True, 'ok')`.

## What changed

| File | Change |
|---|---|
| `cynthia/engine/default_engine.py` | `DefaultEngine(..., iterations=0)`. When `iterations > 0`, `choose()` runs `_choose_iteration_limited`. For that one decision it does two things: it swaps `floor.monte_carlo_tree_search` for `mcts(state, duration_ms=1, iterations=N, threads=1)`, and it sets a wall budget that never binds. That way all 4 worlds are built and each one is searched for exactly N iterations. Everything is restored afterwards. Diagnostics gain `iterations_per_world` and get `native_ms_requested=0`. With the default 0, the attribute is never set and the code path is the old one. `PivotEngine` and `MatrixEngine` inherit this through `**kwargs`. In Matrix mode the matrix step itself is still time-limited. |
| `scripts/run_screen.py` | Adds `--iterations`, the iteration audit, the continuous ordered pool, `--h0/--h1/--alpha/--beta`, `--seed-file` and an explicit `inconclusive` result. The `--workers` default is now `cpu_count-1`. `--pair-offset` is now required unless `--seed-file` is given. Every other option keeps its meaning and default. |
| `scripts/build_seed_set.py` | New: builds a balanced seed set. |
| `scripts/compare_fp_runs.py` | Refuses to run (exit 1) when `schedule.jsonl` is missing from either folder. Games that the schedule does not know are skipped and counted instead of being guessed by completion order. Reports `native_iterations_per_decision`, the second/first iteration ratio, and per-searched-decision iterations from the probe record. |
| `scripts/probe_client.py`, `scripts/run_fp_probe.py` | Each decision record now carries `native_visits`, `worlds_completed` and `native_ms_requested`. The probe writes `compute.json` at the end. The client already summed `native_visits` per game in `search_diagnostics`; this adds the per-decision values. |
| `tests/test_harness_v2.py` | 10 new tests. |

## Usage

- **Iteration budget**: `--iterations 20000` means 20000 native iterations per world per decision, for both sides. `--budget-ms` then only labels the run and is not part of validity.
- **Compute audit**: each game record stores `iterations` as a per-decision list per side. `report.json` gains:
  - `compute_audit`: for each side, mean iterations per decision and per searched decision, plus the min/max and wall seconds.
  - `iteration_ratio`: the candidate's mean iterations per searched decision divided by the default's.
  - `wall_ratio`: the old `compute_ratio`, still reported under that name too.

  The validity check uses `iteration ratio == 1` in iteration mode and `0.95 <= iteration ratio <= 1.05` in time mode. In iteration mode the over-budget check is dropped. Journals from before this change have no counts, so they fall back to the old wall-time check.
- **Pool**: a new game is submitted whenever a worker is free. The sequential test reads only the contiguous prefix of finished pairs, so the stop decision does not depend on how many workers there are or which game finishes first. Games that finish after the stop go to `overflow.jsonl` and never into the report.
- **Test bounds**: for example `--h0 0.50 --h1 0.525 --alpha 0.05 --beta 0.05`. The defaults are unchanged. When the cap is reached, the decision reads `inconclusive`. `pentanomial.py` is unchanged.
- **Seed sets**: `python3 scripts/build_seed_set.py --start 960000 --candidates 400 --iterations 20000 --output runs/eval/seeds_v1.json`, then `run_screen.py --seed-file runs/eval/seeds_v1.json`.
  - **Build the set with the baseline only**: default vs default, never with a candidate or any screen result.
  - Use seed ranges that tuning does not use.
  - For each seed, the builder plays the default against itself 2 or more times (`--replays`) with different engine RNG salts. It keeps the seed when the winning seat differs between replays.
  - The output is a JSON list. Details go to `<output>.meta.json`.

## Test results (container, 2 cores)

- `pytest tests` (with `PYTHONPATH=.:runs/engine/versions/struggle_pr29`):
  - Baseline before this change: 280 passed, 17 skipped.
  - Now: **290 passed, 17 skipped, 0 failed**.
  - `test_default_time_limited_path_matches_pre_v2_engine` loads the pre-change `default_engine.py` (frozen in `tests/fixtures/default_engine_pre_v2.py`) and runs it against the new version. Both use a fake clock and a recording fake search. They produce the same action, the same native-call kwargs (`duration_ms`, `threads` only) and the same diagnostics.
  - `test_default_engine.py` still finds identical instance state between the legacy chain and the new `DefaultEngine`.
- `--candidate pivot --iterations 2000`, 16 games, 2 workers: iteration ratio **1.000** (8000/8000 per searched decision on both sides), valid. Pairs were journaled in order 0–7. The decision was `inconclusive` at the cap.
- `--budget-ms 100`, default vs default, 8 games, `--h1 0.525`: iteration ratio 0.984, which passes [0.95, 1.05]. Wall ratio 0.998. The test reported `h1 = 0.525` and `inconclusive`.
- Forced early stop (`--h1 0.9 --alpha 0.4 --beta 0.4`): the run stopped after pair 0 with `accept_h1`. Both games of pair 1 went to `overflow.jsonl`: one had already finished and one was still running. A resume played no further games.
- Tunable build (`--engine-version tunable_v1 --candidate-params '{}' --iterations 1000`): ran, 4000/4000.
- `build_seed_set.py`, 6 candidate seeds at 2000 iterations: kept 1 (`[970001]`). A screen with `--seed-file` played its pairs in list order.
- `compare_fp_runs.py` exits 1 with a clear message when `schedule.jsonl` is missing, and reports iterations when both folders have it.

## Not done / caveats

- **Games are not reproducible.** The native MCTS is not deterministic even with a fixed iteration count (same state, 3000 iterations, the visit counts differed between runs). Iteration mode makes compute equal, not games repeatable. For the same reason, a seed dropped as "fixed" was only fixed in its replays.
- **Iteration mode works by temporarily patching the module global inside `DefaultEngine`.** This is safe because a screen runs one engine at a time per process. It is not meant for live or threaded play. It also does not apply to engines outside the `DefaultEngine` family.
- **Foul Play's compute is not audited.** It uses a fixed `--search-time-ms`, and measuring its iterations would mean changing Foul Play. `run_fp_probe.py` was not run here because Foul Play is not installed in this container. `compute_summary` and the compare script were tested on synthetic folders.
- **`--iterations` was not added to `run_fp_probe` / the live client.**
- **Choosing the default `--h1` remains open.** For example, a seed set plus `--h1 0.525` needs roughly 4× the games of `--h1 0.55`.

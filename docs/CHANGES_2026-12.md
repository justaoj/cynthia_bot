# Changes since the last public version (December 2026)

Previous public version: commit `6c3db87` (16 Dec 2026).

**The live bot's default is unchanged, and no candidate below has been adopted.** Everything in the
"Candidates" sections is a test result, not a change to how the ladder bot plays.

## Clean-up

- Modules in `cynthia/`: 147 -> 69 (79 removed). Scripts: 369 -> about 65. Test files: 119 -> 58.
  See [layout.md](layout.md) for what was kept and why.
- One gate (`cynthia/eval/gate.py`) instead of several separate ones.
- Tests: `tests/ci_tests.txt` lists the files that need only pip packages.

## New tools

| Tool | Purpose |
|---|---|
| `scripts/run_screen.py` | Self-play screen, candidate vs default, side-swapped pairs on the same teams and battle seed, in one process. Options for candidate engines and engine numbers. Sequential test (H0 50% / H1 55%, α = β = 0.05) or fixed length. |
| `scripts/run_fp_probe.py` | Cynthia vs an unmodified Foul Play on a local server; candidate runs; two variants can play the same schedule of teams, seeds and sides. |
| `scripts/compare_fp_runs.py` | Paired comparison of two Foul Play runs. |
| `scripts/check_engine_variant.py` | Checks that a patched engine build gives identical outputs to a reference build at default settings. |
| `scripts/spsa_tune.py` | SPSA tuning of engine parameters by self-play pairs. Not yet run. |
| `scripts/collect_states.py` | Collects decision states for engine checks and training. |
| `cynthia/engine/pivot_fix.py` | Candidate: models the switch-in after U-turn / Volt Switch correctly. |
| `engine/patches/` | Four optional patches to poke-engine (run-time parameters, speed/damage terms, learned leaf evaluator, seeded search). See [engine/README.md](../engine/README.md). |

## Test protocol

- Self-play screen: validity requires no crashes or illegal choices, candidate compute at most 1.05x the
  default, and at most 2% of decisions over budget.
- Foul Play runs: equal compute means Foul Play samples 2 battles at half of Cynthia's budget each.
- Owner's protocol: 2 s screens, 5 s Foul Play confirmation, then 20-game ladder batches.

## Measured results

### Against Foul Play

| Cynthia setting | Budget (Cynthia / Foul Play) | Games | Score | 95% interval |
|---|---|---|---|---|
| Live default (older runs) | 500 ms / 250 ms x2 | 400 | 205-195, 51.3% | 46.8-55.3 |
| Live default (older runs) | 1000 ms | 400 | 201-199, 50.3% | n/a |
| Default (tunable build, default numbers) | 500 / 250 x2 | 400 | 205-195, 51.3% | 46.8-55.3 |
| Exploration 0.7 (same teams as the row above) | 500 / 250 x2 | 400 | 215-185, 53.8% | 49.5-58.3 |
| Paired difference, exploration 0.7 minus default | | 400 pairs | +2.5 points | -3.5 to +8.8 |
| Default vs pivot-fix + exploration 0.7, same teams | 2000 / 1000 x2 | 200 each | running | |

### Self-play screens (candidate vs default engine)

| Candidate | Budget | Games | Score | 95% interval |
|---|---|---|---|---|
| Exploration 0.7 (default 1.414) | 500 ms | 300 | 164-136, 54.7% | 49.7-59.3 |
| Exploration 0.5 | 500 ms | 300 | 162-137-1, 54.2% | 49.0-59.3 |
| Pivot fix | 500 ms | 300 | 146-154, 48.7% | 45-52 |
| Pivot fix + exploration 0.7 | 2000 ms | 400 | 204-196, 51.0% | 46.8-55.3 |
| Eight evaluation constants refitted to game outcomes | 500 ms | 300 | 124-176, 41.3% | 36.3-46.7 |
| `faster` = 15 and `damage` = 30 evaluation terms | 500 ms | 300 | 140-160, 46.7% | 42-51 |
| Learned network, net_mix 0.5, relative to root | 500 ms | 300 | 136-164, 45.3% | 40.7-50.0 |
| Value net overriding search at the root | 2000 ms | 72 | 24-48, 33.3% | n/a |
| Matrix-game (payoff-table) root rule | 2000 ms | 70 | 18-52, 25.7% | n/a |

### Offline judges of the winner (held-out games)

| Judge | Human replays: accuracy / Brier | Bot self-play: accuracy / Brier |
|---|---|---|
| Engine evaluation, one fitted logistic scale | 65.8% / 0.209 | 72.5% / 0.177 |
| Learned network (TD 0.85) | 66.2% / 0.205 | 73.8% / 0.170 |

### Other measurements

- Ladder: 100 games 73-27 (Elo 1000 -> 2009); latest batch 12-8; Elo 2019, Glicko 1858±33, GXE 86.9%.
- Mirror self-play with fixed seeds: the same side won 127 of 150 games when replayed (team and seed effects are large).
- Fallback to a max-damage heuristic: 0.18% of decisions. Exactly-one-legal-option decisions: 2.3%.
- More worlds did not help offline: 4 worlds (305 ms) 70.6% agreement with 10 s search labels; 53 worlds (3.85 s) 69.5%.
- Fixed 1 s vs ladder time manager (up to 8 s): 138-162 (46.0%), interval 41.3-50.3.
- Offline set prediction improvements were negligible (top-1 34.1% -> 34.4%).

### Reading these results

Exploration 0.7 scored above 50% in both self-play (54.7%) and against Foul Play (53.8%), but the
intervals include 50%, the paired difference against Foul Play is +2.5 points (-3.5 to +8.8), and it
has not reached the 55% target. The pivot fix, the refitted constants, the speed/damage terms, the
learned network, the value-net root and the matrix-game root rule did not beat the default in
self-play. No candidate has been adopted; the live default is unchanged.

# Code layout after the clean-up

Everything that only served a finished experiment was removed from the working tree: 79 of 147 modules in
`cynthia/` (147 -> 69), 312 of 369 scripts and 61 of 119 test files. The full earlier tree is the git tag
`pre-simplify` in the author's private working repository; in this public repository the previous
version is commit `6c3db87` (16 Dec 2026), reachable with

    git worktree add ../cynthia_old 6c3db87

## What decides a move

The files marked "plays" are the import closure of `cynthia/client/main.py` and `cynthia/client/ladder_main.py`.
They are byte-identical to `pre-simplify` except for one import line in five files (the gate import).
`cynthia/eval/gate.py` refuses to play if any of them changes; `scripts/make_gate.py` explains how to re-pin.

| File | Plays | Purpose |
|---|---|---|
| `cynthia/__init__.py` | yes | Original Gen 9 Random Battle agent |
| `cynthia/battle/actions.py` | yes | Legal singles choices derived exclusively from a private Showdown request |
| `cynthia/battle/borrowed_items_v32.py` | yes | Versioned correction: item effects do not always reveal a held item |
| `cynthia/battle/no_target_v45.py` | yes | No-target move annotations are not roster observations or Pressure targets |
| `cynthia/battle/tracker.py` | yes | Public-protocol battle tracker with private-request reconciliation |
| `cynthia/beliefs/evidence.py` | yes | Conservative evidence about original sets, distinct from current battle state |
| `cynthia/beliefs/model.py` | yes | Original discrete empirical beliefs. Contradictions remain explicit |
| `cynthia/client/decision_trace.py` | yes | Measured native decision evidence; unavailable values are never fabricated |
| `cynthia/client/ladder_executor.py` | yes | Carry the client's existing hard deadline across the process boundary |
| `cynthia/client/ladder_initializer.py` | yes | Initialize the unchanged native package with the ladder-only timing wrapper |
| `cynthia/client/ladder_main.py` | yes | Ladder-specific timing; corrected floor policy and comparison client unchanged |
| `cynthia/client/main.py` | yes | Canonical client: the validated Snow/ability candidate is the default floor |
| `cynthia/client/replay_log.py` | yes | Save the bot's own copy of every finished battle (wins, losses and ties) as a Showdown replay (.html) and raw log (.log) |
| `cynthia/client/search_recovery.py` | yes | Sanitized, nonblocking recovery of between-game search rejections |
| `cynthia/client/snow_initializer_v134.py` | yes | Select a permitted native binary only inside Cynthia's spawned worker |
| `cynthia/client/snow_main_v134.py` | yes | Immediate-choice Showdown client. Credentials never enter logs or configuration |
| `cynthia/client/worker.py` | yes | One persistent CPU decision worker for controlled external benchmarks |
| `cynthia/data/collect.py` |  | Polite, resumable public-only top-200 replay collection (stdlib HTTP) |
| `cynthia/engine/ability_effects_v108.py` | yes | Public-only ability effect lifecycle, isolated from frozen historical policies |
| `cynthia/engine/bayes_evidence.py` | yes | Compose independently audited public speed and original-item evidence |
| `cynthia/engine/bench_recovery_v9.py` | yes | Conditional Regenerator recovery for a confirmed outgoing public identity |
| `cynthia/engine/choice_context_v5.py` | yes | Public Choice-item root locking, kept separate from frozen V4 trials |
| `cynthia/engine/conditional_damage_v20.py` | yes | Third damage-evidence attempt: conditional current items and exact HP bins |
| `cynthia/engine/conditional_items_v14.py` | yes | Conditional current-item history, used only in sampled no-Illusion teams |
| `cynthia/engine/conditional_moves_v16.py` | yes | Retain original moves/PP only inside sampled no-Illusion team hypotheses |
| `cynthia/engine/conditional_origins_v15.py` | yes | Retained original items conditional on a sampled no-Illusion opposing team |
| `cynthia/engine/context_v4.py` | yes | Versioned public lifecycle memory for native root volatile states |
| `cynthia/engine/convert.py` | yes | Original schema adapter to the permitted poke-engine Python API |
| `cynthia/engine/damage_evidence_v10.py` | yes | Soft public damage likelihoods in a deliberately narrow stable context |
| `cynthia/engine/damage_evidence_v11.py` | yes | Unselected damage prototype with public Tera-return projection corrected |
| `cynthia/engine/damage_search_v28.py` | yes | Unselected damage-only candidate; rejected clock/own-PP bundle is excluded |
| `cynthia/engine/default_engine.py` |  | The default decision engine in one place |
| `cynthia/engine/expected_value_v6.py` | yes | Original experimental root-value aggregation; no promotion or default use |
| `cynthia/engine/expectimax.py` |  | Independent native expectiminimax backend using the public Python API |
| `cynthia/engine/floor.py` | yes | Experimental sampled-world native MCTS, authorized with Phase 4 still FAILED |
| `cynthia/engine/identity_history_v7.py` | yes | Separate public-only inference view; core Tracker remains untouched |
| `cynthia/engine/ladder_clock.py` | yes | Pure timer bookkeeping; safe to import before selecting a native package |
| `cynthia/engine/ladder_time.py` | yes | Ladder-only timing over the unchanged corrected floor and sampled worlds |
| `cynthia/engine/live_pressure_v17.py` | yes | Live-target Pressure eligibility for the conditional retained-move view |
| `cynthia/engine/mechanics.py` | yes | Public-only mechanics memory and versioned native-state corrections |
| `cynthia/engine/original_item_evidence.py` | yes | Retain verified original held items after public consumption/removal |
| `cynthia/engine/snow_state_v130.py` | yes | Canonical Snow input for the unchanged native engine, isolated from parents |
| `cynthia/engine/speed_evidence.py` | yes | Conservative speed evidence from public same-priority attacking moves |
| `cynthia/engine/stratified.py` | yes | Systematic active-set sampling with a shared nuisance bench per decision |
| `cynthia/engine/supported_damage_v60.py` | yes | Abstain when the unchanged native model rejects every original role |
| `cynthia/engine/tera_return_v11.py` | yes | Restore explicit public Tera return details without changing core Tracker |
| `cynthia/engine/time_manager.py` | yes | Decision budgets capped by the public timer bank; no artificial pacing |
| `cynthia/engine/worlds.py` | yes | Sample native-engine worlds from public observations and our private request |
| `cynthia/eval/assistance_protocol.py` | yes | Precommitted native-assistance protocol and paired sequential test |
| `cynthia/eval/compute.py` |  | Audit externally emitted search allocations without inspecting opponent code |
| `cynthia/eval/gate.py` | yes | The one gate for the playing code |
| `cynthia/eval/policies.py` | yes | Original public-information baselines. Hidden simulator state is never accepted |
| `cynthia/eval/position_corpus.py` |  | Fixed public/own-private positions; original hidden truth is never copied |
| `cynthia/eval/promotion.py` |  | Current user-approved acceptance rules; historical raw reports stay immutable |
| `cynthia/eval/simulator.py` |  | A managed simulator subprocess; no opponent source imports |
| `cynthia/eval/statistics.py` |  | Outcome statistics and conservative promotion decisions for paired games |
| `cynthia/learn/action_beliefs.py` |  | Experimental Use A: action-likelihood importance resampling of hidden sets |
| `cynthia/learn/expert_model.py` |  | Width256, three-layer policy/value helper; all search remains native |
| `cynthia/learn/features.py` | yes | Stable public/private-own features; no opponent hidden truth is accepted |
| `cynthia/learn/features_v2.py` | yes | Public matchup features and conservative generated-set posterior summaries |
| `cynthia/learn/features_v3.py` |  | Per-Pokemon slot features: everything revealed so far, for all twelve Pokemon |
| `cynthia/learn/inference.py` | yes | Experimental direct policy inference from public state and own request only |
| `cynthia/learn/model.py` | yes | Small original action-conditioned policy and public-state value network |
| `cynthia/learn/model_v2.py` | yes | Versioned policy/value MLP for explicit public matchups and belief summaries |
| `cynthia/learn/model_v3.py` |  | Policy/value network over per-Pokemon slots (features_v3) |
| `cynthia/learn/native_assistance.py` |  | Original network assistance to the corrected, unchanged native search |
| `cynthia/search/__init__.py` |  | Original experimental simultaneous-move learning search |
| `cynthia/search/uct.py` |  | Decoupled UCT with native chance transitions and batched network leaves |
| `cynthia/search/view.py` |  | Hypothetical player views from sampled native states; never simulator truth |

## Not done yet

The live engine is still the chain of small subclasses ending in `SnowAbilityDamageFloor`.
`cynthia/engine/default_engine.py` does the same steps as one class (`tests/test_default_engine.py` compares them).
Making it the live engine and deleting the chain classes changes playing files, so it needs that test to pass on
the Mac first and a new gate manifest (`make_gate.py --approve`).

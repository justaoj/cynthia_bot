# cynthia_bot

A Pokémon Showdown bot for **Gen 9 Random Battle**, written from scratch in Python.

cynthia_bot reads a battle from Showdown's protocol, maintains a probability distribution over
the opponent's hidden sets, samples complete guesses of the opponent's team ("worlds"), searches
each world with simultaneous-move Monte Carlo Tree Search, and plays the action with the highest
visit share across worlds. A data pipeline reconstructs top-200 ladder replays into ~1.75 million
labelled decisions for a policy/value network, and every change is accepted or rejected by paired
self-play statistics.

**Current strength:** at equal compute it plays level with
[Foul Play](https://github.com/pmariglia/foul-play), a top-50-rated open-source Random Battle bot.

| Benchmark (400 paired games, equal search budget, one CPU worker each) | Result | 95% CI |
|---|---|---|
| vs Foul Play, 500 ms per decision | **205–195 (51.25%)** | 46.75–55.75% |
| vs Foul Play, 1000 ms per decision | **201–199 (50.25%)** | 45.50–54.75% |

---

## Contents

1. [Decision pipeline](#1-decision-pipeline)
2. [Architecture of the default engine](#2-architecture-of-the-default-engine)
3. [Battle state tracking](#3-battle-state-tracking)
4. [Opponent beliefs (probability model)](#4-opponent-beliefs-probability-model)
5. [World sampling](#5-world-sampling)
6. [Search](#6-search)
7. [Learning](#7-learning)
8. [Search-assistance experiments](#8-search-assistance-experiments)
9. [Evaluation methodology](#9-evaluation-methodology)
10. [Data pipeline and datasets](#10-data-pipeline-and-datasets)
11. [Mechanics audit](#11-mechanics-audit)
12. [Results](#12-results)
13. [Repository structure](#13-repository-structure)
14. [Running](#14-running)
15. [Limitations](#15-limitations)
16. [Credits and license](#16-credits-and-license)

---

## 1. Decision pipeline

```
Showdown websocket
      │  public protocol lines + our private |request| JSON
      ▼
Tracker ──────────── public state of both sides, exact private state of ours
      │
      ▼
Beliefs ──────────── P(set | species, evidence) for each opponent Pokémon
      │
      ▼
World sampler ────── W complete battle states drawn from the beliefs (default W = 4)
      │
      ▼
Native MCTS ──────── one time-boxed search per world (poke-engine, Rust)
      │
      ▼
Aggregation ──────── mean visit share per legal action across worlds
      │
      ▼
Action ───────────── argmax → "/choose move 2" (sent immediately)
```

When search cannot run (single legal action, Revival Blessing target choice, nearly empty timer
bank, or every world fails), a max-damage heuristic chooses ([§6.5](#65-fallback)).

---

## 2. Architecture of the default engine

The default policy is `SnowAbilityDamageFloor`, built as a chain of small subclasses. Each layer
adds one piece of public-information handling on top of a tested parent and was kept only after
passing its own correctness checks and paired-game tests. This keeps every historical
experiment reproducible from pinned sources.

| Layer (child → parent) | File | Adds |
|---|---|---|
| `SnowAbilityDamageFloor` | `engine/snow_state_v130.py` | Maps Showdown's `Snowscape` to the engine's `snow` weather |
| `AbilityDamageFloor` | `engine/ability_effects_v108.py` | Public ability lifecycles (Slow Start, Flash Fire, suppression by Gastro Acid / Neutralizing Gas) |
| `SupportedDamageFloor` | `engine/supported_damage_v60.py` | Damage evidence abstains when no generated role explains an observation |
| `DamageSearchFloor` | `engine/damage_search_v28.py` | Damage likelihoods inside world sampling |
| `LivePressureMovesFloor` | `engine/live_pressure_v17.py` | Pressure PP drain only from a live target |
| `ConditionalMovesFloor` | `engine/conditional_moves_v16.py` | Original moves/PP kept inside sampled no-Illusion hypotheses |
| `ConditionalOriginFloor` | `engine/conditional_origins_v15.py` | Original items retained after consumption, per hypothesis |
| `ConditionalItemFloor` | `engine/conditional_items_v14.py` | Current-item history per hypothesis |
| `TeraReturnFloor` | `engine/tera_return_v11.py` | Tera state of returning Pokémon from switch details |
| `RecoveryBayesFloor` | `engine/bench_recovery_v9.py` | Regenerator healing on a sampled bench |
| `IdentityBayesFloor` | `engine/identity_history_v7.py` | Illusion detection from moves no Illusion form can learn |
| `ChoiceBayesFloor` | `engine/choice_context_v5.py` | Choice-item move locks |
| `ContextBayesFloor` | `engine/context_v4.py` | Lifecycles of volatile effects (Encore, Taunt, sleep, Protosynthesis, …) |
| `BayesFloor` | `engine/bayes_evidence.py` | Speed and original-item likelihoods |
| `MechanicsFloor` | `engine/mechanics.py` | Public mechanics memory, projected native-state corrections |
| `FloorPolicy` | `engine/floor.py` | Multi-world MCTS, aggregation, fallback |

The ladder variant `LadderFloor` (`engine/ladder_time.py`) wraps the default with timer-bank-aware
time management ([§6.4](#64-ladder-time-manager)).

---

## 3. Battle state tracking

`cynthia/battle/tracker.py` converts protocol lines into a state model.

- **Per Pokémon:** species, level, HP (exact for our side, percentage for the opponent), status,
  boosts, volatiles, current/last item, current/base/temporary ability, revealed moves and PP,
  Tera state, transformation and original species.
- **Per side:** active slot, side conditions with start turns, Tera usage, identity history of
  every appearance.
- **Field:** weather and terrain with start turns, Trick Room and other field effects, turn.
- **Private reconciliation:** our exact HP, stats, moves and PP come from the `|request|` JSON.
- **Legal actions** (`battle/actions.py`): moves that are enabled and have PP, each with and
  without Terastallization when available; switches to non-fainted bench Pokémon unless trapped;
  fainted targets for Revival Blessing.

**Validation:** every strictly reconstructed replay is replayed through the tracker from both
players' views and compared field by field with the simulator's true state.
**31,653 battles, zero mismatches** on tracked fields.

---

## 4. Opponent beliefs (probability model)

### 4.1 Prior from the official generator

`scripts/generate_sets.cjs` runs Showdown's Gen 9 Random Battle team generator 1,000,000 times
and counts every complete set $c$ (level, item, ability, four moves, Tera type) per species $s$:

$$P_0(c \mid s) = \frac{n(c)}{\sum_{c'} n(c')}$$

It also records histograms of how many team members share each type and each weakness. Their
maxima become team-composition caps for sampling.

### 4.2 Hard evidence

A candidate survives only if it is consistent with what has been revealed
(`beliefs/model.py`): revealed moves $\subseteq$ candidate moves; revealed item, ability and
Tera type equal the candidate's; candidate Speed inside known bounds.

Evidence describes the **original** set (`beliefs/evidence.py`). After item-transfer moves
(Trick, Switcheroo, Thief, …) or abilities (Magician, Pickpocket, …) the item constraint is
dropped; transformed Pokémon use pre-transform moves; form-changed abilities map back to the
original; an unconfirmed displayed identity (possible Illusion) contributes no evidence.

### 4.3 Soft evidence and the posterior

Suggestive observations multiply the prior by a likelihood $L_k(c) \le 1$ instead of removing
candidates:

| Observation | Likelihood for an inconsistent candidate |
|---|---|
| Took entry-hazard damage | × 0.05 for Heavy-Duty Boots (unless Klutz) |
| Move order contradicts candidate Speed | × 0.02 per observation |
| Verified original item consumed or removed | indicator: 1 if items match, else 0 |
| Damage taken outside the candidate's damage range | per-observation factor |

$$P(c \mid s, E) \;\propto\; n(c)\;\mathbb{1}[c \text{ satisfies hard evidence}]\;\prod_k L_k(c)$$

When no candidate explains an observation, the layer abstains instead of forcing the posterior
through a numerical floor (`supported_damage_v60.py`).

### 4.4 Speed evidence

`engine/speed_evidence.py` uses only same-priority attacking moves without weather, terrain,
boosts, Tailwind or speed-changing abilities involved. With $s_c$ the candidate's Speed after
items (Choice Scarf $\times 1.5$, Iron Ball / power items $\times 0.5$) and $s_o$ our exact Speed:

$$\text{consistent} \iff \begin{cases} s_c \ge s_o - 2 & \text{opponent moved first (no Trick Room)} \\ s_c \le s_o + 2 & \text{opponent moved second} \end{cases}$$

The ±2 slack keeps rounding boundaries from counting as proof.

### 4.5 Illusion and conditional histories

Zoroark's Illusion means a displayed species may be false. Facts about an appearance attach to
that appearance, not to the species name. A move outside the union of every Illusion form's
legal learnset (`data/illusion_legal_moves_gen9.json`) identifies the real species. Item, move
and PP histories are used only inside sampled hypotheses where no Illusion is assumed.

---

## 5. World sampling

A world is one concrete battle state (`engine/worlds.py`).

1. **Our side** from the private request: exact HP, stats, moves, PP, item, ability.
2. **Revealed opponents:** one set each, drawn from the posterior (§4).
3. **Unrevealed opponents:** species drawn without replacement, weighted by generator frequency,
   rejecting draws that duplicate a base species or exceed the type/weakness caps. Up to 100
   attempts per team.
4. **Stats** from level $L$, base stat $B$, IV $I$ (31), EV $E$ (85), nature $N \in \{0.9, 1, 1.1\}$:

$$\text{HP} = \left\lfloor \frac{(2B + I + \lfloor E/4 \rfloor) L}{100} \right\rfloor + L + 10,
\qquad
\text{Stat} = \left\lfloor \left( \left\lfloor \frac{(2B + I + \lfloor E/4 \rfloor) L}{100} \right\rfloor + 5 \right) N \right\rfloor$$

5. **Opponent HP** from the displayed percentage $p$: $\lceil p \cdot \text{maxHP} \rceil$.
6. **Field and volatiles** projected from public history: weather/terrain turns, screens,
   hazards, Substitute HP, Protosynthesis/Quark Drive stat, sleep/Encore counters, Choice lock.
7. `engine/convert.py` builds a `poke_engine.State`.

---

## 6. Search

### 6.1 Native MCTS per world

Each world is searched with `poke_engine.monte_carlo_tree_search` (MIT, Rust; the default uses an
unmodified build of upstream pull request #29, which adds Struggle when all PP is exhausted). Simultaneous
moves use **decoupled UCB1**: at each node, each player selects its own option

$$a^* = \arg\max_a \; \bar Q_a + \sqrt{\frac{2 \ln N}{n_a}}$$

with mean value $\bar Q_a$, option visits $n_a$ and node visits $N$. Damage rolls, accuracy,
crits and secondary effects are chance branches with exact probabilities; one branch is sampled
per visit. Leaves are scored with a heuristic evaluation relative to the root,

$$v = \sigma\big(0.0125\,(e(s) - e(s_0))\big),$$

and terminal states score 1 or 0. At 500 ms the engine visits ~336,000 positions per decision.

### 6.2 Aggregation across worlds

For world $w$, the visit share of our action $a$ is $\pi_w(a) = n_w(a) / \sum_{a'} n_w(a')$.
Engine options are projected onto legal Showdown commands (switch by species, move by id, Tera
by suffix):

$$S(a) = \frac{1}{W} \sum_{w=1}^{W} \pi_w(a), \qquad a^\star = \arg\max_a S(a)$$

A weighted-random alternative (sample among $S(a) \ge 0.9 \max S$) lost to argmax in paired tests.

### 6.3 Equal-compute time manager

`engine/time_manager.py`: budget $= \min(B,\; 200 \times \text{bank seconds})$ ms, split evenly
across worlds. Used for all benchmark comparisons ($B$ = 500 ms or 1000 ms).

### 6.4 Ladder time manager

`engine/ladder_time.py` and `engine/ladder_clock.py`, for real ladder games where the timer
bank allows several seconds per move:

- **Bank estimate:** last reported bank − previous decision time − 5 s network reserve, minus
  time elapsed since the report (60 s assumed before the first report).
- **Cap:** $\min(8000,\; 80 \times \text{bank seconds})$ ms, i.e. at most 8 s or 8% of the bank.
- **Safety reserve** inside the cap: $\min(750, \max(25, 0.10 \cdot \text{cap}))$ ms, shared with
  the client deadline across process boundaries.
- **Probe:** first search of $\min(\text{cap}/4,\ 2000)$ ms (250 ms for forced switches).
- **Extension:** if the top two shares differ by less than 0.15, search the same worlds again with
  the remaining time and merge phases weighted by their search time.

Agreement with a 10-second search on 2,000 fixed positions (§9.4):

| Time per decision | 500 ms | 2 s | 4 s | 8 s |
|---|---:|---:|---:|---:|
| Agreement with 10 s choice | 75.25% | 85.85% | 90.15% | 95.3% |

### 6.5 Fallback

`eval/policies.py` scores attacking moves by

$$\text{BP} \times \text{hits} \times \text{eff} \times \text{STAB} \times \frac{\text{Atk}}{2B_{\text{Def}} + 100} \times \text{acc},$$

with Tera-aware STAB (1.5, or 2.0 for Tera into a matching type). Without attacks it switches to
the healthiest bench Pokémon. It is also the `maxdamage` baseline.

---

## 7. Learning

### 7.1 Data

Replays are reconstructed with full information (§10). Each decision becomes one example from
the deciding player's view: public state plus that player's private request as input, the chosen
action as policy label, the game result as value label. Hidden opponent sets are stored in
separate audit files that the training loader never reads.

| Dataset | Battles | Decisions |
|---|---:|---:|
| `replays_20000_v2` | 20,000 | 1,244,661 |
| `replays_full_pool_v2` | 28,397 | 1,748,517 |

Splits are chronological (train / validation / test), deduplicated by battle id.

### 7.2 Features (`learn/features_v2.py`)

**State vector (256 floats).**
- Both sides: team size, Tera used, side conditions, per-Pokémon HP fraction, level, status,
  active flag, hashed species, active boosts; our remaining PP.
- Belief summary per opponent Pokémon (12 values): candidate count, normalized entropy
  $-\sum_c p_c \log p_c / \log |C|$, maximum probability, probability of item groups (Choice
  Scarf; Life Orb; Leftovers/Black Sludge; Assault Vest; Eviolite; Band/Specs; Heavy-Duty Boots),
  expected Speed, contradiction flag.
- Our active's stats × boost stage $\frac{2+\max(0,n)}{2+\max(0,-n)}$, both actives' HP, our item
  group, weather/terrain one-hot, Trick Room, hazards and screens per side, statuses, Tera state.

**Action vectors (64 floats, up to 20 legal actions).**
- All: move / switch / Tera flags, base power, priority, status flag, accuracy, hashed id.
- Moves: $\log_2(\text{eff})/4$, Tera-aware STAB, damage proxy
  $\log\!\big(1 + \text{BP}\cdot\text{hits}\cdot\text{STAB}\cdot\text{eff}\cdot\tfrac{\text{Atk}}{\text{Def}}\cdot\text{acc}\cdot(1-P_{\text{immune}})\big)/8$
  with move-specific power rules (Tera Blast, Weather Ball, Acrobatics, Low Kick, …) and
  posterior probability of an immunity ability; PP ratio, healing, drain, boosts, hazard, status,
  pivot and phazing flags, both Speeds.
- Switches: expected entry-hazard damage, worst incoming type effectiveness, best outgoing move
  effectiveness, Regenerator / Natural Cure flags.

### 7.3 Network

Action-conditioned policy/value MLP (`learn/model_v2.py`, width 128, two layers; expert variant
`learn/expert_model.py`, width 256, three layers):

$$c = f_{\text{ctx}}(x), \quad h_i = f_{\text{act}}(a_i), \quad
\ell_i = w^\top \tanh(c + h_i), \quad
\pi = \operatorname{softmax}(\ell \odot \text{mask}), \quad
v = \sigma(u^\top c)$$

Illegal actions receive logit $-10^9$.

### 7.4 Training

- **Supervised on replays** (`scripts/train_policy_stream.py`):
  $\mathcal{L} = \mathrm{CE}(\pi, y) + 0.25\,\mathrm{BCE}(v, z)$; Adam, lr $10^{-3}$, gradient-norm
  clip 5. Learning curves at 25 / 50 / 100% of the data. Held-out top-1 action accuracy: **46.8%**.
- **Self-play** (`scripts/selfplay_cycle.py`): policy targets are search visit shares $\hat\pi$,
  value targets the result $z$: $\mathcal{L} = -\sum_a \hat\pi(a)\log\pi(a) + 0.5\,\mathrm{BCE}(v, z)$.
- **Expert iteration** (prepared): ≥200,000 self-play positions labelled with the default engine's
  2-second visit shares as soft targets, training the width-256 network. Gate before any game:
  ≥60% agreement with the 10-second labels.

---

## 8. Search-assistance experiments

All were tested and rejected for now; results are in §12.

**8.1 Python learning search** (`search/uct.py`, `uct_batched.py`). Decoupled UCT in Python using
the engine only for transitions (`generate_instructions`) and the network for priors and values:

$$\text{score}(a) = \bar Q_a + 0.7\sqrt{\frac{\ln(N+2)}{n_a+1}} + \frac{P(a)}{n_a+1}$$

Leaf value $\tfrac12\big(v_1 + (1 - v_2)\big)$ from both players' views; depth ≤ 4; batched leaves
with virtual visits. It reached ~174 iterations per decision versus ~336,000 native visits.

**8.2 Root blending** (`learn/native_assistance.py`):
$S'(a) = (1-\mu)\,S(a) + \mu\,\pi_\theta(a)$.

**8.3 Best response to a predicted opponent.** For a payoff table $M[a, b]$ (our action × theirs)
and an opponent prediction

$$P(b) = \lambda\,\pi_\theta^{\text{opp}}(b) + (1-\lambda)\,\mathcal{U}(\text{their top replies}),
\qquad a^\star = \arg\max_a \sum_b P(b)\, M[a, b].$$

- *Expectiminimax tables* (`engine/expectimax.py`): poke-engine's expectiminimax uses alpha-beta
  pruning, so pruned cells come back undefined (NaN) and most rows were incomplete.
- *Complete tables* (`engine/full_payoff.py`, `learn/full_response.py`): no pruning; for the top
  4 × top 4 action pairs, each cell samples one probability-weighted chance outcome (an unbiased
  sample of the transition) and runs an equal-budget continuation MCTS from it.

**8.4 Action-likelihood belief weighting** (`learn/action_beliefs.py`). Importance resampling of
worlds by how well they explain the opponent's observed actions $o_t$:

$$\log \lambda_i = \sum_t \log \pi_\theta(o_t \mid \text{opponent view in } w_i), \qquad
\omega_i = \frac{\max\big(10^{-3},\, e^{\log\lambda_i - \max_j \log\lambda_j}\big)}{\sum_j(\cdot)}$$

---

## 9. Evaluation methodology

### 9.1 Paired games

`scripts/simulator.cjs` runs Showdown's simulator locally. A **pair** fixes both teams and the
battle RNG seed and is played twice with sides swapped, cancelling most team and luck variance.
The pair, not the game, is the independent unit.

### 9.2 Confidence intervals (`eval/statistics.py`)

- **Paired bootstrap:** per-pair scores in $\{0, \tfrac14, \tfrac12, \tfrac34, 1\}$, 5,000
  resamples, 2.5th–97.5th percentile of the mean.
- **Wilson interval** for unpaired proportions.

### 9.3 Sequential test (`eval/assistance_protocol.py`)

SPRT on paired scores $x_k \in [0, 1]$ with $H_0: p = 0.50$, $H_1: p = 0.55$, $\alpha = \beta = 0.05$,
maximum 800 games:

$$\Lambda_n = \sum_{k=1}^{n} \Big[ x_k \log\frac{p_1}{p_0} + (1 - x_k)\log\frac{1-p_1}{1-p_0} \Big]$$

Stop for $H_1$ when $\Lambda_n \ge \log(1/\alpha)$ and for $H_0$ when $\Lambda_n \le \log\beta$.
These Ville-type bounds keep the error rates valid under continuous monitoring with fractional
(tied or correlated) pair scores. Clear winners and losers stop early.

### 9.4 Position test (`eval/position_corpus.py`)

2,000 fixed positions (1,000 self-play, 1,000 held-out replays), each labelled with the default
engine's choice after a 10-second search. Candidates are scored by agreement at the normal budget
(Wilson CI). A candidate must agree more often than the default before any game is played.

### 9.5 Equal compute against Foul Play

Foul Play runs as an unmodified external program on a local server. `eval/compute.py` parses its
own log lines (`Sampling K battles at T ms each`) and requires $K \times T$ to equal cynthia_bot's
budget for every decision; both bots use one worker and one thread. The benchmark scripts expect a
Foul Play checkout with its own virtual environment at `~/Desktop/foul-play-bridge` (set `FP` in
`scripts/benchmark_foulplay.py` to change it).

### 9.6 Promotion rule

A change becomes the default only with paired seeds, swapped sides, equal compute, zero crashes
of its own, and either an SPRT pass or ≥400 games with paired CI lower bound > 50%.

---

## 10. Data pipeline and datasets

1. **Collect** (`data/collect.py`): snapshot the top-200 Gen 9 Random Battle ladder, list each
   player's public replays and download them, ≥250 ms between requests, resumable.
2. **Reconstruct** (`scripts/reconstruct_all.py`): replay each replay's `inputlog` (seeds and
   every choice) in Showdown's simulator at the exact recorded commit (cached per-commit builds).
   A battle is kept only if the regenerated log matches the stored log exactly. This yields both
   full teams and every decision with ground-truth hidden information.
3. **Validate the tracker** against simulator truth at every decision (§3).
4. **Build datasets** (`scripts/build_dataset.py`) and train (§7).

Replays, reconstructions, datasets and models live under `runs/` and are not part of this
repository; the scripts regenerate them.

---

## 11. Mechanics audit

poke-engine's damage was compared with Showdown's on 10,000 sampled positions: 4,627 exact.
Breakdown of the 5,373 mismatches:

| Category | Count | Finding |
|---|---:|---|
| Rounding | 2,908 | Numeric staging differences on identical inputs |
| Item | 1,236 | Correct item ids; interaction residuals |
| Ability | 383 | Correct ids; effect/numeric residuals |
| Audit/reference issues | 495 | Measurement artefacts |
| Unresolved | 274 | |
| Tera | 32 | Correct flags/types; mechanic residuals |
| Volatile | 26 | Effect/rounding residuals |
| Field | 19 | |
| Stat conversion | 0 | |

Most residuals are inside the engine and are shared with every bot that uses it. Conversion
bugs found by the audit were fixed: Slow Start / Flash Fire lifecycles, and `Snowscape`
previously converting to no weather (8 of 14 affected positions changed a chosen action).

---

## 12. Results

All game results: 400 paired games unless noted, paired 95% CI.

**Progress against Foul Play (equal compute):**

| Version | Score | 95% CI |
|---|---:|---:|
| First floor, 100 ms | 37.75% | 33.25–42.50% |
| Floor, 10 ms | 43.50% | 39.50–47.75% |
| + Bayes evidence, 500 ms | 42.25% | 37.75–47.00% |
| + Choice lock, 500 ms | 44.00% | 39.25–48.75% |
| + identity / PP history, 500 ms | 47.00% | 42.50–51.50% |
| + conditional evidence, 500 ms | 47.75% | 43.25–52.25% |
| + ability fixes, 500 ms | 52.50% | 48.25–57.00% |
| + Snow fix (default), 500 ms | **51.25%** | 46.75–55.75% |
| default, 1000 ms | **50.25%** | 45.50–54.75% |

Different versions used different seeds, so neighbouring rows are not controlled comparisons.

**Internal comparisons:**

| Comparison | Score | 95% CI |
|---|---:|---:|
| 1 world vs 2 worlds, 10 ms | 57.50% | 53.00–62.00% |
| Choice lock + Bayes vs original floor | 55.75% | 51.50–60.00% |
| identity / PP history vs original floor | 57.00% | 52.50–61.50% |

**Learned and assistance components vs the default:**

| Candidate | Position agreement | Games |
|---|---:|---|
| Default at 500 ms | 75.25% (73.3–77.1%) | — |
| Network alone | 41.2% | rejected at position test |
| Root blend μ = 0.05 | 75.6% | 51.25%, 800 games, 48.75–53.88%, SPRT inconclusive |
| Root blend μ = 0.10 | 75.65% | 50.75%, 800 games, 48.00–53.50%, SPRT inconclusive |
| Root blend μ = 0.20 | 74.25% | rejected at position test |
| Predicted response (pruned tables), λ ∈ {0, 0.25, 0.5} | ~56% | rejected at position test |
| Action-likelihood weighting | — | 44.50% (40.50–48.25%) |
| Python learning search | — | 10.50% (7.75–13.50%) |

**Infrastructure:** 371 automated tests; tracker parity on 31,653 battles; 4,627/10,000 exact
damage positions.

---

## 13. Repository structure

```
cynthia/
  battle/   tracker.py (protocol → state), actions.py (legal actions), *_vN.py tracker layers
  beliefs/  model.py (priors, posterior, team sampling), evidence.py (original-set evidence)
  engine/   floor.py (multi-world MCTS), worlds.py, convert.py, time_manager.py,
            ladder_time.py / ladder_clock.py, mechanics.py, speed / hazard / item evidence,
            expectimax.py, full_payoff.py, *_vN.py (versioned layers, see §2)
  learn/    features*.py, model*.py, expert_model.py, inference.py,
            native_assistance.py, full_response.py, action_beliefs.py
  search/   uct.py, uct_batched.py, view.py (per-player views of a world)
  eval/     statistics.py, assistance_protocol.py (SPRT), position_corpus.py,
            compute.py, policies.py, simulator.py, gates
  client/   main.py (websocket client: ladder / accept / challenge), worker.py, *_main_vN.py
  data/     collect.py (replay collection)
scripts/    set generation, reconstruction, audits, training, evaluation, benchmarks
tests/      pytest suite
data/       small generated data (provenance, Illusion learnsets)
docs/       PLAN.md (original design plan)
```

Files named `*_vN.py` are versioned experiments: each trial runs against pinned source hashes,
so any recorded result can be reproduced from the exact code that produced it.

---

## 14. Running

**Requirements:** macOS or Linux, Python 3.12, Node.js 18+, git, and the Rust toolchain (used once
by pip to compile poke-engine; the project itself contains no Rust). No Docker.

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install websockets requests numpy torch pytest
.venv/bin/python3 -m pip install poke-engine --config-settings="build-args=--features poke-engine/terastallization --no-default-features"
# Native engine used by the default policy: poke-engine with upstream PR #29 (Struggle when all PP is exhausted)
.venv/bin/python3 -m pip install --no-deps --target runs/engine/versions/struggle_pr29 \
  --config-settings="build-args=--features poke-engine/terastallization --no-default-features" \
  "git+https://github.com/owlsowo/poke-engine@a3441bc080cf734a33b64986fed3f41e92d72037#subdirectory=poke-engine-py"
git clone --depth 1 https://github.com/smogon/pokemon-showdown.git vendor/pokemon-showdown
(cd vendor/pokemon-showdown && npm install && node build)
node scripts/generate_sets.cjs 1000000 runs/sets/counts.json
node scripts/enrich_sets.cjs
.venv/bin/python3 -m pytest -q
```

**Local battle** (loopback-only server):

```sh
node vendor/pokemon-showdown/pokemon-showdown start --skip-build --no-security
PYTHONPATH=runs/engine/versions/struggle_pr29:. .venv/bin/python3 -m cynthia.client.main \
  --mode accept --username cynthia_local --games 20 --policy floor --search-ms 500 --worlds 4
```

`--policy floor` selects the default engine (§2).

**Public ladder:** set `CYNTHIA_PS_USERNAME` and `CYNTHIA_PS_PASSWORD` for a dedicated bot
account in the environment, then run `scripts/run_public_ladder.py`, or the client with
`--mode ladder --time-control ladder --uri wss://sim3.psim.us/showdown/websocket`. Ladder timing
is enabled only after a local 50-game check on the real Showdown timer passes with zero timer
losses, client timeouts and budget overruns. Credentials are never written to files or logs.
Never expose a `--no-security` server beyond loopback.

**Replay data:** the data scripts read replays from `~/Downloads/data/replays/` by default; edit
the `SOURCE` paths in `scripts/` to use another location.

---

## 15. Limitations

- Equal to Foul Play at equal compute, not yet better; the ≥55% target is unmet.
- The learned network (46.8% top-1, 41.2% position agreement) is too weak to improve search yet.
- Damage residuals inside the engine (§11) are shared with every poke-engine bot.
- Opponent HP is a percentage, so worlds carry HP rounding uncertainty.
- Public ladder evaluation is in progress; rating figures will be added when stable.

---

## 16. Credits and license

- **[poke-engine](https://github.com/pmariglia/poke-engine)** (MIT): battle mechanics, damage
  calculation and MCTS, used as a pip dependency.
- **[Pokémon Showdown](https://github.com/smogon/pokemon-showdown)** (MIT): simulator, team
  generator and game data.
- **[Foul Play](https://github.com/pmariglia/foul-play)** (GPL-3.0): used only as an unmodified
  external opponent for benchmarking. No Foul Play code is included, imported, copied or
  translated.
- `typing_extensions` (PSF-2.0): transitive dependency.

Dependency notices: [`CREDITS.md`](CREDITS.md). License for this repository: see [`LICENSE`](LICENSE).

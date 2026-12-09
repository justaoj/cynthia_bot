# How cynthia_bot works, in plain language

You do not need a computer science background for this page. Each idea links to the place in
[technical.md](technical.md) where the math and code are described.

## The game it plays

In Gen 9 Random Battle both players get six random Pokémon with sets (moves, item, ability,
Tera type) chosen by Showdown's team generator. You see your own team in full. You see the
opponent's Pokémon only when they come out, and their moves and items only when they use or
reveal them.

That hidden information is what makes the format hard for a program. A chess engine knows exactly
where every piece is. A Random Battle bot has to play well while unsure what it is facing.

## What happens each turn

### 1. Keep an exact record of the battle

Showdown sends a stream of short text lines ("Garchomp used Earthquake", "the opposing Toxapex lost
32% of its health"). The **tracker** turns these into a full picture of the battle: HP, status,
stat boosts, weather, hazards, what each opposing Pokémon has revealed, and so on. For its own
team the bot gets exact numbers from Showdown.
→ [technical.md §3](technical.md#3-battle-state-tracking)

### 2. Estimate what the opponent might have

Before the game, the bot ran Showdown's own team generator one million times and counted how
often each set appears for each Pokémon. That gives a starting probability for every possible set.
During the battle, evidence narrows it down:

- If an opposing Pokémon took Stealth Rock damage, it is probably not holding Heavy-Duty Boots.
- If it moved before the bot's Pokémon, it must be at least that fast, which can rule out sets
  without a Choice Scarf.
- If it used a move, every set without that move is ruled out.

The result is a **belief**: a list of the sets the opposing Pokémon could have, each with a
probability.
→ [technical.md §4](technical.md#4-opponent-beliefs-probability-model)

### 3. Imagine a few complete versions of the opponent's team

The bot cannot search every possibility at once, so it draws a few complete guesses of the
opponent's team from the beliefs, including the Pokémon it has not seen yet. Each guess is called a
**world**. By default it uses four.
→ [technical.md §5](technical.md#5-world-sampling)

### 4. Look ahead in each world

For each world the bot runs a **Monte Carlo tree search**. It plays out a large number of short
possible futures – "if I use Earthquake and they switch to Corviknight, then…" – including the
dice rolls: damage ranges, critical hits, misses, secondary effects. Moves that keep leading to
good positions get explored more, and bad ones get dropped. In two seconds it looks at about a
million positions per move.

Both players choose at the same time in Pokémon, so the search also has to consider what the
opponent is likely to pick, not just reply to a fixed move.

The search itself comes from **poke-engine**, an open-source battle engine written in Rust. This
project decides what to feed it (the worlds) and what to do with its answers.
→ [technical.md §6](technical.md#6-search)

### 5. Vote

Each world's search ends with a share of attention for every legal move. The bot averages these
shares across the worlds and plays the move with the highest average. It sends the move
immediately; there is no artificial delay.

### How long it thinks

On the ladder it first searches for about 2 seconds. If one move is clearly ahead, it plays it.
If the top two moves are close, it keeps searching up to about 7 seconds. It also watches
Showdown's battle timer and thinks less when time is short.
→ [technical.md §6.4](technical.md#64-ladder-time-manager)

## How changes are tested

A new idea only replaces the current engine if it wins in a fair test:

- **Paired games.** Both versions play the same two teams with the same random seed, then swap
  sides and play again. This cancels out most of the luck of the team draw and the dice.
- **Equal thinking time.** Both sides get the same time per move.
- **Statistics.** The result has to be better than 50% with 95% confidence, either after 400 games
  or through a sequential test (SPRT) that stops early once the answer is clear.
- **Position test.** Before any games, a candidate is checked on 2,000 fixed positions against the
  move the current engine picks after thinking for 10 seconds.

The main comparison is [Foul Play](https://github.com/pmariglia/foul-play), a strong open-source
Random Battle bot built on the same engine. It runs unmodified as a separate program; none of its
code is used here. At equal thinking time the two are even.
→ [technical.md §9](technical.md#9-evaluation-methodology), [results.md](results.md)

## Learning from replays

The project also downloads public replays from the top 200 ladder players, rebuilds each game
exactly in Showdown's simulator, and turns every decision into a training example (about 1.75
million). A small neural network learns from these to predict moves and game outcomes.

So far the network is not good enough to make the search better, so the default engine does not
use it. It is kept because a stronger version could guide the search toward moves strong players
choose.
→ [technical.md §7](technical.md#7-learning)

## What the numbers mean

- **Win rate.** Share of games won. Draws count as half.
- **95% confidence interval.** The range the true win rate very likely lies in. "73% (63.6–80.7%)"
  means 73% was measured and anything in that range is consistent with the data.
- **Rating (Elo).** Showdown's ladder score. Everyone starts at 1000. Beating higher-rated players
  gains more points. A rating settles where a player wins about half their games.

## Known weaknesses

From the replays of its ladder losses:

- It sometimes leaves a badly hurt but dangerous Pokémon alive, because it expects the opponent to
  switch it out.
- It can repeat a healing move or keep switching while the opponent slowly gets ahead.
- It sometimes joins a stat-boosting race it cannot win.

These come from how it predicts the opponent and how it scores positions, not from bugs in the
damage or type calculations; those were checked against Showdown.

## Glossary

| Term | Meaning |
|---|---|
| Belief | The bot's probability estimate of an opposing Pokémon's hidden set |
| World | One complete guess of the opponent's team used for searching |
| MCTS (Monte Carlo tree search) | A search that plays out many possible futures and focuses on the promising ones |
| Visit share | How much of the search went into a move; used as its score |
| Paired games | Two games with the same teams and seed, sides swapped |
| SPRT | A statistical test that stops as soon as the result is clear |
| Floor | Internal name for the default engine |
| Tracker | The part that turns Showdown's messages into a battle state |

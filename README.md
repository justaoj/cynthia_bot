# cynthia_bot

A bot that plays Pokémon Showdown's **Gen 9 Random Battle** format by itself. It is written in
Python and uses the open-source [poke-engine](https://github.com/pmariglia/poke-engine) for its move
search.

In its first 100 games on the public ladder it went **73–27** and climbed from a rating of
**1000 to 2009**.

## Results

| Test | Result |
|---|---|
| Public ladder, 100 rated games | 73 wins, 27 losses (73%, 95% CI 63.6–80.7%), rating 1000 → 2009 |
| vs [Foul Play](https://github.com/pmariglia/foul-play), 0.5 s per move, 400 paired games | 51.25% (95% CI 46.75–55.75%) |
| vs Foul Play, 1 s per move, 400 paired games | 50.25% (95% CI 45.50–54.75%) |

Foul Play is a strong open-source Random Battle bot. At the same thinking time the two are even.
Full tables, including every version along the way: [docs/results.md](docs/results.md).

## How it picks a move

Random Battle is hard for a program because you cannot see the opponent's moves, items or
unrevealed Pokémon. Each turn the bot:

1. **Tracks the battle** from Showdown's messages: HP, status, boosts, field, and everything the
   opponent has revealed.
2. **Estimates the opponent's hidden sets.** It knows how often each set appears (from running
   Showdown's team generator a million times) and narrows that down with evidence, such as who
   moved first or whether a Pokémon took Stealth Rock damage.
3. **Draws four complete guesses** of the opponent's team from those estimates.
4. **Searches each guess** with Monte Carlo tree search, playing out about a million possible
   futures per move, including damage rolls, crits and misses.
5. **Votes** across the four searches and sends the best move straight away.

On the ladder it thinks about 2 seconds when one move is clearly best and up to about 7 seconds
when it is close.

What changed in December 2026 (clean-up, new test tools, candidate results; the live bot is
unchanged): [docs/CHANGES_2026-12.md](docs/CHANGES_2026-12.md).

Plain-language walkthrough: [docs/how-it-works.md](docs/how-it-works.md).
Math, algorithms and design details: [docs/technical.md](docs/technical.md).

```
Showdown ──► tracker ──► beliefs ──► 4 sampled worlds ──► MCTS in each ──► vote ──► move
```

## What is in this repository

| Folder | What it holds |
|---|---|
| [`cynthia/`](cynthia/) | The bot itself. Start with [cynthia/README.md](cynthia/README.md) for a map. |
| [`scripts/`](scripts/) | Command-line tools: set generation, replay rebuilding, training, benchmarks, ladder runner. See [scripts/README.md](scripts/README.md). |
| [`tests/`](tests/) | Automated tests (`pytest`). |
| [`data/`](data/) | Small generated data files and their provenance. |
| [`docs/`](docs/) | Guides and the full technical reference. |
| [`engine/`](engine/) | Optional patches to poke-engine for testing candidates (not used by the live bot). |

Many files end in `_vNN` (for example `snow_main_v134.py`). Each number is one tested experiment.
They are kept so every recorded result can be rerun from the exact code that produced it. You only
need the newest ones to use the bot; the maps above say which.

## Try it

Step-by-step instructions for local games and for the ladder:
[docs/setup.md](docs/setup.md).

Short version, once installed:

```sh
node vendor/pokemon-showdown/pokemon-showdown start --skip-build --no-security
PYTHONPATH=runs/engine/versions/struggle_pr29:. .venv/bin/python3 -m cynthia.client.main \
  --mode accept --username cynthia_local --games 20 --policy floor --search-ms 500 --worlds 4
```

Then open <http://localhost:8000> and challenge `cynthia_local` to a Gen 9 Random Battle.

## Known limitations

- At equal thinking time it is even with Foul Play, not better.
- In lost ladder games it sometimes leaves a weakened but dangerous Pokémon alive, repeats healing
  or switching while falling behind, or joins a boosting race it cannot win. These come from its
  opponent prediction and position scoring; the damage and type calculations were checked against
  Showdown.
- The neural network trained on top-player replays is not yet strong enough to help the search,
  so the default engine does not use it.
- If the connection to the server drops, the ladder client stops. Run the same command again and it
  continues from the last finished game. (Server messages between games no longer stop it: it waits
  and searches again.)

## Contributing

Bug reports and pull requests are welcome: [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and license

- [poke-engine](https://github.com/pmariglia/poke-engine) (MIT): battle mechanics, damage
  calculation and the tree search, installed with pip.
- [Pokémon Showdown](https://github.com/smogon/pokemon-showdown) (MIT): simulator, team
  generator and game data.
- [Foul Play](https://github.com/pmariglia/foul-play) (GPL-3.0): used only as an unmodified
  external opponent for benchmarking. No Foul Play code is included, imported, copied or
  translated. Both bots follow the same general approach of searching sampled guesses of the
  opponent's team with poke-engine.

Full dependency list: [CREDITS.md](CREDITS.md). This repository is MIT-licensed: [LICENSE](LICENSE).

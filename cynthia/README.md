# `cynthia/` – the bot

| Folder | Role | Start with |
|---|---|---|
| `client/` | Connects to Showdown, receives messages, sends moves | `main.py` (entry point), `ladder_main.py` (ladder timing), `snow_main_v134.py` (current client) |
| `battle/` | Turns Showdown messages into a battle state; lists legal moves | `tracker.py`, `actions.py` |
| `beliefs/` | Probabilities of the opponent's hidden sets | `model.py`, `evidence.py` |
| `engine/` | The default decision engine: worlds, search, time management | `floor.py`, `worlds.py`, `convert.py`, `ladder_time.py` |
| `learn/` | Features, neural network, training helpers (not used by the default) | `features_v2.py`, `model_v2.py` |
| `search/` | An experimental Python search (rejected; kept for reference) | `uct.py` |
| `eval/` | Statistics, paired-game runner, promotion gates | `statistics.py`, `gate.py`, `position_corpus.py` |
| `data/` | Downloads public replays | `collect.py` |
| `diagnostics/` | One-off analysis helpers | – |

## Following one move through the code

1. `client/main.py` parses the command line and builds the client. In ladder mode it hands over to
   `client/ladder_main.py`, which adds the timer-aware time manager.
2. The client feeds every Showdown message to `battle/tracker.py`.
3. When Showdown asks for a move, the client calls the policy. `--policy floor` is the default
   engine, `SnowAbilityDamageFloor` in `engine/snow_state_v130.py`.
4. That class is the top of a chain of small subclasses that ends at `engine/floor.py`. Each layer
   adds one piece of handling (weather, abilities, item history, Illusion, …). The full chain is
   the table in [docs/technical.md §2](../docs/technical.md#2-architecture-of-the-default-engine).
   To read the whole engine top to bottom, open `engine/default_engine.py`: `DefaultEngine` runs
   the same steps in the same order as one class. `tests/test_default_engine.py` checks that both
   send byte-identical states to the search and return the same move.
5. `engine/floor.py` draws worlds from `beliefs/` (`engine/worlds.py`), converts each into a
   poke-engine state (`engine/convert.py`), runs the native search, averages the results and
   returns a move.

## About the version numbers

A file like `engine/ability_effects_v108.py` is experiment 108's version of a layer. New layers
subclass older ones instead of editing them, so every past result can be rerun from unchanged
code. Superseded versions stay because newer layers import them or because tests pin them. Which
version the default uses is listed in the chain table in
[docs/technical.md §2](../docs/technical.md#2-architecture-of-the-default-engine).

The live ladder still runs the chain class, not `DefaultEngine`. The ladder's safety gates store
SHA-256 hashes of the source files they approved (one gate, `eval/gate.py`). Changing or moving a
gated file turns ladder mode off until the gate evidence is regenerated, so the switch is a
separate, deliberate step.

Later decision-neutral fixes use hash-bound identity extensions; the original proof is retained.
An extension cannot certify a play-changing source edit. Each worktree has its own `runs/`
directory unless a particular input path was explicitly linked to existing evidence.

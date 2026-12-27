# Setup and running

This page assumes you have never set up a Python project before. If you have, skip to the command
blocks.

## What you need

- A Mac or a Linux computer. Windows works through WSL but is untested.
- **Python 3.12** – the language the bot is written in.
- **Node.js 18 or newer** – runs Pokémon Showdown's own battle simulator locally.
- **git** – downloads code.
- **The Rust toolchain** – only so that pip can compile poke-engine once. You never write or edit
  Rust. Install it from <https://rustup.rs>.

No Docker and no GPU are needed. The bot uses one CPU core by default.

## 1. Download and install

Open a terminal in the folder where you cloned this repository and run:

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
.venv/bin/python3 -m pip install poke-engine --config-settings="build-args=--features poke-engine/terastallization --no-default-features"
```

The default engine uses a version of poke-engine that includes one extra fix (Struggle when every
move is out of PP, upstream pull request #29). Install it into its own folder:

```sh
.venv/bin/python3 -m pip install --no-deps --target runs/engine/versions/struggle_pr29 \
  --config-settings="build-args=--features poke-engine/terastallization --no-default-features" \
  "git+https://github.com/owlsowo/poke-engine@a3441bc080cf734a33b64986fed3f41e92d72037#subdirectory=poke-engine-py"
```

Check the Python side before going further (a few seconds; the other tests need the data generated
below):

```sh
scripts/quick_check.sh
```

Download Pokémon Showdown and build it:

```sh
git clone --depth 1 https://github.com/smogon/pokemon-showdown.git vendor/pokemon-showdown
(cd vendor/pokemon-showdown && npm install && node build)
```

Generate the opponent-set statistics (this runs the official team generator a million times and
takes a few minutes):

```sh
node scripts/generate_sets.cjs 1000000 runs/sets/counts.json
node scripts/enrich_sets.cjs
```

Export the move and species tables that the bot reads from Showdown (a few seconds):

```sh
node scripts/export_dex.cjs
node scripts/export_engine_dex.cjs
node scripts/export_features_v2.cjs
```

Check that everything works:

```sh
.venv/bin/python3 -m pytest -q
```

## 2. Watch it play on your own computer

Start a private Showdown server that only your computer can reach:

```sh
node vendor/pokemon-showdown/pokemon-showdown start --skip-build --no-security
```

In a second terminal, start the bot. It waits for challenges:

```sh
PYTHONPATH=runs/engine/versions/struggle_pr29:. .venv/bin/python3 -m cynthia.client.main \
  --mode accept --username cynthia_local --games 20 --policy floor --search-ms 500 --worlds 4
```

Open <http://localhost:8000> in a browser, pick any name, and challenge `cynthia_local` to a
Gen 9 Random Battle.

- `--policy floor` is the default engine.
- `--search-ms 500` is the thinking time per move in milliseconds.
- `--worlds 4` is how many guesses of the opponent's team it considers each move.

Never run a `--no-security` server where other computers can reach it.

## 3. Play on the public ladder

Use a separate Showdown account made for the bot, not your own. Put its name and password in
environment variables for the current terminal only:

```sh
read "CYNTHIA_PS_USERNAME?Bot account name: "
read -s "CYNTHIA_PS_PASSWORD?Password: "; echo
export CYNTHIA_PS_USERNAME CYNTHIA_PS_PASSWORD
.venv/bin/python3 -m scripts.run_public_ladder --output runs/ladder/my_run
```

(The `read` lines above are zsh, the default shell on macOS. In bash use `read -p "..." VAR` and
`read -s -p "..." VAR`.)

The password stays in memory; the bot never writes it to a file or log. The runner plays 100
games, can be stopped and restarted, and continues from where it stopped as long as the code under
`cynthia/` has not changed. Results go to `runs/ladder/my_run/report.json`.

Ladder timing only switches on after a local 50-game check against the real Showdown timer passes
with zero timer losses, timeouts and budget overruns (`cynthia/eval/gate.py`).

## 4. Training data (optional)

The learning experiments use replays from the top of the ladder. The data scripts read them from
`~/Downloads/data/replays/` by default; change the `SOURCE` paths in `scripts/` to use another
folder. See [technical.md §10](technical.md#10-data-pipeline-and-datasets) for the full pipeline.
Replays, datasets and trained models are stored under `runs/` and are not part of this repository.

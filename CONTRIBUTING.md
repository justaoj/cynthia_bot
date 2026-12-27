# Contributing

Bug reports, questions and pull requests are welcome.

## Before you start

Set the project up with [docs/setup.md](docs/setup.md). [cynthia/README.md](cynthia/README.md) follows
one move through the code and is the best place to start reading.

## Reporting a bug

Please include the command you ran, what you expected, what happened, and the replay link or the
turn number if it was a bad move. Never post passwords or login tokens.

## Changing the code

- Keep each pull request to one change, and add a test for it.
- Run `python3 -m pytest -q` first. Tests listed in `tests/ci_tests.txt` need only pip packages and
  also run on GitHub.
- **Files that decide a move are pinned.** [docs/layout.md](docs/layout.md) marks them "plays".
  Changing one turns ladder mode off until the gate file is written again (`scripts/make_gate.py`).
- A change to how the bot plays needs evidence from paired games, not only from a few good-looking
  positions. [docs/HARNESS_V2.md](docs/HARNESS_V2.md) describes the test tools.
- Do not copy code from Foul Play or other GPL projects. This repository is MIT-licensed.

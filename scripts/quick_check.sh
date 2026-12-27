#!/bin/sh
# Run the tests that need only pip packages: no Showdown build and no generated data.
# This is the same list that GitHub Actions runs.
set -eu
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-.venv/bin/python3}"
exec "$PYTHON" -m pytest -q $(grep -vE '^[[:space:]]*(#|$)' tests/ci_tests.txt) "$@"

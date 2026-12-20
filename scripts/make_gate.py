"""Write runs/gates/default.json, the one gate checked by cynthia/eval/gate.py.

Two ways to run it, both from the project root on the Mac:

  python3 scripts/make_gate.py --from-base pre-simplify
      First manifest after the clean-up. Proves the playing code did not change:
        1. the old gate chain (tracker gate + ladder timer gate) passes on the base commit;
        2. every file the bot imports to choose a move is byte-identical to the base commit,
           except lines that only switch the gate import to cynthia.eval.gate;
        3. no playing file imports anything the base version did not import.

  python3 scripts/make_gate.py --approve "what changed and which results justify it"
      Re-pin the hashes after a deliberate change to the playing code. Use only after the change
      has passed the evaluation protocol (regression positions, 2000 ms paired screen, 400 games
      vs Foul Play) and JJ has approved it. The reason is stored in the manifest.

  python3 scripts/make_gate.py --check
      Print whether the gate passes now, and why not.
"""
import argparse
import ast
import datetime
import difflib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cynthia.eval.gate import MANIFEST, digest, status  # noqa: E402

ENTRY_POINTS = ['cynthia/client/main.py', 'cynthia/client/ladder_main.py']
DATA = ['data/dex_engine.json', 'data/dex_gen9.json', 'data/illusion_legal_moves_gen9.json', 'data/sets_gen9.json']
NEW_FILES = {'cynthia/eval/gate.py'}
OLD_GATE_FILES = {'cynthia/eval/snow_gate_v133.py', 'cynthia/client/ladder_gate.py', 'cynthia/eval/infrastructure_gate.py',
                  'cynthia/eval/ability_gate_v106.py', 'cynthia/eval/supported_input_gate_v63.py',
                  'cynthia/eval/conditional_recovery_gate_v53.py', 'cynthia/eval/known_clocks_gate_v49.py',
                  'cynthia/eval/cached_pp_gate_v41.py', 'cynthia/eval/borrowed_tracker_gate_v32.py'}
OLD_GATE_CHECK = ("from cynthia.eval.snow_gate_v133 import tracker_gate_passes\n"
                  "from cynthia.client.ladder_gate import approved\n"
                  "import json;print(json.dumps({'tracker':tracker_gate_passes(),'ladder_timer':approved()}))\n")


def module_file(root, dotted):
    """Path (relative to root) of a cynthia module, or None."""
    base = Path(*dotted.split('.'))
    for candidate in (base.with_suffix('.py'), base / '__init__.py'):
        if (root / candidate).is_file():
            return candidate.as_posix()
    return None


def imported_files(root, relative):
    """Every cynthia file one source file imports, including imports inside functions."""
    found = set()
    tree = ast.parse((root / relative).read_text())
    package = Path(relative).with_suffix('').parts
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ''
            if node.level:
                base = '.'.join(list(package[:len(package) - node.level]) + ([node.module] if node.module else []))
            names = [base] + [f'{base}.{alias.name}' for alias in node.names]
        for name in names:
            parts = name.split('.')
            if parts[0] != 'cynthia':
                continue
            for end in range(len(parts), 0, -1):
                path = module_file(root, '.'.join(parts[:end]))
                if path:
                    found.add(path)
    return found


def playing_files(root):
    """Import closure of the entry points: the files that decide moves."""
    seen, stack = set(), list(ENTRY_POINTS)
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(imported_files(root, current))
    return seen


def git(*args, binary=False):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True)
    return result.stdout if binary else result.stdout.decode()


def only_gate_lines_changed(old_text, new_text):
    changed = [line[2:] for line in difflib.ndiff(old_text.splitlines(), new_text.splitlines()) if line[:2] in ('- ', '+ ')]
    return bool(changed) and all('gate' in line and 'import' in line for line in changed)


def check_against_base(base, skip_old_gates=False):
    commit = git('rev-parse', f'{base}^{{commit}}').strip()
    problems = []
    with tempfile.TemporaryDirectory() as temporary:
        old_root = Path(temporary) / 'base'
        old_root.mkdir()
        archive = subprocess.run(['git', 'archive', commit], cwd=ROOT, capture_output=True, check=True).stdout
        subprocess.run(['tar', '-x', '-C', str(old_root)], input=archive, check=True)
        # Generated, git-ignored inputs the old gates hash: use the real ones.
        for name in ['runs', 'vendor']:
            if (ROOT / name).exists() and not (old_root / name).exists():
                os.symlink(ROOT / name, old_root / name)
        for path in (ROOT / 'data').iterdir():
            target = old_root / 'data' / path.name
            if not target.exists():
                os.symlink(path, target)
        if skip_old_gates:
            evidence = {'tracker': False, 'ladder_timer': False}
            problems.append('old gates were NOT checked (--skip-old-gates): manifest will not allow play')
        else:
            run = subprocess.run([sys.executable, '-c', OLD_GATE_CHECK], cwd=old_root, capture_output=True, text=True,
                                 env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': str(old_root)})
            if run.returncode:
                raise SystemExit('Old gate check crashed on the base commit:\n' + run.stderr)
            evidence = json.loads(run.stdout.strip().splitlines()[-1])
            for name, passed in evidence.items():
                if passed is not True:
                    problems.append(f'old {name} gate does not pass on {base}')
        old_playing, new_playing = playing_files(old_root), playing_files(ROOT)
        extra = new_playing - old_playing - NEW_FILES
        if extra:
            problems.append('playing code now imports files it did not import before: ' + ', '.join(sorted(extra)))
        rewired = []
        for name in sorted(new_playing - NEW_FILES):
            old_file = old_root / name
            if not old_file.is_file():
                problems.append(f'{name} does not exist on {base}')
                continue
            old_bytes, new_bytes = old_file.read_bytes(), (ROOT / name).read_bytes()
            if old_bytes == new_bytes:
                continue
            if only_gate_lines_changed(old_bytes.decode(), new_bytes.decode()):
                rewired.append(name)
            else:
                problems.append(f'{name} differs from {base} beyond the gate import')
        removed = sorted(old_playing - new_playing)
        unexpected = [name for name in removed if name not in OLD_GATE_FILES]
        if unexpected:
            problems.append('playing files dropped that are not old gate files: ' + ', '.join(unexpected))
    return commit, evidence, sorted(new_playing), rewired, removed, problems


def write(record):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(record, indent=1, sort_keys=True) + '\n')
    ok, reason, _ = status()
    print(f'wrote {MANIFEST.relative_to(ROOT)}; gate {"PASSES" if ok else "FAILS: " + reason}')
    print(f"  tracker evidence: {record['evidence']['tracker']}, ladder timer evidence: {record['evidence']['ladder_timer']}")


def pinned(files):
    missing = [name for name in DATA if not (ROOT / name).is_file()]
    if missing:
        raise SystemExit('Missing generated data files: ' + ', '.join(missing))
    return {name: digest(ROOT / name) for name in sorted(set(files) | set(DATA))}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--from-base', metavar='COMMIT')
    group.add_argument('--approve', metavar='REASON')
    group.add_argument('--check', action='store_true')
    parser.add_argument('--skip-old-gates', action='store_true', help='testing only; the written manifest will not allow play')
    args = parser.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    if args.check:
        ok, reason, record = status()
        print('gate PASSES' if ok else 'gate FAILS: ' + reason)
        if record:
            print('  evidence:', record.get('evidence'), '| basis:', record.get('basis'))
        raise SystemExit(0 if ok else 1)
    if args.from_base:
        commit, evidence, files, rewired, removed, problems = check_against_base(args.from_base, args.skip_old_gates)
        for problem in problems:
            print('PROBLEM:', problem)
        fatal = [p for p in problems if not p.startswith('old gates were NOT checked')]
        if fatal:
            raise SystemExit('No manifest written.')
        print(f'{len(files)} playing files; {len(files) - len(rewired) - len(NEW_FILES & set(files))} byte-identical to {args.from_base}, '
              f'{len(rewired)} differ only in the gate import: {", ".join(rewired)}')
        write({'kind': 'default playing-code gate', 'passed': True, 'created': now,
               'basis': f'playing code identical to {args.from_base} ({commit}) apart from gate imports; old gates checked there',
               'base_commit': commit, 'evidence': evidence, 'gate_import_only_changes': rewired,
               'old_gate_files_removed': removed, 'sources': pinned(files)})
        return
    reason = args.approve.strip()
    if len(reason) < 20:
        raise SystemExit('Give a real reason: what changed and which results justify it.')
    ok, why, previous = status()
    if not previous:
        raise SystemExit('No earlier manifest; start with --from-base.')
    history = previous.get('history', []) + [{'replaced': digest(MANIFEST), 'basis': previous.get('basis'), 'created': previous.get('created')}]
    write({'kind': 'default playing-code gate', 'passed': True, 'created': now, 'basis': 'approved change: ' + reason,
           'base_commit': git('rev-parse', 'HEAD').strip(), 'evidence': previous.get('evidence', {}),
           'state_before_approval': why, 'history': history, 'sources': pinned(playing_files(ROOT))})


if __name__ == '__main__':
    main()

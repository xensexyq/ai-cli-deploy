"""Deployment of the standalone ai-task command. Never edit shell or provider settings."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import ai_task
import optional_tools as tools

CLIENTS = ('codex', 'claude', *tools.TOOLS)


def managed(content, windows=False):
    """Detect user edits before refreshing an installed copy."""
    first, rest = content.split(b'\n', 1)
    marker = b'@rem ' if windows else b'# '
    digest = hashlib.sha256(content).hexdigest().encode()
    return first + b'\n' + marker + b'ai-cli-deploy ' + digest + b'\n' + rest


def files():
    source = Path(__file__).with_name('ai_task.py').read_text(encoding='utf-8').encode()
    if os.name == 'nt':
        folder = tools.npm_prefix() or Path(os.environ['APPDATA']) / 'npm'
        batch = f'@echo off\n"{sys.executable}" -I -X utf8 "%~dp0ai-task.py" %*\n'
        return {folder / 'ai-task.py': managed(source),
                folder / 'ai-task.cmd': managed(batch.encode(), windows=True)}
    return {tools.npm_prefix() / 'bin' / 'ai-task': managed(source)}


def state(path, expected):
    if not os.path.lexists(path):
        return 'missing'
    if path.is_symlink() or not path.is_file():
        return 'conflict'
    current = path.read_bytes()
    if current == expected:
        return 'available' if os.name == 'nt' or os.access(path, os.X_OK) else 'conflict'
    lines = current.split(b'\n', 2)
    if len(lines) == 3 and managed(lines[0] + b'\n' + lines[2], path.suffix == '.cmd') == current:
        return 'update'
    return 'conflict'


def inspect(plan):
    entry = next(reversed(plan))
    found = shutil.which('ai-task')
    if found and Path(found).absolute() != entry.absolute():
        return 'conflict'
    states = {state(path, content) for path, content in plan.items()}
    for status in ('conflict', 'missing', 'update'):
        if status in states:
            return status
    return 'available' if found else 'check-path'


def require_manager(marker):
    """A managed target accepts writes only under the inherited DevEnv lock."""
    if not os.path.lexists(marker):
        return
    try:
        import fcntl
        fd = int(os.environ['DEVENV_LOCK_FD'])
        lock = json.loads(marker.read_text(encoding='utf-8'))['lock']
        if fd > 2 and os.path.samestat(os.fstat(fd), os.stat(lock)):
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
    except (ImportError, KeyError, TypeError, ValueError, OSError, OverflowError):
        pass
    raise ValueError('Managed by DevEnv. Use DevEnv bootstrap or an isolated test directory.')


def deploy(plan):
    for path, expected in plan.items():
        status = state(path, expected)
        if status == 'available':
            continue
        if status == 'conflict':
            raise ValueError('Refusing to overwrite ' + str(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            staged = Path(directory) / path.name
            staged.write_bytes(expected)
            staged.chmod(0o700)
            if status == 'missing':
                os.link(staged, path)
            else:
                os.replace(staged, path)
        print('Installed:', path)


def manage(args):
    selected = (*CLIENTS, 'ai-task') if args.workflow else tools.selection(args.tools)
    clients = [name for name in selected if name != 'ai-task']
    states = tools.inventory(clients)
    plan = files() if 'ai-task' in selected else {}
    if plan:
        states['ai-task'] = inspect(plan)
    missing = [name for name, state in states.items() if state != 'available']
    conflict = any(states[name] not in ('missing', 'update') for name in missing)
    status = 'conflict' if conflict else 'missing' if missing else 'ready'
    detail = 'Readiness covers local commands only. Security findings are reported separately.'
    if not args.install:
        report = dict(component='ai-cli-deploy', workflow=args.workflow, status=status,
                      missing=missing, tools=states, detail=detail)
        summary = '\n'.join([*(f'{name}: {value}' for name, value in states.items()), detail])
        code = 3 if conflict else int(args.doctor and bool(missing))
        if args.workflow:
            return ai_task.report_setup(args, report, summary, code)
        print(json.dumps(report) if args.json else summary)
        return code
    if conflict:
        raise ValueError('Check existing files, platform and PATH before installing: ' + str(states))
    if plan:
        require_manager(next(iter(plan)).parent / '.ai-task.devenv')
    tools.install_selected({name: states[name] for name in clients})
    if not plan:
        return 0
    deploy(plan)
    print(detail)
    if not shutil.which('ai-task'):
        print('Add to PATH:', next(reversed(plan)).parent)
    print('Preview: ai-task --list | After Doubao login: ai-task --check-models')
    return ai_task.report_setup(args) if args.workflow else 0

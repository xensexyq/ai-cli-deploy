#!/usr/bin/env python3
"""Install this standalone skill; optionally configure provider shortcuts. Stdlib only."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent
NAME = "codex-provider-switch"


def snapshot(path):
    if path.is_symlink() or not path.is_dir():
        return None
    state = {}
    for item in path.rglob("*"):
        if item.is_symlink():
            return None
        if item.is_file() and "__pycache__" not in item.parts and item.suffix not in (".pyc", ".pyo"):
            state[item.relative_to(path).as_posix()] = item.read_bytes()
    return state


def payload():
    result = {"SKILL.md": (ROOT / "SKILL.md").read_bytes()}
    for name in ("agents", "scripts"):
        state = snapshot(ROOT / name)
        if state is None:
            raise ValueError("Skill resources must be regular directories")
        result.update({name + "/" + key: value for key, value in state.items()})
    return result


def install(home, replace=False, dry_run=False):
    destination = home.expanduser().absolute() / "skills" / NAME
    source = payload()
    exists = destination.exists() or destination.is_symlink()
    if exists and snapshot(destination) == source:
        print("Unchanged:", destination)
        return
    if exists and (destination.is_symlink() or snapshot(destination) is None):
        raise ValueError("Preserve non-regular existing skill: " + str(destination))
    if exists and not replace:
        raise ValueError("Existing skill differs; use --replace to back up first")
    print("Back up and install:" if exists else "Install:", destination)
    if dry_run:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    backup = home.expanduser().absolute() / "skill-backups" / uuid.uuid4().hex / NAME
    with tempfile.TemporaryDirectory(prefix=".provider-skill-", dir=destination.parent) as temporary:
        staged = Path(temporary) / NAME
        staged.mkdir()
        shutil.copy2(ROOT / "SKILL.md", staged / "SKILL.md")
        for name in ("agents", "scripts"):
            shutil.copytree(ROOT / name, staged / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        if snapshot(staged) != source:
            raise ValueError("Staged skill differs from source")
        if exists:
            backup.parent.mkdir(parents=True, exist_ok=True)
            destination.rename(backup)
        try:
            staged.rename(destination)
        except OSError:
            if exists:
                backup.rename(destination)
            raise
    if exists:
        print("Backup preserved:", backup)
    print("Skill installed. Start a new Codex task to discover it.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--with-provider-switch", action="store_true", help="Also configure local provider shortcuts; does not switch/restart the app")
    parser.add_argument("--provider-platform", choices=("auto", "linux", "windows"), default="auto")
    parser.add_argument("--provider-bin-dir", type=Path)
    parser.add_argument("--provider-shell-rc", type=Path)
    args = parser.parse_args()
    command = None
    if args.with_provider_switch:
        if sys.version_info < (3, 11):
            parser.error("Provider setup requires Python 3.11+")
        command = [sys.executable, str(ROOT / "scripts/setup.py"), "--codex-home", str(args.codex_home), "--platform", args.provider_platform]
        if args.provider_bin_dir:
            command += ["--bin-dir", str(args.provider_bin_dir)]
        if args.provider_shell_rc:
            command += ["--shell-rc", str(args.provider_shell_rc)]
        if args.replace:
            command.append("--replace")
        preflight = subprocess.run(command + ["--dry-run"], capture_output=True, text=True)
        if preflight.returncode:
            sys.stdout.write(preflight.stdout)
            sys.stderr.write(preflight.stderr)
            return preflight.returncode
    try:
        install(args.codex_home, args.replace, args.dry_run)
    except (ValueError, OSError) as error:
        print("Error:", error, file=sys.stderr)
        return 1
    if command:
        return subprocess.run(command + (["--dry-run"] if args.dry_run else [])).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Atomically merge small TOML overlays into a Codex user configuration."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
from typing import Optional, Tuple

if os.name == "nt":
    import msvcrt
else:
    import fcntl

try:
    import tomllib
except ModuleNotFoundError as exc:  # pragma: no cover - depends on the host Python
    raise SystemExit("codex-provider-switch requires Python 3.11 or newer") from exc


TABLE_RE = re.compile(r"^\s*(\[\[[^\]]+\]\]|\[[^\]]+\])\s*(?:#.*)?$")
KEY_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=")


def normalize_header(line: str) -> Optional[str]:
    match = TABLE_RE.match(line.rstrip("\n"))
    return match.group(1) if match else None


def overlay_assignments(text: str) -> list[tuple[Optional[str], str, str]]:
    current_header: Optional[str] = None
    assignments: list[tuple[Optional[str], str, str]] = []
    for raw_line in text.splitlines(keepends=True):
        header = normalize_header(raw_line)
        if header is not None:
            current_header = header
            continue
        key_match = KEY_RE.match(raw_line)
        if key_match:
            line = raw_line if raw_line.endswith("\n") else raw_line + "\n"
            assignments.append((current_header, key_match.group(1), line))
    return assignments


def section_bounds(
    lines: list[str], header: Optional[str]
) -> Optional[Tuple[int, int]]:
    if header is None:
        for index, line in enumerate(lines):
            if normalize_header(line) is not None:
                return 0, index
        return 0, len(lines)

    start: Optional[int] = None
    for index, line in enumerate(lines):
        found_header = normalize_header(line)
        if start is None and found_header == header:
            start = index + 1
            continue
        if start is not None and found_header is not None:
            return start, index
    return (start, len(lines)) if start is not None else None


def append_section(lines: list[str], header: str, assignment_line: str) -> None:
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    if lines and lines[-1].strip():
        lines.append("\n")
    lines.extend([header + "\n", assignment_line])


def merge_assignment(
    lines: list[str], header: Optional[str], key: str, assignment_line: str
) -> None:
    bounds = section_bounds(lines, header)
    if bounds is None:
        if header is None:
            raise RuntimeError("root table unexpectedly missing")
        append_section(lines, header, assignment_line)
        return

    start, end = bounds
    key_pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
    for index in range(start, end):
        if key_pattern.match(lines[index]):
            lines[index] = assignment_line
            return
    lines.insert(end, assignment_line)


def validate_toml(text: str, source: object) -> None:
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {source}: {exc}") from exc


def merge_text(original_text: str, overlays: list[tuple[object, str]]) -> str:
    validate_toml(original_text, "existing config")
    lines = original_text.splitlines(keepends=True)
    for source, overlay_text in overlays:
        validate_toml(overlay_text, source)
        for header, key, assignment_line in overlay_assignments(overlay_text):
            merge_assignment(lines, header, key, assignment_line)
    merged_text = "".join(lines)
    validate_toml(merged_text, "merged config")
    return merged_text


@contextlib.contextmanager
def exclusive_lock(path: Path, timeout_seconds: float = 10.0):
    """Hold a one-byte Windows lock or a POSIX flock on *path*."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock_file:
        if os.name == "nt":
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            deadline = time.monotonic() + timeout_seconds
            while True:
                try:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            f"Timed out waiting for config lock: {path}"
                        )
                    time.sleep(0.1)
        else:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        try:
            yield
        finally:
            if os.name == "nt":
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def merge_files(config_path: Path, overlay_paths: list[Path]) -> bool:
    config_path = Path(config_path)
    overlay_paths = [Path(path) for path in overlay_paths]
    if config_path.is_symlink():
        raise ValueError(f"Refusing to replace symlinked config: {config_path}")

    config_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = config_path.with_name(config_path.name + ".switch.lock")
    backup_path = config_path.with_name(config_path.name + ".switch.bak")
    lock_path.touch(mode=0o600, exist_ok=True)
    os.chmod(lock_path, 0o600)

    with exclusive_lock(lock_path):
        if config_path.exists():
            original_text = config_path.read_text(encoding="utf-8")
            original_mode = stat.S_IMODE(config_path.stat().st_mode)
        else:
            original_text = ""
            original_mode = 0o600

        overlays = [
            (path, path.read_text(encoding="utf-8")) for path in overlay_paths
        ]
        merged_text = merge_text(original_text, overlays)
        if merged_text == original_text:
            print(f"Unchanged: {config_path}")
            return False

        if config_path.exists():
            backup_tmp = backup_path.with_name(backup_path.name + ".tmp")
            shutil.copy2(config_path, backup_tmp)
            os.chmod(backup_tmp, original_mode)
            os.replace(backup_tmp, backup_path)

        descriptor, temporary_name = tempfile.mkstemp(
            prefix=config_path.name + ".switch-", dir=config_path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as temporary:
                temporary.write(merged_text)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.chmod(temporary_name, original_mode)
            os.replace(temporary_name, config_path)
            if os.name != "nt":
                directory_fd = os.open(config_path.parent, os.O_DIRECTORY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)

    print(f"Incrementally updated {config_path}")
    if backup_path.exists():
        print(f"Backup: {backup_path}")
    return True


def main() -> int:
    if len(sys.argv) < 3:
        print(
            "Usage: codex_config_merge.py CONFIG OVERLAY [OVERLAY ...]",
            file=sys.stderr,
        )
        return 2
    try:
        merge_files(Path(sys.argv[1]), [Path(value) for value in sys.argv[2:]])
    except (OSError, TimeoutError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

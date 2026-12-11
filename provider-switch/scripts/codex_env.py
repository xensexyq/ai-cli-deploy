#!/usr/bin/env python3
"""Safely persist and validate one credential in a Codex dotenv file."""

from __future__ import annotations

import argparse
import hmac
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile


ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def assignment_pattern(key: str) -> re.Pattern[str]:
    return re.compile(
        r"^(?P<prefix>\s*(?:export\s+)?" + re.escape(key) + r"\s*=)(?P<value>.*)$"
    )


def parse_value(raw: str, key: str) -> str:
    lexer = shlex.shlex(raw, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = "#"
    try:
        values = list(lexer)
    except ValueError as exc:
        raise ValueError(f"Cannot parse {key} in the dotenv file: {exc}") from exc
    if len(values) != 1 or not values[0]:
        raise ValueError(f"{key} in the dotenv file must contain one non-empty value")
    return values[0]


def read_stored_value(path: Path, key: str) -> tuple[str | None, str]:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    matches = []
    pattern = assignment_pattern(key)
    for line_number, line in enumerate(text.splitlines(), 1):
        match = pattern.match(line)
        if match:
            matches.append((line_number, parse_value(match.group("value"), key)))
    if len(matches) > 1:
        raise ValueError(f"{path} contains more than one {key} assignment")
    return (matches[0][1] if matches else None), text


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".env-switch-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as temporary:
            temporary.write(text)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, path)
        directory_fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def ensure(path: Path, key: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to update symlinked dotenv file: {path}")
    stored, text = read_stored_value(path, key)
    current = os.environ.get(key)
    if current is not None and (not current or "\n" in current or "\0" in current):
        raise ValueError(f"${key} must be a non-empty single-line value")

    if stored is not None:
        if current is not None and not hmac.compare_digest(stored, current):
            raise ValueError(
                f"${key} differs from {path}; update one source so they match"
            )
        os.chmod(path, 0o600)
        print(f"Credential ready in {path} ({key}); value not displayed")
        return

    if current is None:
        raise ValueError(
            f"Missing DuckCoding credential. Export {key} once, or add it to {path}"
        )

    prefix = text
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if prefix and not prefix.endswith("\n\n"):
        prefix += "\n"
    atomic_write(path, prefix + f"{key}={shlex.quote(current)}\n")
    print(f"Stored {key} in {path} with mode 0600; value not displayed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dotenv", type=Path)
    parser.add_argument("key")
    args = parser.parse_args()
    if not ENV_KEY_RE.fullmatch(args.key):
        print("Error: key must be a valid environment variable name", file=sys.stderr)
        return 2
    try:
        ensure(args.dotenv.expanduser().absolute(), args.key)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

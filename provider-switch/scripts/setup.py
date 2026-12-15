#!/usr/bin/env python3
"""Install the Codex provider switcher for Linux Bash or Windows PowerShell."""

from __future__ import annotations

import contextlib
import io
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import urlsplit

import codex_config_merge


ROOT = Path(__file__).resolve().parent
BEGIN = "# codex-provider-switch:start"
END = "# codex-provider-switch:end"
LINUX_SCRIPT_NAMES = (
    "codex-switch",
    "codex-desktop-switch",
    "codex_config_merge.py",
    "codex_env.py",
)
# Stock Linux desktop helper from the imported commit in docs/extraction.json.
LEGACY_DESKTOP_SWITCH_SHA256 = "710e53fb5e0164d18e5423f92f48fab2e0b7020508d58b5e3b86d8d16ce285d3"
WINDOWS_RUNTIME_NAMES = (
    "codex-desktop-switch.ps1",
    "codex_config_merge.py",
    "set-duckcoding-key.ps1",
)
WINDOWS_COMMAND_NAMES = (
    "codexdesktopduck.cmd",
    "codexdesktopgpt.cmd",
    "codexduckkey.cmd",
)
WINDOWS_BEGIN = "# codex-provider-switch:windows:start"
WINDOWS_END = "# codex-provider-switch:windows:end"
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def provider_overlays(args: argparse.Namespace) -> dict[str, bytes]:
    common = (
        f"model = {toml_string(args.model)}\n"
        f"model_reasoning_effort = {toml_string(args.reasoning_effort)}\n"
        'network_access = "enabled"\n'
        "disable_response_storage = true\n"
    )
    openai = "model_provider = \"openai\"\n" + common
    duck = (
        'model_provider = "duckcoding"\n'
        + common
        + "\n[model_providers.duckcoding]\n"
        + 'name = "DuckCoding"\n'
        + f"base_url = {toml_string(args.duck_base_url)}\n"
        + 'wire_api = "responses"\n'
        + f"env_key = {toml_string(args.duck_env_key)}\n"
    )
    shared = (
        "# Settings shared by every Codex provider.\n"
        "# Applied after provider-specific settings.\n\n"
        "[features]\n"
        "memories = true\n\n"
        "[memories]\n"
        "generate_memories = true\n"
        "use_memories = true\n"
    )
    return {
        "openai.provider.toml": openai.encode(),
        "duckcoding.provider.toml": duck.encode(),
        "shared.config.toml": shared.encode(),
    }


def managed_shell_block(bin_dir: Path) -> str:
    desktop = shlex.quote(str(bin_dir / "codex-desktop-switch"))
    cli = shlex.quote(str(bin_dir / "codex-switch"))
    return "\n".join(
        [
            BEGIN,
            f'codexdesktopduck() {{ {desktop} duck "$@"; }}',
            f'codexdesktopgpt() {{ {desktop} openai "$@"; }}',
            f'codexduckcli() {{ {cli} duck && command codex "$@"; }}',
            f'codexgptcli() {{ {cli} openai && command codex "$@"; }}',
            END,
        ]
    )


def powershell_string(value: Path) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def managed_powershell_block(bin_dir: Path) -> str:
    quoted_bin = powershell_string(bin_dir)
    return "\n".join(
        [
            WINDOWS_BEGIN,
            f"$codexProviderSwitchBin = {quoted_bin}",
            "if (($env:PATH -split ';') -notcontains $codexProviderSwitchBin) {",
            "    $env:PATH = $codexProviderSwitchBin + ';' + $env:PATH",
            "}",
            "function codexdesktopduck { & (Join-Path $codexProviderSwitchBin 'codexdesktopduck.cmd') @args }",
            "function codexdesktopgpt { & (Join-Path $codexProviderSwitchBin 'codexdesktopgpt.cmd') @args }",
            "function codexduckkey { & (Join-Path $codexProviderSwitchBin 'codexduckkey.cmd') @args }",
            WINDOWS_END,
        ]
    )


def validate_unmanaged_powershell_commands(old: str) -> None:
    names = "codexdesktopduck|codexdesktopgpt|codexduckkey"
    command = re.search(
        rf"^[ \t]*(?:function[ \t]+|(?:Set-Alias|New-Alias)[ \t]+(?:-Name[ \t]+)?)"
        rf"({names})(?=\s|{{|$)",
        old,
        re.IGNORECASE | re.MULTILINE,
    )
    if command:
        raise ValueError(
            f"Existing unmanaged PowerShell command {command.group(1)} conflicts with "
            "provider setup. Rename it in the profile and rerun setup."
        )


def update_powershell_profile(old: str, block: str) -> str:
    begin_count = old.count(WINDOWS_BEGIN)
    end_count = old.count(WINDOWS_END)
    if begin_count or end_count:
        if begin_count != 1 or end_count != 1:
            raise ValueError("Malformed provider-switch markers in PowerShell profile")
        start = old.index(WINDOWS_BEGIN)
        end = old.index(WINDOWS_END)
        if end < start:
            raise ValueError("Reversed provider-switch markers in PowerShell profile")
        prefix, suffix = old[:start], old[end + len(WINDOWS_END) :]
        validate_unmanaged_powershell_commands(prefix)
        validate_unmanaged_powershell_commands(suffix)
        return prefix + block + suffix

    validate_unmanaged_powershell_commands(old)
    prefix = old
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if prefix and not prefix.endswith("\n\n"):
        prefix += "\n"
    return prefix + block + "\n"


def default_windows_profile(home: Path) -> Path:
    documents = home / "Documents"
    if os.name == "nt":
        try:
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _kind = winreg.QueryValueEx(key, "Personal")
            documents = Path(os.path.expandvars(value))
        except (ImportError, OSError):
            pass

    candidates = (
        documents / "WindowsPowerShell/Microsoft.PowerShell_profile.ps1",
        documents / "PowerShell/Microsoft.PowerShell_profile.ps1",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def read_powershell_profile(path: Path) -> tuple[str, str]:
    if not path.exists():
        return "", "utf-8"
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    elif data.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
    else:
        encoding = "utf-8"
    return data.decode(encoding), encoding


def validate_unmanaged_bash_commands(old: str) -> None:
    names = "codexdesktopduck|codexdesktopgpt|codexduckcli|codexgptcli"
    alias = re.search(rf"(?m)^[ \t]*alias[ \t]+({names})=", old)
    if alias:
        raise ValueError(
            f"Existing unmanaged Bash alias {alias.group(1)} conflicts with "
            "provider setup. Rename it in the shell rc and rerun setup."
        )

    function = re.search(
        rf"(?m)^[ \t]*(?:function[ \t]+({names})(?=\s|[({{]|$)"
        rf"|({names})[ \t]*\()",
        old,
    )
    if function:
        name = function.group(1) or function.group(2)
        raise ValueError(
            f"Existing unmanaged Bash function {name} conflicts with "
            "provider setup. Rename it in the shell rc and rerun setup."
        )


def update_shell_rc(old: str, block: str) -> str:
    begin_count = old.count(BEGIN)
    end_count = old.count(END)
    if begin_count or end_count:
        if begin_count != 1 or end_count != 1:
            raise ValueError("Malformed provider-switch markers in shell rc")
        start = old.index(BEGIN)
        end = old.index(END)
        if end < start:
            raise ValueError("Reversed provider-switch markers in shell rc")
        prefix, suffix = old[:start], old[end + len(END) :]
        validate_unmanaged_bash_commands(prefix)
        validate_unmanaged_bash_commands(suffix)
        return prefix + block + suffix

    validate_unmanaged_bash_commands(old)
    prefix = old
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if prefix and not prefix.endswith("\n\n"):
        prefix += "\n"
    return prefix + block + "\n"


def atomic_write(path: Path, data: bytes, mode: int, *, create_only: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".provider-switch-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.chmod(temporary_name, mode)
        if create_only:
            os.link(temporary_name, path)
        else:
            os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def existing_preserved_file(path: Path) -> os.stat_result | None:
    for parent in reversed(path.parents):
        try:
            parent_mode = parent.lstat().st_mode
        except FileNotFoundError:
            break
        if stat.S_ISLNK(parent_mode):
            raise ValueError(f"Refusing to use symlinked directory: {parent}")
        if not stat.S_ISDIR(parent_mode):
            raise ValueError(f"Expected a directory: {parent}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"Refusing to use symlink: {path}")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    return info


def validate_preserved_helper(path: Path, info: os.stat_result) -> None:
    if info.st_uid != os.geteuid() or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise ValueError(
            f"Provider helper must be owned by the current user without group or other write access: {path}"
        )
    if not os.access(path, os.R_OK | os.X_OK):
        raise ValueError(f"Provider helper must be readable and executable: {path}")
    if path.suffix == ".py":
        try:
            compile(path.read_bytes(), str(path), "exec")
        except (SyntaxError, ValueError) as exc:
            raise ValueError(f"Invalid Python syntax in provider helper: {path}") from exc
    else:
        result = subprocess.run(
            ["/bin/bash", "--noprofile", "--norc", "-n", "--", str(path)],
            env={},
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise ValueError(f"Invalid Bash syntax in provider helper: {path}")


def parse_preserved_toml(text: str, path: Path) -> dict:
    import tomllib

    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {path}: {exc}") from exc


def duck_env_key(data: dict, path: Path) -> str:
    providers = data.get("model_providers")
    duck = providers.get("duckcoding") if isinstance(providers, dict) else None
    if not isinstance(duck, dict):
        raise ValueError(f"Expected [model_providers.duckcoding] in {path}")
    env_key = duck.get("env_key")
    if not isinstance(env_key, str) or not ENV_KEY_RE.fullmatch(env_key):
        raise ValueError(f"Invalid DuckCoding env_key in {path}")
    base_url = duck.get("base_url")
    if not isinstance(base_url, str):
        raise ValueError(f"Expected a DuckCoding HTTP(S) base_url in {path}")
    try:
        url = urlsplit(base_url)
        valid_url = url.scheme in ("http", "https") and bool(url.hostname)
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ValueError(f"Expected a DuckCoding HTTP(S) base_url in {path}")
    if duck.get("wire_api") != "responses":
        raise ValueError(f"Expected DuckCoding wire_api = 'responses' in {path}")
    return env_key


def install_linux_preserving_settings(args: argparse.Namespace) -> bool | None:
    codex_home = args.codex_home.expanduser().absolute()
    bin_dir = args.bin_dir.expanduser().absolute()
    config_path = codex_home / "config.toml"
    config_exists = existing_preserved_file(config_path) is not None
    if config_exists:
        codex_config_merge.validate_toml(config_path.read_text(encoding="utf-8"), config_path)

    pending: list[tuple[Path, bytes, int]] = []
    for name in LINUX_SCRIPT_NAMES:
        target = bin_dir / name
        info = existing_preserved_file(target)
        if info is None:
            pending.append((target, (ROOT / name).read_bytes(), 0o755))
        else:
            validate_preserved_helper(target, info)
            print(f"Unchanged: {target}")

    overlays: dict[str, tuple[Path, str]] = {}
    for name, content in provider_overlays(args).items():
        target = codex_home / name
        if existing_preserved_file(target) is None:
            pending.append((target, content, 0o600))
        else:
            content = target.read_bytes()
            print(f"Unchanged: {target}")
        overlays[name] = (target, content.decode())

    shared = overlays["shared.config.toml"]
    for provider in ("openai", "duckcoding"):
        overlay = overlays[f"{provider}.provider.toml"]
        data = parse_preserved_toml(overlay[1], overlay[0])
        if data.get("model_provider") != provider:
            raise ValueError(f"Expected model_provider = {provider!r} in {overlay[0]}")
        # Exercise the overlay syntax without feeding the active config to the merger.
        merged = codex_config_merge.merge_text("", [overlay, shared])
        effective = parse_preserved_toml(merged, overlay[0])
        if effective.get("model_provider") != provider:
            raise ValueError(f"Overlays in {overlay[0]} and {shared[0]} do not select {provider!r}")
        if provider == "duckcoding" and duck_env_key(data, overlay[0]) != duck_env_key(effective, shared[0]):
            raise ValueError(f"Shared settings in {shared[0]} change the DuckCoding env_key from {overlay[0]}")
        if provider == "openai" and not config_exists:
            pending.append((config_path, merged.encode(), 0o600))

    if config_exists:
        print(f"Unchanged: {config_path}")
    for target, content, mode in pending:
        print(f"Install or update: {target}")
        if not args.dry_run:
            atomic_write(target, content, mode, create_only=True)
    return bool(pending)


def install_linux(args: argparse.Namespace) -> bool | None:
    codex_home = args.codex_home.expanduser().absolute()
    bin_dir = args.bin_dir.expanduser().absolute()
    shell_rc = None if args.no_shell else args.shell_rc.expanduser().absolute()
    overlays = provider_overlays(args)

    for name, content in overlays.items():
        codex_config_merge.validate_toml(content.decode(), name)

    config_path = codex_home / "config.toml"
    if config_path.is_symlink():
        raise ValueError(f"Refusing to replace symlinked config: {config_path}")
    original_config = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    merged_config = codex_config_merge.merge_text(
        original_config,
        [("shared.config.toml", overlays["shared.config.toml"].decode())],
    )

    plans: list[tuple[Path, bytes, int, str]] = []
    conflicts: list[Path] = []
    for name in LINUX_SCRIPT_NAMES:
        source = ROOT / name
        plans.append((bin_dir / name, source.read_bytes(), 0o755, f"script/{name}"))
    for name, content in overlays.items():
        plans.append((codex_home / name, content, 0o600, f"config/{name}"))
    if shell_rc is not None:
        old_rc = shell_rc.read_text(encoding="utf-8") if shell_rc.exists() else ""
        new_rc = update_shell_rc(old_rc, managed_shell_block(bin_dir))
        plans.append(
            (
                shell_rc,
                new_rc.encode(),
                stat.S_IMODE(shell_rc.stat().st_mode) if shell_rc.exists() else 0o644,
                "shell/" + shell_rc.name,
            )
        )

    changed: list[tuple[Path, bytes, int, str]] = []
    for target, content, mode, backup_name in plans:
        if target.is_symlink():
            raise ValueError(f"Refusing to replace symlink: {target}")
        if target.exists():
            previous = target.read_bytes()
            same_content = previous == content
            same_mode = stat.S_IMODE(target.stat().st_mode) == mode
            if same_content and same_mode:
                print(f"Unchanged: {target}")
                continue
            if not same_content and target != shell_rc and not args.replace:
                stock_desktop_helper = (
                    backup_name == "script/codex-desktop-switch"
                    and hashlib.sha256(previous).hexdigest() == LEGACY_DESKTOP_SWITCH_SHA256
                )
                if not stock_desktop_helper:
                    conflicts.append(target)
        changed.append((target, content, mode, backup_name))

    if conflicts:
        raise ValueError(
            "Existing provider-switch files differ; no changes made. "
            "Use --replace to back them up first:\n" + "\n".join(map(str, conflicts))
        )

    for target, _content, _mode, _backup_name in changed:
        print(f"Install or update: {target}")
    print(f"Merge shared memory settings into: {config_path}")
    if args.dry_run:
        return bool(changed or merged_config != original_config)

    backup_root = codex_home / "provider-switch-backups" / uuid.uuid4().hex
    backed_up = False
    for target, content, mode, backup_name in changed:
        if target.exists() and target.read_bytes() != content:
            backup_target = backup_root / backup_name
            backup_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup_target)
            backed_up = True
        atomic_write(target, content, mode)

    shared_path = codex_home / "shared.config.toml"
    codex_config_merge.merge_files(config_path, [shared_path])
    if backed_up:
        print(f"Backup preserved: {backup_root}")
    if shell_rc is None:
        print("Done. Provider runtime installed with shared memory settings.")
        return
    print(f"Done. Run 'source {shlex.quote(str(shell_rc))}' in an existing terminal.")
    print(
        f"On first use, codexdesktopduck securely copies ${args.duck_env_key} into "
        f"{codex_home / '.env'} (mode 0600) if that entry is absent."
    )


def install_windows(args: argparse.Namespace) -> bool | None:
    codex_home = args.codex_home.expanduser().absolute()
    bin_dir = args.bin_dir.expanduser().absolute()
    shell_rc = None if args.no_shell else args.shell_rc.expanduser().absolute()
    runtime_dir = codex_home / "provider-switch/windows"
    overlays = provider_overlays(args)

    for name, content in overlays.items():
        codex_config_merge.validate_toml(content.decode(), name)

    config_path = codex_home / "config.toml"
    if config_path.is_symlink():
        raise ValueError(f"Refusing to replace symlinked config: {config_path}")
    original_config = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    merged_config = codex_config_merge.merge_text(
        original_config,
        [("shared.config.toml", overlays["shared.config.toml"].decode())],
    )

    plans: list[tuple[Path, bytes, int, str]] = []
    for name in WINDOWS_RUNTIME_NAMES:
        plans.append(
            (runtime_dir / name, (ROOT / name).read_bytes(), 0o600, f"windows/{name}")
        )
    for name in WINDOWS_COMMAND_NAMES:
        plans.append((bin_dir / name, (ROOT / name).read_bytes(), 0o600, f"bin/{name}"))
    for name, content in overlays.items():
        plans.append((codex_home / name, content, 0o600, f"config/{name}"))
    if shell_rc is not None:
        old_rc, shell_encoding = read_powershell_profile(shell_rc)
        new_rc = update_powershell_profile(
            old_rc, managed_powershell_block(bin_dir)
        )
        plans.append(
            (
                shell_rc,
                new_rc.encode(shell_encoding),
                stat.S_IMODE(shell_rc.stat().st_mode) if shell_rc.exists() else 0o600,
                "powershell/" + shell_rc.name,
            )
        )

    changed: list[tuple[Path, bytes, int, str]] = []
    conflicts: list[Path] = []
    for target, content, mode, backup_name in plans:
        if target.is_symlink():
            raise ValueError(f"Refusing to replace symlink: {target}")
        if target.exists():
            same_content = target.read_bytes() == content
            if same_content:
                print(f"Unchanged: {target}")
                continue
            if target != shell_rc and not args.replace:
                conflicts.append(target)
        changed.append((target, content, mode, backup_name))

    if conflicts:
        raise ValueError(
            "Existing provider-switch files differ; no changes made. "
            "Use --replace to back them up first:\n" + "\n".join(map(str, conflicts))
        )

    for target, _content, _mode, _backup_name in changed:
        print(f"Install or update: {target}")
    print(f"Merge shared memory settings into: {config_path}")
    if args.dry_run:
        return bool(changed or merged_config != original_config)

    backup_root = codex_home / "provider-switch-backups" / uuid.uuid4().hex
    backed_up = False
    for target, content, mode, backup_name in changed:
        if target.exists() and target.read_bytes() != content:
            backup_target = backup_root / backup_name
            backup_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup_target)
            backed_up = True
        atomic_write(target, content, mode)

    shared_path = codex_home / "shared.config.toml"
    codex_config_merge.merge_files(config_path, [shared_path])
    if backed_up:
        print(f"Backup preserved: {backup_root}")
    if shell_rc is None:
        print("Done. Provider runtime installed with shared memory settings.")
        return
    print(f"Done. Reload the PowerShell profile or open a new terminal: {shell_rc}")
    print("Run 'codexduckkey' once if no DuckCoding key has been stored yet.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    home = Path.home()
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=Path(os.environ.get("CODEX_HOME") or home / ".codex"),
    )
    parser.add_argument("--platform", choices=("auto", "linux", "windows"), default="auto")
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--shell-rc", type=Path)
    parser.add_argument(
        "--no-shell",
        action="store_true",
        help="Install runtime and shared settings without reading or editing the shell profile",
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="xhigh")
    parser.add_argument("--duck-base-url", default="https://api.duckcoding.ai/v1")
    parser.add_argument("--duck-env-key", default="DUCKCODING_API_KEY")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument(
        "--preserve-settings",
        action="store_true",
        help="With Linux --no-shell, validate existing settings and install only missing files",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.platform == "auto":
        args.platform = "windows" if os.name == "nt" else "linux"
    if args.preserve_settings and (args.platform != "linux" or not args.no_shell or args.replace):
        parser.error("--preserve-settings requires Linux --no-shell and cannot be used with --replace")
    if args.bin_dir is None:
        args.bin_dir = (
            args.codex_home / "bin"
            if args.platform == "windows"
            else home / ".local/libexec"
        )
    if args.shell_rc is None and not args.no_shell:
        args.shell_rc = (
            default_windows_profile(home)
            if args.platform == "windows"
            else home / ".bashrc"
        )
    return args


def main() -> int:
    args = parse_args()
    for name in ("model", "reasoning_effort", "duck_base_url", "duck_env_key"):
        if not getattr(args, name).strip():
            print(f"Error: --{name.replace('_', '-')} cannot be empty", file=sys.stderr)
            return 2
    if not ENV_KEY_RE.fullmatch(args.duck_env_key):
        print("Error: --duck-env-key must be a valid environment variable name", file=sys.stderr)
        return 2
    install = install_windows if args.platform == "windows" else (
        install_linux_preserving_settings if args.preserve_settings else install_linux)
    if args.doctor or (args.dry_run and args.json):
        args.dry_run = True
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                pending = install(args)
            status = "missing" if pending else "ready"
            detail = "provider runtime " + status
        except (OSError, ValueError) as exc:
            status, detail = "conflict", str(exc)
        print(json.dumps(dict(component="codex-desktop", status=status, detail=detail)) if args.json else detail)
        return 3 if status == "conflict" else int(args.doctor and status != "ready")
    if args.json:
        print("--json requires --doctor or --dry-run", file=sys.stderr)
        return 2
    try:
        install(args)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

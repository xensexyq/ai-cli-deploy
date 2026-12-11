import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
import uuid

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.9/3.10 can still run the main project tests.
    tomllib = None


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "provider-switch"
SETUP = SKILL / "scripts/setup.py"


@unittest.skipUnless(
    sys.version_info >= (3, 11)
    and tomllib is not None
    and Path("/bin/bash").is_file(),
    "Linux provider switcher needs Python 3.11+ and Bash",
)
class LinuxProviderSwitchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="provider switch test ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.codex_home = self.home / ".codex"
        self.bin_dir = self.home / ".local/libexec"
        self.shell_rc = self.home / ".bashrc"
        self.codex_home.mkdir(parents=True)
        self.shell_rc.parent.mkdir(parents=True, exist_ok=True)
        self.shell_rc.write_text("# existing shell setup\n", encoding="utf-8")
        (self.codex_home / "config.toml").write_text(
            'model_provider = "openai"\n'
            'desktop_notification = true\n\n'
            "[features]\n"
            "existing_feature = true\n\n"
            '[projects."/tmp/example"]\n'
            'trust_level = "trusted"\n',
            encoding="utf-8",
        )
        (self.codex_home / "state_5.sqlite").write_bytes(b"history sentinel")

    def setup_command(self, *extra):
        return [
            sys.executable,
            str(SETUP),
            "--codex-home",
            str(self.codex_home),
            "--bin-dir",
            str(self.bin_dir),
            "--shell-rc",
            str(self.shell_rc),
            "--platform",
            "linux",
            *extra,
        ]

    def run_setup(self, *extra, check=True):
        return subprocess.run(
            self.setup_command(*extra),
            check=check,
            text=True,
            capture_output=True,
        )

    def test_setup_switch_and_repeat(self):
        dry_run = self.run_setup("--dry-run")
        self.assertIn("Merge shared memory settings", dry_run.stdout)
        self.assertFalse(self.bin_dir.exists())

        self.run_setup()
        for name in (
            "codex-switch",
            "codex-desktop-switch",
            "codex_config_merge.py",
            "codex_env.py",
        ):
            target = self.bin_dir / name
            self.assertTrue(target.is_file())
            self.assertTrue(stat.S_IMODE(target.stat().st_mode) & stat.S_IXUSR)

        shell_text = self.shell_rc.read_text(encoding="utf-8")
        self.assertEqual(shell_text.count("# codex-provider-switch:start"), 1)
        for command in ("codexdesktopduck", "codexdesktopgpt", "codexduckcli", "codexgptcli"):
            self.assertIn(command + "()", shell_text)

        config = tomllib.loads((self.codex_home / "config.toml").read_text())
        self.assertEqual(config["model_provider"], "openai")
        self.assertTrue(config["desktop_notification"])
        self.assertTrue(config["features"]["existing_feature"])
        self.assertTrue(config["features"]["memories"])
        self.assertTrue(config["memories"]["generate_memories"])
        self.assertTrue(config["memories"]["use_memories"])
        self.assertEqual((self.codex_home / "state_5.sqlite").read_bytes(), b"history sentinel")

        environment = os.environ.copy()
        environment.update(
            {
                "HOME": str(self.home),
                "CODEX_HOME": str(self.codex_home),
                "DUCKCODING_API_KEY": "test-duck-key",
            }
        )
        subprocess.run(
            [str(self.bin_dir / "codex-switch"), "duck"],
            check=True,
            text=True,
            capture_output=True,
            env=environment,
        )
        duck = tomllib.loads((self.codex_home / "config.toml").read_text())
        self.assertEqual(duck["model_provider"], "duckcoding")
        self.assertEqual(
            duck["model_providers"]["duckcoding"]["env_key"],
            "DUCKCODING_API_KEY",
        )
        self.assertTrue(duck["desktop_notification"])
        self.assertTrue(duck["features"]["memories"])
        dotenv = self.codex_home / ".env"
        self.assertIn("DUCKCODING_API_KEY=", dotenv.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(dotenv.stat().st_mode), 0o600)

        subprocess.run(
            [str(self.bin_dir / "codex-switch"), "openai"],
            check=True,
            text=True,
            capture_output=True,
            env=environment,
        )
        openai = tomllib.loads((self.codex_home / "config.toml").read_text())
        self.assertEqual(openai["model_provider"], "openai")
        self.assertIn("duckcoding", openai["model_providers"])
        self.assertEqual(openai["projects"]["/tmp/example"]["trust_level"], "trusted")

        desktop_environment = environment.copy()
        desktop_environment.update(
            {
                "CODEX_DESKTOP_LAUNCHER": "/bin/true",
                "CODEX_DESKTOP_MAIN_PATTERN": "^provider-switch-test-no-main$",
                "CODEX_DESKTOP_SERVER_PATTERN": "^provider-switch-test-no-server$",
            }
        )
        desktop = subprocess.run(
            [str(self.bin_dir / "codex-desktop-switch"), "duck", "--dry-run"],
            check=True,
            text=True,
            capture_output=True,
            env=desktop_environment,
        )
        self.assertIn("Would incrementally apply", desktop.stdout)

        backup_root = self.codex_home / "provider-switch-backups"
        backup_count = len(list(backup_root.iterdir()))
        repeated = self.run_setup()
        self.assertNotIn("Backup preserved", repeated.stdout)
        self.assertEqual(self.shell_rc.read_text().count("# codex-provider-switch:start"), 1)
        self.assertEqual(len(list(backup_root.iterdir())), backup_count)

    def test_duck_switch_requires_a_credential_before_changing_config(self):
        self.run_setup()
        environment = os.environ.copy()
        environment.update({"HOME": str(self.home), "CODEX_HOME": str(self.codex_home)})
        environment.pop("DUCKCODING_API_KEY", None)
        before = (self.codex_home / "config.toml").read_bytes()

        rejected = subprocess.run(
            [str(self.bin_dir / "codex-switch"), "duck"],
            check=False,
            text=True,
            capture_output=True,
            env=environment,
        )

        self.assertEqual(rejected.returncode, 1)
        self.assertIn("Missing DuckCoding credential", rejected.stderr)
        self.assertEqual((self.codex_home / "config.toml").read_bytes(), before)

    def test_existing_dotenv_is_preserved_and_mismatch_is_rejected(self):
        self.run_setup()
        dotenv = self.codex_home / ".env"
        dotenv.write_text(
            "UNRELATED=value\nDUCKCODING_API_KEY='stored-key'\n",
            encoding="utf-8",
        )
        os.chmod(dotenv, 0o644)
        environment = os.environ.copy()
        environment.update({"HOME": str(self.home), "CODEX_HOME": str(self.codex_home)})
        environment.pop("DUCKCODING_API_KEY", None)

        accepted = subprocess.run(
            [str(self.bin_dir / "codex-switch"), "duck", "--check"],
            check=False,
            text=True,
            capture_output=True,
            env=environment,
        )
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertIn("UNRELATED=value", dotenv.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(dotenv.stat().st_mode), 0o600)

        environment["DUCKCODING_API_KEY"] = "different-key"
        rejected = subprocess.run(
            [str(self.bin_dir / "codex-switch"), "duck", "--check"],
            check=False,
            text=True,
            capture_output=True,
            env=environment,
        )
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("differs from", rejected.stderr)

    @unittest.skipUnless(Path("/usr/bin/pgrep").is_file(), "pgrep is required")
    def test_desktop_switch_verifies_the_new_app_server_credential(self):
        self.run_setup()
        token = uuid.uuid4().hex
        main_name = "provider-switch-test-main-" + token
        server_name = "provider-switch-test-server-" + token
        launcher = self.home / "fake-chatgpt"
        launcher.write_text(
            "#!/bin/bash\n"
            "set -euo pipefail\n"
            "/bin/bash -c 'exec -a \"$1\" /bin/sleep 30' _ "
            '"$CODEX_TEST_MAIN_NAME" &\n'
            "if [[ ${CODEX_TEST_DROP_KEY:-0} == 1 ]]; then\n"
            "  /usr/bin/env -u DUCKCODING_API_KEY /bin/bash -c "
            "'exec -a \"$1\" /bin/sleep 30' _ \"$CODEX_TEST_SERVER_NAME\" &\n"
            "else\n"
            "  /bin/bash -c 'exec -a \"$1\" /bin/sleep 30' _ "
            '"$CODEX_TEST_SERVER_NAME" &\n'
            "fi\n"
            "wait\n",
            encoding="utf-8",
        )
        os.chmod(launcher, 0o755)

        environment = os.environ.copy()
        environment.update(
            {
                "HOME": str(self.home),
                "CODEX_HOME": str(self.codex_home),
                "DUCKCODING_API_KEY": "test-duck-key",
                "CODEX_DESKTOP_LAUNCHER": str(launcher),
                "CODEX_DESKTOP_MAIN_PATTERN": "^" + main_name,
                "CODEX_DESKTOP_SERVER_PATTERN": "^" + server_name,
                "CODEX_DESKTOP_SWITCH_WAIT": "5",
                "CODEX_TEST_MAIN_NAME": main_name,
                "CODEX_TEST_SERVER_NAME": server_name,
            }
        )

        def stop_fakes():
            for pattern in ("^" + main_name, "^" + server_name):
                found = subprocess.run(
                    ["/usr/bin/pgrep", "-f", pattern],
                    check=False,
                    text=True,
                    capture_output=True,
                )
                for value in found.stdout.split():
                    try:
                        os.kill(int(value), signal.SIGTERM)
                    except ProcessLookupError:
                        pass

        self.addCleanup(stop_fakes)
        switched = subprocess.run(
            [str(self.bin_dir / "codex-desktop-switch"), "duck"],
            check=False,
            text=True,
            capture_output=True,
            env=environment,
            timeout=10,
        )
        self.assertEqual(switched.returncode, 0, switched.stderr)
        self.assertIn("app-server loaded DUCKCODING_API_KEY", switched.stdout)
        self.assertIn("New task required", switched.stdout)

        stop_fakes()
        environment["CODEX_TEST_DROP_KEY"] = "1"
        rejected = subprocess.run(
            [str(self.bin_dir / "codex-desktop-switch"), "duck"],
            check=False,
            text=True,
            capture_output=True,
            env=environment,
            timeout=10,
        )
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("did not load DUCKCODING_API_KEY", rejected.stderr)

    def test_conflict_requires_replace_and_preserves_backup(self):
        self.run_setup()
        switcher = self.bin_dir / "codex-switch"
        switcher.write_text("local customization\n", encoding="utf-8")

        rejected = self.run_setup(check=False)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("--replace", rejected.stderr)
        self.assertEqual(switcher.read_text(), "local customization\n")

        self.run_setup("--replace")
        backups = list(
            (self.codex_home / "provider-switch-backups").glob(
                "*/script/codex-switch"
            )
        )
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "local customization\n")
        self.assertEqual(switcher.read_bytes(), (SKILL / "scripts/codex-switch").read_bytes())

    def test_conflicting_aliases_require_manual_rename(self):
        original = (
            "alias codexdesktopduck='old'; alias unrelated='keep'\n"
            "# codex-provider-switch:start\n"
            "codexgpt() { return 100; }\n"
            "# codex-provider-switch:end\n"
        )
        self.shell_rc.write_text(original, encoding="utf-8")
        for options in ((), ("--replace",)):
            with self.subTest(options=options):
                rejected = self.run_setup(*options, check=False)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn("rename", rejected.stderr.lower())
                self.assertEqual(self.shell_rc.read_text(encoding="utf-8"), original)

    def test_cli_template_and_legacy_desktop_block_can_coexist(self):
        cli_template = (ROOT / "templates/bash.sh").read_text(encoding="utf-8")
        cli_block = cli_template.replace("@@EXPORTS@@", "").replace(
            "@@CODEX_URL@@", "https://example.invalid/v1"
        )
        self.shell_rc.write_text(
            cli_block
            + "\n# codex-provider-switch:start\n"
            + "codexduck() { return 100; }\n"
            + "codexgpt() { return 100; }\n"
            + "# codex-provider-switch:end\n",
            encoding="utf-8",
        )
        self.run_setup()
        self.assertTrue(self.shell_rc.read_text(encoding="utf-8").startswith(cli_block))
        environment = os.environ.copy()
        environment.update({
            "CODEX_HOME": str(self.codex_home),
            "CODEX_DESKTOP_LAUNCHER": "/bin/true",
        })
        result = subprocess.run(
            [
                "/bin/bash", "--noprofile", "--norc", "-c",
                'source "$1"; declare -f codexgpt codexduck; '
                'codexdesktopgpt --dry-run && codexdesktopduck --dry-run',
                "bash", str(self.shell_rc),
            ],
            text=True,
            capture_output=True,
            env=environment,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("forced_login_method", result.stdout)
        self.assertIn("model_providers.duckcoding", result.stdout)
        self.assertIn("switch desktop provider to OpenAI", result.stdout)
        self.assertIn("switch desktop provider to DuckCoding", result.stdout)

    def test_install_after_unmanaged_cli_functions(self):
        cli_template = (ROOT / "templates/bash.sh").read_text(encoding="utf-8")
        self.shell_rc.write_text(cli_template, encoding="utf-8")
        self.run_setup()
        self.assertTrue(
            self.shell_rc.read_text(encoding="utf-8").startswith(cli_template)
        )

    def test_managed_block_does_not_hide_unmanaged_desktop_function(self):
        original = (
            "function codexdesktopgpt { printf custom; }\n"
            "# codex-provider-switch:start\n"
            "codexgpt() { return 100; }\n"
            "# codex-provider-switch:end\n"
        )
        self.shell_rc.write_text(original, encoding="utf-8")
        result = self.run_setup("--replace", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.shell_rc.read_text(encoding="utf-8"), original)

    def test_no_shell_installs_runtime_without_touching_existing_shell_rc(self):
        original = b"\xff\xfe invalid UTF-8 Bash startup file\n"
        self.shell_rc.write_bytes(original)
        self.run_setup("--no-shell", "--dry-run")
        self.assertFalse(self.bin_dir.exists())
        self.assertEqual(self.shell_rc.read_bytes(), original)

        self.run_setup("--no-shell")
        self.assertEqual(self.shell_rc.read_bytes(), original)
        self.assertTrue((self.bin_dir / "codex-desktop-switch").is_file())
        self.assertTrue((self.codex_home / "duckcoding.provider.toml").is_file())
        config = tomllib.loads((self.codex_home / "config.toml").read_text())
        self.assertTrue(config["features"]["memories"])

    def test_no_shell_does_not_create_missing_shell_rc(self):
        self.shell_rc.unlink()
        self.run_setup("--no-shell")
        self.assertFalse(self.shell_rc.exists())

    def test_preserve_settings_adopts_local_linux_runtime_and_custom_overlays(self):
        self.run_setup("--no-shell")
        merger = self.bin_dir / "codex_config_merge.py"
        legacy = merger.read_bytes().replace(
            b"    with exclusive_lock(lock_path):\n",
            b'    with lock_path.open("r+") as lock_file:\n'
            b"        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)\n",
        )
        files = {
            self.codex_home / "config.toml": (
                b'# Keep the active config\r\nmodel_provider = "openai"\r\n'
                b'model = "gpt-6.2-sol"\r\nmodel_reasoning_effort = "high"\r\n'
            ),
            self.codex_home / "openai.provider.toml": (
                b'# Preferred model\nmodel_provider = "openai"\n'
                b'model = "gpt-6-sol"\nmodel_reasoning_effort = "high"\n'
            ),
            self.codex_home / "duckcoding.provider.toml": (
                b'model_provider = "duckcoding"\nmodel = "gpt-6-sol"\n'
                b'model_reasoning_effort = "high"\n\n[model_providers.duckcoding]\n'
                b'name = "Custom Duck"\nbase_url = "https://custom.example.invalid/v1"\n'
                b'wire_api = "responses"\nenv_key = "MY_DUCK_KEY"\n'
            ),
            self.codex_home / "shared.config.toml": (
                b"# Keep my preferences\n[features]\nmemories = false\n"
            ),
            self.shell_rc: b"\xff invalid UTF-8 profile\n",
            merger: legacy,
        }
        for target, content in files.items():
            target.write_bytes(content)
        (self.codex_home / "config.toml").chmod(0o400)
        original_stats = {target: target.stat() for target in files}

        for extra in (("--dry-run",), ()):
            result = self.run_setup("--no-shell", "--preserve-settings", *extra)
            self.assertNotIn("Install or update:", result.stdout)
            for target, content in files.items():
                with self.subTest(extra=extra, target=target.name):
                    self.assertEqual(target.read_bytes(), content)
                    after = target.stat()
                    self.assertEqual(after.st_ino, original_stats[target].st_ino)
                    self.assertEqual(after.st_mtime_ns, original_stats[target].st_mtime_ns)
                    self.assertEqual(after.st_mode, original_stats[target].st_mode)

    def test_preserve_settings_reports_and_installs_only_missing_files(self):
        config = self.codex_home / "config.toml"
        original = config.read_bytes()
        dry_run = self.run_setup("--no-shell", "--preserve-settings", "--dry-run")
        self.assertEqual(dry_run.stdout.count("Install or update:"), 7)
        self.assertNotIn(f"Install or update: {config}", dry_run.stdout)
        self.assertFalse(self.bin_dir.exists())
        self.assertEqual(
            sorted(p.name for p in self.codex_home.iterdir()),
            ["config.toml", "state_5.sqlite"],
        )

        self.run_setup("--no-shell", "--preserve-settings")
        self.assertEqual(config.read_bytes(), original)
        self.assertTrue((self.bin_dir / "codex-desktop-switch").is_file())
        self.assertTrue((self.codex_home / "duckcoding.provider.toml").is_file())
        self.assertFalse((self.codex_home / "config.toml.switch.lock").exists())

    def test_preserve_settings_creates_an_openai_config_if_missing(self):
        config = self.codex_home / "config.toml"
        config.unlink()
        result = self.run_setup("--no-shell", "--preserve-settings", "--model", "custom-model")
        self.assertIn(f"Install or update: {config}", result.stdout)
        active = tomllib.loads(config.read_text())
        self.assertEqual(active["model_provider"], "openai")
        self.assertEqual(active["model"], "custom-model")
        self.assertEqual(stat.S_IMODE(config.stat().st_mode), 0o600)

    def test_preserve_settings_rejects_unsafe_paths_before_installing(self):
        for name in ("config.toml", "openai.provider.toml", "shared.config.toml", "duckcoding.provider.toml"):
            with self.subTest(name=name):
                path = self.codex_home / name
                original = path.read_bytes() if path.exists() else None
                path.unlink(missing_ok=True)
                destination = self.home / "elsewhere"
                path.symlink_to(destination)
                rejected = self.run_setup("--no-shell", "--preserve-settings", check=False)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn("symlink", rejected.stderr.lower())
                self.assertFalse(self.bin_dir.exists())
                self.assertFalse(destination.exists())
                path.unlink()
                if original is not None:
                    path.write_bytes(original)

        self.bin_dir.parent.mkdir()
        self.bin_dir.symlink_to(self.home / "unknown-bin", target_is_directory=True)
        rejected = self.run_setup("--no-shell", "--preserve-settings", "--dry-run", check=False)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("symlink", rejected.stderr.lower())
        self.assertFalse((self.codex_home / "openai.provider.toml").exists())

    def test_preserve_settings_rejects_invalid_runtime_or_overlays(self):
        self.run_setup("--no-shell")
        switcher = self.bin_dir / "codex-switch"
        merger = self.bin_dir / "codex_config_merge.py"
        config = self.codex_home / "config.toml"
        duck = self.codex_home / "duckcoding.provider.toml"
        shared = self.codex_home / "shared.config.toml"
        cases = (
            (switcher, switcher.read_bytes(), 0o644),
            (switcher, b"#!/bin/bash\nif then\n", 0o755),
            (switcher, switcher.read_bytes(), 0o777),
            (merger, b"def missing_colon()\n    pass\n", 0o755),
            (config, b'model_provider = "openai\n', 0o600),
            (duck, b'model_provider = "openai"\n', 0o600),
            (duck, duck.read_bytes().replace(b"DUCKCODING_API_KEY", b"1INVALID"), 0o600),
            (shared, b'model_provider = "openai"\n', 0o600),
        )
        for target, content, mode in cases:
            with self.subTest(target=target.name, mode=mode, content=content[:40]):
                original = target.read_bytes()
                original_mode = stat.S_IMODE(target.stat().st_mode)
                target.write_bytes(content)
                target.chmod(mode)
                rejected = self.run_setup("--no-shell", "--preserve-settings", "--dry-run", check=False)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn(target.name, rejected.stderr)
                self.assertNotIn("Install or update:", rejected.stdout)
                self.assertEqual(target.read_bytes(), content)
                target.write_bytes(original)
                target.chmod(original_mode)

    def test_preserve_settings_requires_linux_no_shell_and_disallows_replace(self):
        for options in ((), ("--no-shell", "--replace"), ("--no-shell", "--platform", "windows")):
            with self.subTest(options=options):
                rejected = self.run_setup("--preserve-settings", *options, check=False)
                self.assertEqual(rejected.returncode, 2)
                self.assertIn("--preserve-settings", rejected.stderr)
                self.assertFalse(self.bin_dir.exists())

    def test_no_shell_upgrades_and_backs_up_stock_legacy_desktop_runtime(self):
        legacy = (ROOT / "tests/fixtures/provider-desktop-switch-8323f77").read_bytes()
        self.bin_dir.mkdir(parents=True)
        runtime = self.bin_dir / "codex-desktop-switch"
        runtime.write_bytes(legacy)

        self.run_setup("--no-shell")
        self.assertEqual(runtime.read_bytes(), (SKILL / "scripts/codex-desktop-switch").read_bytes())
        backups = list(
            (self.codex_home / "provider-switch-backups").glob(
                "*/script/codex-desktop-switch"
            )
        )
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), legacy)

    def test_no_shell_requires_replace_for_customized_legacy_desktop_runtime(self):
        legacy = (ROOT / "tests/fixtures/provider-desktop-switch-8323f77").read_bytes()
        self.bin_dir.mkdir(parents=True)
        runtime = self.bin_dir / "codex-desktop-switch"
        customized = legacy + b"\n# local customization\n"
        runtime.write_bytes(customized)

        rejected = self.run_setup("--no-shell", check=False)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("--replace", rejected.stderr)
        self.assertEqual(runtime.read_bytes(), customized)
        self.assertFalse((self.codex_home / "provider-switch-backups").exists())

    def test_invalid_environment_key_is_rejected(self):
        rejected = self.run_setup("--duck-env-key", "not-valid=value", check=False)
        self.assertEqual(rejected.returncode, 2)
        self.assertIn("valid environment variable name", rejected.stderr)
        self.assertFalse(self.bin_dir.exists())

    @unittest.skipUnless(Path("/bin/bash").is_file(), "bash is required")
    def test_bundled_shell_scripts_parse(self):
        for name in ("codex-switch", "codex-desktop-switch"):
            subprocess.run(
                ["/bin/bash", "-n", str(SKILL / "scripts" / name)],
                check=True,
            )


@unittest.skipUnless(
    sys.version_info >= (3, 11) and tomllib is not None,
    "provider switcher needs Python 3.11+",
)
class WindowsProviderSwitchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="windows provider switch test ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.codex_home = self.home / ".codex"
        self.bin_dir = self.codex_home / "bin"
        self.shell_rc = self.home / "Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1"
        self.codex_home.mkdir(parents=True)
        self.shell_rc.parent.mkdir(parents=True)
        self.shell_rc.write_text("# existing PowerShell setup\n", encoding="utf-8")
        (self.codex_home / "config.toml").write_text(
            'model_provider = "openai"\n'
            'desktop_notification = true\n\n'
            "[features]\n"
            "existing_feature = true\n\n"
            '[projects."D:\\\\example"]\n'
            'trust_level = "trusted"\n',
            encoding="utf-8",
        )

    def run_setup(self, *extra, check=True):
        return subprocess.run(
            [
                sys.executable,
                str(SETUP),
                "--platform",
                "windows",
                "--codex-home",
                str(self.codex_home),
                "--bin-dir",
                str(self.bin_dir),
                "--shell-rc",
                str(self.shell_rc),
                *extra,
            ],
            check=check,
            text=True,
            capture_output=True,
        )

    def test_windows_setup_is_incremental_and_repeatable(self):
        dry_run = self.run_setup("--dry-run")
        self.assertIn("Merge shared memory settings", dry_run.stdout)
        self.assertFalse(self.bin_dir.exists())

        self.run_setup()
        runtime = self.codex_home / "provider-switch/windows"
        for name in (
            "codex-desktop-switch.ps1",
            "codex_config_merge.py",
            "set-duckcoding-key.ps1",
        ):
            self.assertTrue((runtime / name).is_file())
        for name in ("codexdesktopduck.cmd", "codexdesktopgpt.cmd", "codexduckkey.cmd"):
            self.assertTrue((self.bin_dir / name).is_file())

        profile = self.shell_rc.read_text(encoding="utf-8")
        self.assertEqual(profile.count("# codex-provider-switch:windows:start"), 1)
        self.assertIn("function codexdesktopduck", profile)
        config = tomllib.loads((self.codex_home / "config.toml").read_text())
        self.assertEqual(config["model_provider"], "openai")
        self.assertTrue(config["desktop_notification"])
        self.assertTrue(config["features"]["existing_feature"])
        self.assertTrue(config["features"]["memories"])
        self.assertTrue(config["memories"]["generate_memories"])
        self.assertTrue(config["memories"]["use_memories"])

        merger = runtime / "codex_config_merge.py"
        config_path = self.codex_home / "config.toml"
        subprocess.run(
            [
                sys.executable,
                str(merger),
                str(config_path),
                str(self.codex_home / "duckcoding.provider.toml"),
                str(self.codex_home / "shared.config.toml"),
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        duck = tomllib.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(duck["model_provider"], "duckcoding")
        self.assertTrue(duck["features"]["memories"])
        subprocess.run(
            [
                sys.executable,
                str(merger),
                str(config_path),
                str(self.codex_home / "openai.provider.toml"),
                str(self.codex_home / "shared.config.toml"),
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        openai = tomllib.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(openai["model_provider"], "openai")
        self.assertEqual(openai["projects"]["D:\\example"]["trust_level"], "trusted")

        backup_root = self.codex_home / "provider-switch-backups"
        backup_count = len(list(backup_root.iterdir())) if backup_root.exists() else 0
        repeated = self.run_setup()
        self.assertNotIn("Backup preserved", repeated.stdout)
        self.assertEqual(
            len(list(backup_root.iterdir())) if backup_root.exists() else 0,
            backup_count,
        )

    def test_windows_conflicting_functions_and_aliases_require_manual_rename(self):
        for custom in (
            "function codexdesktopduck { Write-Output '{' }\n"
            "function unrelated { Write-Output '}' }\n",
            "function codexdesktopgpt { Write-Output old }; "
            "function unrelated { Write-Output keep }\n",
            "Set-Alias -Name codexdesktopgpt -Value OldCommand; $unrelated = 'keep'\n",
        ):
            original = (
                "# codex-provider-switch:windows:start\n"
                "function codexgpt { Write-Output legacy }\n"
                "# codex-provider-switch:windows:end\n"
                + custom
            )
            for options in ((), ("--replace",)):
                with self.subTest(custom=custom, options=options):
                    self.shell_rc.write_text(original, encoding="utf-8")
                    rejected = self.run_setup(*options, check=False)
                    self.assertEqual(rejected.returncode, 1)
                    self.assertIn("rename", rejected.stderr.lower())
                    self.assertEqual(self.shell_rc.read_text(encoding="utf-8"), original)

    def test_windows_managed_block_renames_desktop_functions_and_preserves_cli(self):
        cli_template = (ROOT / "templates/powershell.ps1").read_text(encoding="utf-8")
        self.shell_rc.write_text(
            cli_template
            + "\n# codex-provider-switch:windows:start\n"
            + "function codexgpt { Write-Output old-desktop }\n"
            + "function codexduck { Write-Output old-desktop }\n"
            + "# codex-provider-switch:windows:end\n",
            encoding="utf-8",
        )
        self.bin_dir.mkdir()
        old_shim = self.bin_dir / "codexgpt.cmd"
        old_shim.write_bytes(b"unmanaged legacy shim")
        self.run_setup()
        updated = self.shell_rc.read_text(encoding="utf-8")
        self.assertTrue(updated.startswith(cli_template))
        self.assertNotIn("old-desktop", updated)
        self.assertIn("function codexdesktopgpt ", updated)
        self.assertIn("function codexdesktopduck ", updated)
        self.assertEqual(old_shim.read_bytes(), b"unmanaged legacy shim")

    def test_windows_install_after_unmanaged_cli_functions(self):
        cli_template = (ROOT / "templates/powershell.ps1").read_text(encoding="utf-8")
        self.shell_rc.write_text(cli_template, encoding="utf-8")
        self.run_setup()
        self.assertTrue(
            self.shell_rc.read_text(encoding="utf-8").startswith(cli_template)
        )

    def test_windows_managed_block_does_not_hide_unmanaged_desktop_function(self):
        original = (
            "function codexdesktopgpt { Write-Output custom }\n"
            "# codex-provider-switch:windows:start\n"
            "function codexgpt { Write-Output old-desktop }\n"
            "# codex-provider-switch:windows:end\n"
        )
        self.shell_rc.write_text(original, encoding="utf-8")
        result = self.run_setup(check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.shell_rc.read_text(encoding="utf-8"), original)

    def test_windows_no_shell_does_not_read_or_modify_profile(self):
        original = b"\xff invalid UTF-8 PowerShell profile"
        self.shell_rc.write_bytes(original)
        self.run_setup("--no-shell")
        self.assertEqual(self.shell_rc.read_bytes(), original)
        self.assertTrue((self.bin_dir / "codexdesktopduck.cmd").is_file())
        self.assertTrue((self.codex_home / "shared.config.toml").is_file())

    def test_windows_utf16_profile_encoding_is_preserved(self):
        self.shell_rc.write_text(
            "# Windows PowerShell profile\n$example = '保留'\n", encoding="utf-16"
        )
        self.run_setup()
        raw = self.shell_rc.read_bytes()
        self.assertTrue(raw.startswith((b"\xff\xfe", b"\xfe\xff")))
        profile = raw.decode("utf-16")
        self.assertIn("$example = '保留'", profile)
        self.assertIn("function codexdesktopduck", profile)

    def test_windows_desktop_script_uses_verified_tree_fallback(self):
        script = (SKILL / "scripts/codex-desktop-switch.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn("Get-DescendantProcessIds", script)
        self.assertIn("Codex remained in the tray", script)
        self.assertIn("Stop-Process -Id $descendantIds", script)
        self.assertNotIn("Stop-Process -Name", script)

        if os.name == "nt":
            environment = os.environ.copy()
            environment["CODEX_TEST_SCRIPT"] = str(
                SKILL / "scripts/codex-desktop-switch.ps1"
            )
            parser = subprocess.run(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-Command",
                    "$errors=$null; [void][Management.Automation.Language.Parser]::ParseFile($env:CODEX_TEST_SCRIPT,[ref]$null,[ref]$errors); if($errors.Count){$errors | Out-String | Write-Error; exit 1}",
                ],
                check=False,
                text=True,
                capture_output=True,
                env=environment,
            )
            self.assertEqual(parser.returncode, 0, parser.stderr)

    def test_linux_setup_generation_remains_available(self):
        linux_home = self.home / "linux-home"
        linux_codex_home = linux_home / ".codex"
        linux_codex_home.mkdir(parents=True)
        linux_shell_rc = linux_home / ".bashrc"
        completed = subprocess.run(
            [
                sys.executable,
                str(SETUP),
                "--platform",
                "linux",
                "--codex-home",
                str(linux_codex_home),
                "--bin-dir",
                str(linux_home / ".local/libexec"),
                "--shell-rc",
                str(linux_shell_rc),
            ],
            check=False,
            text=True,
            capture_output=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue((linux_home / ".local/libexec/codex-switch").is_file())
        self.assertIn("codexdesktopduck()", linux_shell_rc.read_text(encoding="utf-8"))
        linux_config = tomllib.loads(
            (linux_codex_home / "config.toml").read_text(encoding="utf-8")
        )
        self.assertTrue(linux_config["features"]["memories"])


if __name__ == "__main__":
    unittest.main()

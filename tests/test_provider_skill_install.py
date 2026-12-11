import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "provider-switch"
spec = importlib.util.spec_from_file_location("provider_skill_install", SKILL / "install.py")
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="standalone provider skill test ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "profile"

    def run_install(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            install.install(self.home, **kwargs)

    def test_install_repeat_preserves_global_rules_and_other_skills(self):
        self.home.mkdir()
        rules = self.home / "AGENTS.md"
        rules.write_text("Personal global rules\n")
        other = self.home / "skills/other/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_text("Unrelated skill")
        self.run_install()
        self.run_install()
        self.assertEqual(rules.read_text(), "Personal global rules\n")
        self.assertEqual(other.read_text(), "Unrelated skill")
        self.assertFalse((self.home / "skill-backups").exists())

    def test_conflict_requires_replace_and_backs_up_before_update(self):
        self.run_install()
        target = self.home / "skills/codex-provider-switch/SKILL.md"
        target.write_text("Personal provider guidance")
        with self.assertRaises(ValueError):
            self.run_install()
        self.run_install(replace=True, dry_run=True)
        self.assertEqual(target.read_text(), "Personal provider guidance")
        self.run_install(replace=True)
        saved = list((self.home / "skill-backups").glob("*/codex-provider-switch/SKILL.md"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].read_text(), "Personal provider guidance")
        self.assertEqual(install.snapshot(target.parent), install.payload())

    def test_dry_run_writes_nothing(self):
        self.run_install(dry_run=True)
        self.assertFalse(self.home.exists())

    def test_runtime_preflight_failure_does_not_install_skill(self):
        profile = self.home / "profile.ps1"
        profile.parent.mkdir()
        profile.write_text("function codexdesktopduck { Write-Output existing }\n")
        result = subprocess.run([sys.executable, str(install.ROOT / "install.py"), "--codex-home", str(self.home / ".codex"), "--with-provider-switch", "--provider-platform", "windows", "--provider-shell-rc", str(profile)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.home / ".codex/skills").exists())
        self.assertEqual(profile.read_text(), "function codexdesktopduck { Write-Output existing }\n")

    def test_provider_switch_skill_resources_roundtrip(self):
        self.run_install()
        destination = self.home / "skills/codex-provider-switch"
        self.assertEqual(install.payload(), install.snapshot(destination))
        self.assertTrue((destination / "agents/openai.yaml").is_file())
        for name in (
            "codex-switch",
            "codex-desktop-switch",
            "codex-desktop-switch.ps1",
            "codex_config_merge.py",
            "codex_env.py",
            "codexdesktopduck.cmd",
            "codexdesktopgpt.cmd",
            "codexduckkey.cmd",
            "set-duckcoding-key.ps1",
            "setup.py",
        ):
            self.assertTrue((destination / "scripts" / name).is_file())

    @unittest.skipUnless(sys.version_info >= (3, 11), "provider setup needs Python 3.11+")
    def test_one_command_windows_skill_and_switch_install(self):
        profile = self.home / "Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1"
        bin_dir = self.home / ".codex/bin"
        completed = subprocess.run(
            [
                sys.executable,
                str(install.ROOT / "install.py"),
                "--codex-home",
                str(self.home / ".codex"),
                "--with-provider-switch",
                "--provider-platform",
                "windows",
                "--provider-bin-dir",
                str(bin_dir),
                "--provider-shell-rc",
                str(profile),
            ],
            check=False,
            text=True,
            capture_output=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(
            (self.home / ".codex/skills/codex-provider-switch/SKILL.md").is_file()
        )
        self.assertTrue((bin_dir / "codexdesktopduck.cmd").is_file())
        self.assertIn("function codexdesktopgpt", profile.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('configure', PACKAGE / 'configure.py')
deploy = importlib.util.module_from_spec(spec)
with patch.object(sys, 'path', [str(PACKAGE), *sys.path]):
    spec.loader.exec_module(deploy)


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ai-cli-tests-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'user with spaces'
        self.root.mkdir()
        self.rc = self.root / '.bashrc'
        self.rc.write_text('export KEEP_ME=yes\n')
        self.settings = self.root / '.claude/settings.json'
        self.settings.parent.mkdir()
        self.settings.write_text(json.dumps({'env': {'ANTHROPIC_AUTH_TOKEN': 'old-claude', 'KEEP_ENV': 'yes'}, 'permissions': {'allow': ['Read']}}))
        self.legacy = self.root / '.codex/duckcoding-env.sh'
        self.legacy.parent.mkdir()
        self.legacy.write_text("export DUCKCODING_API_KEY='old-codex'\n")
        self.auth = self.root / '.codex/auth.json'
        self.auth.write_text('{"test":"unchanged"}')
        self.env_patch = patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': '', 'DUCKCODING_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': ''})
        self.env_patch.start()
        os.environ.pop('CODEX_HOME', None)
        self.addCleanup(self.env_patch.stop)

    def configure(self, shell='bash', **kwargs):
        profile = self.rc if shell == 'bash' else self.root / 'PowerShell/Microsoft.PowerShell_profile.ps1'
        with contextlib.redirect_stdout(io.StringIO()):
            plan = deploy.prepare(self.root, shell, profile, non_interactive=True, **kwargs)
            deploy.commit(plan)
        return profile

    def test_migration_repeat_and_auth(self):
        self.configure()
        text = self.rc.read_text()
        self.assertIn('old-codex', text)
        self.assertIn('old-claude', text)
        self.assertEqual(json.loads(self.settings.read_text()), {'env': {'KEEP_ENV': 'yes'}, 'permissions': {'allow': ['Read']}})
        self.assertNotIn('old-codex', self.legacy.read_text())
        self.assertTrue(list(self.legacy.parent.glob('duckcoding-env.sh.bak.*')))
        self.configure()
        self.assertEqual(text, self.rc.read_text())
        self.assertEqual(self.auth.read_text(), '{"test":"unchanged"}')
        import tomllib
        config = tomllib.loads((self.root / '.codex/config.toml').read_text())
        self.assertEqual(config['model'], 'gpt-6.1-sol')
        self.assertEqual(config['model_reasoning_effort'], 'high')
        self.assertEqual(self.rc.stat().st_mode & 0o777, 0o600)

    def test_shell_routing_and_arguments(self):
        key = "test-'quoted $value $(false) ; & key"
        self.configure(codex_key=key, claude_key='test-claude')
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        mock = '#!/usr/bin/env python3\nimport os,sys,json\nprint(json.dumps({"args":sys.argv[1:],"key":os.environ.get("DUCKCODING_API_KEY"),"home":os.environ.get("CODEX_HOME"),"openai":os.environ.get("OPENAI_API_KEY"),"token":os.environ.get("ANTHROPIC_AUTH_TOKEN"),"conflict":os.environ.get("ANTHROPIC_API_KEY")}))\n'
        for name in ('codex', 'claude'):
            path = bin_dir / name
            path.write_text(mock)
            path.chmod(0o700)
        env = dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH'], OPENAI_API_KEY='keep-me', ANTHROPIC_API_KEY='conflict')
        commands = 'source "$1"; source "$1"; codexgpt exec "two words"; codexduck exec "duck prompt"; codex --version; claude -p "a prompt"; test "$OPENAI_API_KEY" = keep-me'
        result = subprocess.run(['bash', '-c', commands, 'test', str(self.rc)], env=env, text=True, capture_output=True, check=True)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 4)
        # codex 与 codexgpt 一样始终走订阅；codexduck 走 DuckCoding，且共用同一个 CODEX_HOME。
        for row in (rows[0], rows[2]):
            self.assertEqual(row['args'][:4], ['-c', 'model_provider="openai"', '-c', 'forced_login_method="chatgpt"'])
        self.assertEqual(rows[0]['args'][-2:], ['exec', 'two words'])
        self.assertEqual(rows[1]['args'][:2], ['-c', 'model_provider="duckcoding"'])
        self.assertIn('base_url="https://api.duckcoding.ai/v1"', rows[1]['args'][3])
        self.assertEqual(rows[1]['args'][4:], ['--model', 'gpt-6.1-sol', '-c', 'model_reasoning_effort=high', 'exec', 'duck prompt'])
        for row in rows[:3]:
            self.assertIsNone(row['openai'])
            self.assertIsNone(row['home'])
            self.assertEqual(row['key'], key)
        self.assertEqual(rows[3]['args'], ['-p', 'a prompt'])
        self.assertEqual(rows[3]['token'], 'test-claude')
        self.assertIsNone(rows[3]['conflict'])
        fail = subprocess.run(['bash', '-c', 'source "$1"; unset DUCKCODING_API_KEY; codexduck', 'test', str(self.rc)], env=env, capture_output=True)
        # 旧版本留下的 cxg / cxd 在重新加载后应被清除，且不再定义。
        gone = subprocess.run(['bash', '-c', 'cxg() { :; }; alias cxd=true; source "$1"; ! type cxg cxd', 'test', str(self.rc)], env=env, capture_output=True)
        self.assertEqual(gone.returncode, 0)
        self.assertEqual(fail.returncode, 1)
        self.assertFalse(fail.stdout)

    def test_preserve_settings_keeps_an_existing_cli_block(self):
        original = (
            b'export KEEP_ME=yes\n'
            b'# codex-provider-switch:start\n'
            b'codexduck() { /my/bin/codex-desktop-switch duck "$@"; }\n'
            b'# codex-provider-switch:end\n'
            b'# >>> AI CLI >>>\n'
            b'export DUCKCODING_API_KEY=only-copy-of-key\n'
            b'export ANTHROPIC_AUTH_TOKEN=only-copy-of-token\n'
            b'codex() { codexduck "$@"; }\n'
            b'# <<< AI CLI <<<\n'
        )
        self.rc.write_bytes(original)
        command = ['bash', str(PACKAGE / 'setup-linux.sh'), '--preserve-settings',
                   '--skip-install', '--non-interactive']
        result = subprocess.run(command, env=dict(os.environ, HOME=str(self.root)),
                                text=True, capture_output=True, check=True)
        self.assertNotIn('only-copy-of', result.stdout)
        self.assertEqual(self.rc.read_bytes(),
                         original.replace(b'codexduck() { /my/bin', b'codexdesktopduck() { /my/bin'))

    def test_preserve_settings_updates_only_the_shell_block(self):
        home = self.root / '.codex'
        protected = {
            home / 'config.toml': b'model = "personal-openai"\r\nmodel_reasoning_effort = "xhigh"\r\nmodel_provider = "openai"\r\n',
            home / 'openai.provider.toml': b'model = "older-openai"\nmodel_reasoning_effort = "low"\n',
            home / 'duckcoding.provider.toml': (
                b'model = "personal-duck"\nmodel_reasoning_effort = "medium"\n'
                b'[model_providers.duckcoding]\nname = "DuckCoding"\n'
                b'base_url = "https://example.invalid/custom/v1"\n'
                b'wire_api = "responses"\nenv_key = "CUSTOM_DUCK_KEY"\n'
            ),
            home / 'shared.config.toml': b'[features]\nmemories = true\n',
            home / '.env': b'CUSTOM_DUCK_KEY=private-fixture-key\n',
            self.settings: b'{ "model": "opus", "env": {"ANTHROPIC_AUTH_TOKEN": "private-claude"} }\n',
            self.settings.parent / '.credentials.json': b'{"test":"claude-auth"}\n',
            self.auth: self.auth.read_bytes(),
            self.legacy: self.legacy.read_bytes(),
        }
        for path, value in protected.items():
            path.write_bytes(value)
        (home / '.env').chmod(0o600)
        original = (
            b'export KEEP_ME=yes\n'
            b'# codex-provider-switch:start\n'
            b'codexduck() { /my/bin/codex-desktop-switch duck "$@"; }\n'
            b'# codex-provider-switch:end\n'
        )
        self.rc.write_bytes(original)
        command = ['bash', str(PACKAGE / 'setup-linux.sh'), '--preserve-settings',
                   '--skip-install', '--non-interactive']
        env = dict(os.environ, HOME=str(self.root))
        first = subprocess.run(command, env=env, text=True, capture_output=True)
        self.assertEqual(first.returncode, 0, first.stderr)
        installed = self.rc.read_bytes()
        subprocess.run(command, env=env, text=True, capture_output=True, check=True)
        self.assertEqual(self.rc.read_bytes(), installed)
        backup, = self.root.glob('.bashrc.bak.*')
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.root.rglob('*.bak.*')), [backup])
        self.assertNotIn(b'private-fixture-key', installed)
        self.assertNotIn(b'private-claude', installed)

        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        for name in ('codex', 'claude'):
            executable = bin_dir / name
            executable.write_text(
                '#!/usr/bin/env python3\nimport json, os, sys\n'
                'print(json.dumps([sys.argv[1:], os.getenv("KEEP_ME"), '
                'os.getenv("OPENAI_API_KEY"), os.getenv("ANTHROPIC_API_KEY"), '
                'sys.stdin.read()]))\n'
            )
            executable.chmod(0o700)
        commands = (
            'source "$1"; source "$1"; type codexdesktopduck >/dev/null; '
            'codex --version; claude -p "a prompt"; '
            'printf piped | codexgpt exec "two words"; codexduck exec "duck prompt"'
        )
        env.update(PATH=str(bin_dir) + ':' + env['PATH'], OPENAI_API_KEY='existing-openai',
                   ANTHROPIC_API_KEY='existing-claude')
        result = subprocess.run(['bash', '-c', commands, 'test', str(self.rc)], env=env,
                                stdin=subprocess.DEVNULL, text=True, capture_output=True, check=True)
        plain, claude, openai, duck = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(plain, [['--version'], 'yes', 'existing-openai', 'existing-claude', ''])
        self.assertEqual(claude, [['-p', 'a prompt'], 'yes', 'existing-openai', 'existing-claude', ''])
        self.assertEqual(openai[0][-2:], ['exec', 'two words'])
        self.assertIn('model_provider="openai"', openai[0])
        self.assertIn('model="personal-openai"', openai[0])
        self.assertIn('model_reasoning_effort="xhigh"', openai[0])
        self.assertIsNone(openai[2])
        self.assertEqual(openai[4], 'piped')
        subprocess.run(['bash', '-ec', (
            'codex() { :; }; claude() { :; }; source "$1"; '
            'declare -F codex claude >/dev/null'
        ), 'test', str(self.rc)], env=env, text=True, capture_output=True, check=True)
        self.assertEqual(duck[0][-2:], ['exec', 'duck prompt'])
        self.assertIn('model_provider="duckcoding"', duck[0])
        self.assertIn('model="personal-duck"', duck[0])
        self.assertIn('model_reasoning_effort="medium"', duck[0])
        self.assertIn('model_providers.duckcoding.base_url="https://example.invalid/custom/v1"', duck[0])
        self.assertIn('model_providers.duckcoding.env_key="CUSTOM_DUCK_KEY"', duck[0])
        for path, value in protected.items():
            self.assertEqual(path.read_bytes(), value, path)
        self.assertEqual((home / '.env').stat().st_mode & 0o777, 0o600)

    def test_powershell_output(self):
        key = "test-a'b$variable;中文"
        profile = self.configure(shell='powershell', codex_key=key)
        self.assertTrue(profile.read_bytes().startswith(b'\xef\xbb\xbf'))
        text = deploy.read_text(profile)
        self.assertEqual(deploy.literal(text, 'DUCKCODING_API_KEY', 'powershell'), key)
        self.configure(shell='powershell')
        self.assertEqual(text, deploy.read_text(profile))
        self.assertNotIn('@@EXPORTS@@', text)

    def test_legacy_desktop_profile_is_migrated_without_redeploying_cli(self):
        original = (
            '# codex-provider-switch:start\n'
            'codexduck() { \'/bin with space/codex-desktop-switch\' duck "$@"; }\n'
            'codexgpt() { /my/bin/codex-desktop-switch openai "$@"; }\n'
            'codexduckcli() { /my/bin/codex-switch duck && command codex "$@"; }\n'
            '# codex-provider-switch:end\n'
            'export KEEP_ME=yes\n'
            '# >>> AI CLI >>>\ncodexgpt() { :; }\n# <<< AI CLI <<<\n'
        )
        self.rc.write_text(original)
        command = ['bash', str(PACKAGE / 'setup-linux.sh'), '--profile', str(self.rc),
                   '--migrate-desktop-shortcuts']
        preview = subprocess.run(command + ['--dry-run'], text=True, capture_output=True, check=True)
        self.assertIn('Migrate:', preview.stdout)
        self.assertEqual(self.rc.read_text(), original)
        self.assertFalse(list(self.root.glob('.bashrc.bak.*')))
        subprocess.run(command, text=True, capture_output=True, check=True)
        expected = original.replace('codexduck() {', 'codexdesktopduck() {', 1)
        expected = expected.replace('codexgpt() {', 'codexdesktopgpt() {', 1)
        self.assertEqual(self.rc.read_text(), expected)
        subprocess.run(command, text=True, capture_output=True, check=True)
        backup, = self.root.glob('.bashrc.bak.*')
        self.assertEqual(backup.read_text(), original)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.root / '.codex/config.toml').exists())

    def test_cli_setup_migrates_a_windows_provider_block_and_preserves_encoding(self):
        profile = self.root / 'PowerShell/Microsoft.PowerShell_profile.ps1'
        profile.parent.mkdir()
        profile.write_text(
            '# codex-provider-switch:windows:start\n'
            "function codexduck { & (Join-Path $codexProviderSwitchBin 'codexduck.cmd') @args }\n"
            '# codex-provider-switch:windows:end\n'
            'function Personal { Write-Output "保留" }\n',
            encoding='utf-16',
        )
        self.configure(shell='powershell')
        updated = profile.read_text(encoding='utf-16')
        self.assertIn('function codexdesktopduck { & (Join-Path', updated)
        self.assertIn('function codexduck {', updated)
        self.assertIn('function Personal { Write-Output "保留" }', updated)

    def test_legacy_migration_preserves_a_custom_command(self):
        original = (
            '# codex-provider-switch:start\n'
            'codexduck() { /my/bin/codex-desktop-switch duck "$@"; }\n'
            "alias codexdesktopduck='echo custom'\n"
            '# codex-provider-switch:end\n'
        )
        self.rc.write_text(original)
        with self.assertRaisesRegex(ValueError, 'codexdesktopduck'):
            self.configure()
        self.assertEqual(self.rc.read_text(), original)

    @unittest.skipUnless(os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh'), 'PowerShell runtime not available')
    def test_powershell_runtime(self):
        runtime = os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh')
        profile = self.configure(shell='powershell', codex_key='test-duck', claude_key='test-claude')
        # Pass source via stdin to avoid native command-line quoting differences.
        parse = '$t=$null; $e=$null; [void][System.Management.Automation.Language.Parser]::ParseInput([Console]::In.ReadToEnd(),[ref]$t,[ref]$e); if ($e.Count) { exit 1 }'
        for path in (PACKAGE / 'setup-windows.ps1', profile):
            subprocess.run([runtime, '-NoProfile', '-NonInteractive', '-Command', parse], input=deploy.read_text(path), text=True, check=True, capture_output=True)
        if os.name == 'nt':
            return  # Native Windows needs actual CLI shims; POSIX mock executables below.
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        mock = '#!/usr/bin/env python3\nimport os,sys,json\nprint(json.dumps({"args":sys.argv[1:],"home":os.environ.get("CODEX_HOME"),"openai":os.environ.get("OPENAI_API_KEY"),"token":os.environ.get("ANTHROPIC_AUTH_TOKEN")}))\nsys.exit(7 if "--fail" in sys.argv else 0)\n'
        for name in ('codex', 'claude'):
            path = bin_dir / name
            path.write_text(mock)
            path.chmod(0o700)
        quote = lambda text: "'" + str(text).replace("'", "''") + "'"
        command = (
            '. ' + quote(profile) + '; . ' + quote(profile) + '; '
            'codexgpt exec "two words"; codexduck exec "duck prompt"; '
            'codex --version; claude -p "a prompt"; '
            'codexduck --fail; if ($LASTEXITCODE -ne 7) { throw "Exit status lost" }; '
            'if ($env:OPENAI_API_KEY -ne "keep-me") { throw "Environment not restored" }; '
            'if ($env:CODEX_HOME -ne "original-home") { throw "Codex home not restored" }; '
            'exit 0')
        env = dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH'], OPENAI_API_KEY='keep-me', CODEX_HOME='original-home')
        result = subprocess.run([runtime, '-NoProfile', '-NonInteractive', '-Command', command], env=env, capture_output=True, text=True, check=True)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]['args'][-2:], ['exec', 'two words'])
        for row in (rows[0], rows[2]):
            self.assertIn('model_provider=openai', row['args'])
        for row in (rows[1], rows[4]):
            self.assertIn('model_provider=duckcoding', row['args'])
            self.assertIn('model_providers.duckcoding.base_url=https://api.duckcoding.ai/v1', row['args'])
            self.assertIn('gpt-6.1-sol', row['args'])
        for row in rows:
            self.assertEqual(row['home'], 'original-home')
        for row in (rows[0], rows[1], rows[2], rows[4]):
            self.assertIsNone(row['openai'])
        self.assertEqual(rows[3]['args'], ['-p', 'a prompt'])

    def test_validation_is_non_mutating(self):
        original = self.rc.read_bytes()
        self.settings.write_text('{invalid')
        with self.assertRaises(json.JSONDecodeError):
            self.configure()
        self.assertEqual(self.rc.read_bytes(), original)
        self.settings.write_text('{}')
        for kwargs in ({'codex_key': 'bad\nkey'}, {'codex_url': 'https://user:secret@example.org'},
                       {'codex_url': "https://example.org/v1'\"x"}, {'claude_url': 'https://example.org/$(id)'}):
            with self.assertRaises(ValueError):
                self.configure(**kwargs)
        self.assertEqual(self.rc.read_bytes(), original)
        self.rc.write_text(deploy.START + '\n')
        with self.assertRaises(ValueError):
            self.configure()

    def test_custom_config_preserved(self):
        self.configure(codex_url='https://example.org/v1', claude_url='https://example.org', model='custom-model')
        text = self.rc.read_text()
        self.assertIn('base_url="https://example.org/v1"', text)
        self.assertIn("export DUCKCODING_CODEX_MODEL='custom-model'", text)
        self.configure()
        self.assertEqual(text, self.rc.read_text())
        ps = self.configure(shell='powershell', codex_url='https://example.org/v1', model='custom-model')
        self.configure(shell='powershell')
        self.assertIn('model_providers.duckcoding.base_url=https://example.org/v1', deploy.read_text(ps))

    def test_custom_codex_home_owns_its_config_and_legacy_credentials(self):
        alternate = self.root / 'selected Codex config'
        alternate.mkdir()
        default_config = self.root / '.codex/config.toml'
        default_config.write_text('model = "personal-model"\n')
        settings = alternate / 'config.toml'
        settings.write_text('# [Personal defaults]\nmodel = "custom"\n'
                            'model_reasoning_effort = "low"\n\n[features]\nmemories = true\n')
        legacy = alternate / 'duckcoding-env.sh'
        legacy.write_text("export DUCKCODING_API_KEY='alternate-test-key'\n")
        with patch.dict(os.environ, {'CODEX_HOME': str(alternate)}):
            self.configure()
        self.assertIn('alternate-test-key', self.rc.read_text())
        self.assertNotIn('old-codex', self.rc.read_text())
        self.assertNotIn('alternate-test-key', legacy.read_text())
        self.assertIn('old-codex', self.legacy.read_text())
        self.assertEqual(default_config.read_text(), 'model = "personal-model"\n')
        import tomllib
        updated = tomllib.loads(settings.read_text())
        self.assertEqual(updated['model'], 'gpt-6.1-sol')
        self.assertEqual(updated['model_reasoning_effort'], 'high')
        self.assertTrue(updated['features']['memories'])
        self.assertIn('# [Personal defaults]', settings.read_text())

    def test_rollback(self):
        original = self.rc.read_bytes()
        replacement = os.replace
        count = 0
        def fail_second(src, dst):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError('simulated disk error')
            return replacement(src, dst)
        with patch.object(deploy.os, 'replace', side_effect=fail_second):
            with self.assertRaises(OSError):
                self.configure()
        self.assertEqual(original, self.rc.read_bytes())
        self.assertIn('old-claude', self.settings.read_text())

    @unittest.skipUnless(shutil.which('codex'), 'Codex CLI not installed')
    def test_real_codex_config_parser(self):
        self.configure(codex_key='fake-test-key')
        home = self.root / 'codex-home'
        home.mkdir()
        env = dict(os.environ, CODEX_HOME=str(home))
        for command in ('codexduck features list', 'codexgpt features list'):
            result = subprocess.run(['bash', '-c', 'source "$1"; ' + command, 'test', str(self.rc)], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)

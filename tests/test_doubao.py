"""Doubao installation via the real setup entry points, using offline CLI stubs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PWSH = os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh')


@unittest.skipIf(os.name == 'nt', 'POSIX CLI stubs')
class DoubaoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='doubao setup ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.env = dict(HOME=tmp.name, PATH=f'{self.bin}:/usr/bin:/bin',
                        DUCKCODING_API_KEY='test-private', ANTHROPIC_AUTH_TOKEN='test-private')
        self.calls = self.home / 'npm.log'
        self.stub('node', 'echo v22.1.0')
        self.stub('npm', r'''
printf '%s\n' "$*" >> "$HOME/npm.log"
case "$*" in
    *'@bytedance/doubao-cli@'*)
        test -z "$DUCKCODING_API_KEY$ANTHROPIC_AUTH_TOKEN" || exit 9
        printf '%s\n' '#!/bin/sh' 'echo "$*" >> "$HOME/probe.log"' \
            'test "$*" = --version && echo "doubao 2.40.2"' > "$HOME/.local/bin/doubao"
        chmod +x "$HOME/.local/bin/doubao"
        ;;
esac
''')

    def stub(self, name, body):
        command = self.bin / name
        command.write_text('#!/bin/sh\n' + body + '\n')
        command.chmod(0o700)

    def invoke(self, *args, code=0, windows=False):
        command = [PWSH, '-NoProfile', '-NonInteractive', '-File', './setup-windows.ps1'] if windows else [
            'bash', 'setup-linux.sh']
        result = subprocess.run([*command, *args], cwd=ROOT, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn('test-private', result.stdout + result.stderr)
        return result.stdout

    def test_standalone_no_profile_or_login(self):
        profile = self.home / '.bashrc'
        profile.write_text('user configuration\n')
        args = ['--tools', 'doubao']
        preview = json.loads(self.invoke(*args, '--dry-run', '--json'))
        self.assertEqual(preview['missing'], ['doubao'])
        self.assertFalse(self.calls.exists())
        self.invoke(*args, '--install')
        self.invoke(*args, '--install')
        self.assertEqual(self.calls.read_text().count('\n'), 1)
        self.assertIn('@bytedance/doubao-cli@2.40.2', self.calls.read_text())
        self.assertNotIn('@openai', self.calls.read_text())
        self.assertNotIn('@anthropic-ai', self.calls.read_text())
        self.assertNotIn('@larksuite', self.calls.read_text())
        self.assertEqual(json.loads(self.invoke(*args, '--doctor', '--json'))['status'], 'ready')
        self.assertEqual((self.home / 'probe.log').read_text(), '--version\n')
        self.assertEqual(profile.read_text(), 'user configuration\n')
        self.assertFalse((self.home / '.codex').exists())
        self.assertFalse((self.home / '.claude').exists())

    def test_combined_opt_in_and_status(self):
        self.stub('codex', 'exit 0')
        self.stub('claude', 'exit 0')
        self.invoke('--non-interactive')
        self.assertNotIn('doubao', self.calls.read_text())
        self.invoke('--doctor')
        args = ['--with-doubao']
        before = json.loads(self.invoke(*args, '--doctor', '--json', code=1))
        self.assertEqual(before['missing'], ['doubao'])
        self.invoke(*args, '--non-interactive')
        self.assertEqual(self.calls.read_text().count('@bytedance/doubao-cli@'), 1)
        self.assertEqual(json.loads(self.invoke(*args, '--doctor', '--json'))['status'], 'ready')
        status = subprocess.check_output(['bash', '-ec', 'source ~/.bashrc; ai-status'],
                                         env=self.env, text=True)
        self.assertIn('doubao: on PATH', status)
        self.assertNotIn('test-private', status)

    def test_conflicts_and_broken_shim(self):
        for conflict in (['--tools', 'doubao', '--install'], ['--skip-install'],
                         ['--migrate-desktop-shortcuts']):
            self.invoke('--with-doubao', *conflict, code=2)
        self.assertFalse(self.calls.exists())
        self.stub('npm', '''printf "#!/bin/sh\\nexit 1\\n" > "$HOME/.local/bin/doubao"
chmod +x "$HOME/.local/bin/doubao"''')
        self.invoke('--with-doubao', '--non-interactive', code=1)
        self.assertFalse((self.home / '.bashrc').exists())

    @unittest.skipUnless(PWSH, 'PowerShell runtime not available')
    def test_powershell_combined_install(self):
        (self.bin / 'python.exe').symlink_to(sys.executable)
        self.invoke('-WithDoubao', '-NonInteractive', windows=True)
        self.assertIn('@bytedance/doubao-cli@', self.calls.read_text())
        self.assertEqual((self.home / 'probe.log').read_text(), '--version\n')
        self.invoke('-Tools', 'doubao', '-Doctor', '-Json', windows=True)

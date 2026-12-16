"""Offline tests. No actual model calls, downloads, login or background services."""
import hashlib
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

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT), *sys.path]):
    import ai_task
    import optional_tools as tools

ALL = ','.join(tools.TOOLS)
PWSH = os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh')


class OptionalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='optional cli ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.env = dict(HOME=tmp.name, PATH=f'{self.bin}:/usr/bin:/bin', PYTHONDONTWRITEBYTECODE='1')
        self.setup = ['bash', 'setup-linux.sh']

    def stub(self, name, body):
        path = self.bin / name
        path.write_text('#!/usr/bin/env python3\n' + body)
        path.chmod(0o700)

    def invoke(self, *args, code=0, command=None, data=''):
        run = subprocess.run([*(command or self.setup), *args], cwd=ROOT, input=data,
                             text=True, capture_output=True, env=self.env)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return run.stdout

    def test_no_writes_or_credential_probes(self):
        self.stub('doubao', 'raise SystemExit(11)')
        rc = self.home / '.bashrc'
        rc.write_text('# >>> AI CLI >>>\nexport EXAMPLE=secret\n')
        before = list(self.home.rglob('*'))
        result = self.invoke('--tools', ALL, '--doctor', '--json', code=1)
        self.assertEqual(json.loads(result)['missing'], ['lark-cli', 'ai-coworker'])
        self.assertNotIn('secret', result)
        self.invoke('--tools', ALL, '--dry-run')
        self.assertEqual(before, list(self.home.rglob('*')))
        self.assertIn('secret', rc.read_text())

    def test_bad_selection_never_deploys_core(self):
        self.invoke('--tools', 'doubao,other', '--install', code=1)
        for args in [('--tools', ''),
                     ('--tools', 'doubao', '--skip-install', '--install'),
                     ('--tools', ALL, '--dry-run', '--install'), ('--tools', ALL)]:
            self.invoke(*args, code=2)
        self.assertFalse((self.home / '.bashrc').exists())

    def test_npm_missing_only_and_repeat(self):
        self.env['ANTHROPIC_AUTH_TOKEN'] = 'test-key'
        self.stub('node', 'print("v22.0.0")')
        self.stub('doubao', 'raise SystemExit(10)')
        self.stub('npm', '''import os, sys, pathlib
assert 'ANTHROPIC_AUTH_TOKEN' not in os.environ
root = pathlib.Path(os.environ['HOME'])
with (root / 'calls').open('a') as out:
    print(sys.argv[1:], file=out)
binpath = root / '.local/bin/lark-cli'
binpath.write_text('#!/bin/sh\\necho version\\n')
binpath.chmod(0o700)
''')
        args = ['--tools', 'doubao,lark-cli,lark-cli', '--install']
        self.invoke(*args)
        self.invoke(*args)
        calls = (self.home / 'calls').read_text()
        self.assertEqual(calls.count(tools.NPM['lark-cli']), 1)
        self.assertNotIn('doubao', calls)
        self.assertNotIn('anthropic', calls)
        self.assertIn('--prefix', calls)
        self.assertFalse((self.home / '.bashrc').exists())

    def test_failed_npm_does_not_configure_profile(self):
        self.stub('node', 'print("v22.0.0")')
        self.stub('npm', 'raise SystemExit(7)')
        self.invoke('--tools', 'doubao', '--install', code=1)
        self.assertFalse((self.home / '.bashrc').exists())

    def test_coworker_hash_and_no_overwrite(self):
        binary = self.bin / 'ai-coworker'
        blob = b'not executed'
        with patch.object(tools, 'coworker_path', return_value=binary), \
             patch.object(tools, 'coworker_platform', return_value='linux-amd64'), \
             patch.object(tools, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(blob)):
            with self.assertRaisesRegex(ValueError, 'checksum'):
                tools.install_coworker()
            self.assertEqual(list(self.bin.iterdir()), [])
            with patch.dict(tools.HASHES, {'linux-amd64': hashlib.sha256(blob).hexdigest()}):
                tools.install_coworker()
                self.assertTrue(os.access(binary, os.X_OK))
                binary.write_bytes(b'keep')
                with self.assertRaises(FileExistsError):
                    tools.install_coworker()
                self.assertEqual(binary.read_bytes(), b'keep')

    def test_unusable_npm_shim_is_reported(self):
        self.stub('node', 'print("v22.0.0")')
        self.stub('npm', """import os, pathlib
shim = pathlib.Path(os.environ['HOME']) / '.local/bin/doubao'
shim.write_text('#!/bin/sh\\nexit 1\\n')
shim.chmod(0o700)
""")
        self.invoke('--tools', 'doubao', '--install', code=1)

    def test_conflict_prevents_partial_install(self):
        (self.bin / 'ai-coworker').symlink_to('broken')
        self.invoke('--tools', ALL, '--doctor', '--json', code=3)
        self.invoke('--tools', ALL, '--install', code=1)
        self.assertTrue((self.bin / 'ai-coworker').is_symlink())

    def test_task_preview_and_refusals(self):
        for task in ai_task.TASKS:
            out = self.invoke(task, command=[sys.executable, 'ai_task.py'], data='private')
            self.assertIn('preview only', out)
            self.assertNotIn('private', out)
        run = [sys.executable, 'ai_task.py', 'logs', '--run']
        self.invoke(command=run, data='abc', code=2)
        for data in ('', 'a' * 65537, 'a\0b'):
            self.invoke('--provider', 'doubao', command=run, data=data, code=2)
        self.invoke('--provider', 'deepseek', command=run, data='abc', code=1)

    def test_one_provider_isolation_stdin_and_failure(self):
        self.env.update(DEEPSEEK_API_KEY='test-deepseek', KIMI_CODE_API_KEY='test-kimi',
                        DUCKCODING_API_KEY='do-not-pass', ANTHROPIC_BASE_URL='https://wrong.invalid',
                        ANTHROPIC_AUTH_TOKEN='old', OPENAI_API_KEY='old', CLAUDE_CODE_OAUTH_TOKEN='old')
        for name in ('codex', 'doubao', 'claude'):
            self.stub(name, '''import sys, json, os
print(json.dumps([sys.argv, sys.stdin.read(), dict(os.environ), os.getcwd()]))
sys.exit(7)
''')
        for provider in ai_task.PROVIDERS:
            out = self.invoke('--provider', provider, '--run', command=[sys.executable, 'ai_task.py', 'logs'],
                              data='日志 $(not-a-command)', code=7)
            args, body, env, cwd = json.loads(out)
            self.assertIn('日志 $(not-a-command)', body)
            self.assertNotIn('日志', str(args))
            self.assertFalse(Path(cwd).exists())
            self.assertFalse(set(self.env).difference(('HOME', 'PATH', 'ANTHROPIC_BASE_URL',
                                                       'ANTHROPIC_AUTH_TOKEN')) & set(env))
            self.assertNotIn('old', env.values())
            self.assertNotIn('https://wrong.invalid', env.values())
            if provider in ai_task.ROUTES:
                key, url, auth, model = ai_task.ROUTES[provider]
                self.assertEqual(env[auth], self.env[key])
                self.assertEqual(env['ANTHROPIC_BASE_URL'], url)
                self.assertEqual(env['ANTHROPIC_DEFAULT_HAIKU_MODEL'], model)
                self.assertEqual(args[args.index('--tools') + 1], '')
            elif provider == 'doubao':
                self.assertIn('ask_always', args)
                self.assertEqual(args[-2:], ['-p', '-'])
            elif provider == 'codex':
                self.assertIn('read-only', args)

    @unittest.skipUnless(PWSH, 'PowerShell runtime not available')
    def test_powershell_optional_status(self):
        (self.bin / 'python.exe').symlink_to(sys.executable)
        self.stub('doubao', 'raise SystemExit(11)')
        command = [PWSH, '-NoProfile', '-NonInteractive', '-File', './setup-windows.ps1']
        for mode, code in [('-Doctor', 1), ('-DryRun', 0)]:
            raw = self.invoke('-Tools', ALL, mode, '-Json', command=command, code=code)
            self.assertEqual(json.loads(raw)['missing'], ['lark-cli', 'ai-coworker'])

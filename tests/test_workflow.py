"""Offline end-to-end checks of task deployment and dispatch."""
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
    import workflow

PWSH = os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh')


@unittest.skipIf(os.name == 'nt', 'POSIX shims')
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='ai workflow ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.env = dict(HOME=tmp.name, PATH=f'{self.bin}:/usr/bin:/bin',
                        DEEPSEEK_API_KEY='not-shared', KIMI_CODE_API_KEY='not-shared')
        self.runner = self.bin / 'ai-task'
        self.setup = ['bash', str(ROOT / 'setup-linux.sh'), '--workflow']
        self.calls = self.home / 'calls'
        for name in workflow.CLIENTS:
            self.stub(name, '''import sys, os, json, pathlib
with (pathlib.Path.home() / 'calls').open('a') as out:
    print(json.dumps([sys.argv, sys.stdin.read(), 'DEEPSEEK_API_KEY' in os.environ]), file=out)
''')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text('#!/usr/bin/env python3\n' + body)
        path.chmod(0o700)

    def invoke(self, *cmd, data='', code=0):
        result = subprocess.run(cmd, cwd=self.home, text=True, input=data, env=self.env,
                                capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_managed_target_rejects_direct_writes(self):
        self.invoke(*self.setup, '--install')
        self.assertEqual(json.loads(self.invoke('ai-task', 'assist', '--list')), list(ai_task.ASSIST_TASKS))
        lock = self.home / 'bootstrap.lock'
        lock.touch()
        (self.bin / '.ai-task.devenv').write_text(json.dumps(dict(lock=str(lock))))
        self.env['DEVENV_LOCK_FD'] = '999'
        before = self.runner.read_bytes()
        self.invoke(*self.setup, '--doctor')
        for option in (['--workflow'], ['--tools', 'ai-task']):
            self.invoke(*self.setup[:-1], *option, '--install', code=1)
        self.assertEqual(self.runner.read_bytes(), before)

    def test_read_only_and_repeat(self):
        before = set(self.home.rglob('*'))
        self.assertEqual(json.loads(self.invoke(*self.setup, '--dry-run', '--json'))['missing'], ['ai-task'])
        self.invoke(*self.setup, '--doctor', code=1)
        for args in ([], ['--tools', 'doubao', '--install'], ['--install', '--with-doubao'],
                     ['--install', '--doctor'], ['--install', '--codex-model', 'private']):
            self.invoke(*self.setup, *args, code=2)
        self.assertEqual(set(self.home.rglob('*')), before)
        self.invoke(*self.setup, '--install')
        mtime = self.runner.stat().st_mtime_ns
        self.invoke(*self.setup, '--install')
        self.assertEqual(self.runner.stat().st_mtime_ns, mtime)
        self.assertEqual(set(self.home.rglob('*')) - before, {self.runner})
        self.assertEqual(json.loads(self.invoke(*self.setup, '--doctor', '--json'))['status'], 'ready')
        self.assertIn('DeepSeek V4.1 Flash', self.invoke('ai-task', '--list'))
        self.assertIn('preview only', self.invoke('ai-task', 'logs', data='input'))
        self.assertFalse(self.calls.exists())

    def test_task_only_no_client_or_configuration_writes(self):
        for name in workflow.CLIENTS:
            (self.bin / name).unlink()
        core = self.setup[:-1]
        command = [*core, '--tools', 'ai-task']
        self.invoke(*command, '--doctor', code=1)
        self.invoke(*command, '--install')
        self.assertEqual(sorted(self.bin.iterdir()), [self.runner])
        self.assertFalse((self.home / '.bashrc').exists())
        self.assertIn('--send-doubao', self.invoke('ai-task', 'assist', '--help'))
        self.invoke(*command, '--doctor')
        state = json.loads(self.invoke(*core, '--doctor', '--json', code=1))
        self.assertEqual(state['tools']['ai-task'], 'available')
        self.runner.write_bytes(workflow.managed(b'#!/bin/sh\nexit 1\n'))
        self.assertEqual(json.loads(self.invoke(*command, '--doctor', '--json', code=1))['tools'],
                         {'ai-task': 'update'})
        self.invoke(*command, '--install')
        edited = self.runner.read_bytes() + b'# user edit'
        self.runner.write_bytes(edited)
        self.invoke(*command, '--install', code=1)
        self.assertEqual(self.runner.read_bytes(), edited)

    def test_bootstrap_clients_once(self):
        for name in ('codex', 'claude', 'doubao', 'lark-cli'):
            (self.bin / name).unlink()
        self.stub('node', 'print("v22.1.0")')
        self.stub('npm', r'''import pathlib, sys, os
assert 'DEEPSEEK_API_KEY' not in os.environ
root = pathlib.Path.home()
(root / 'npm.log').write_text(' '.join(sys.argv))
for name in ['codex', 'claude', 'doubao', 'lark-cli']:
    f = root / '.local/bin' / name
    f.write_text('#!/bin/sh\ntest "$*" = --version && echo ok\n')
    f.chmod(0o700)
''')
        self.invoke(*self.setup, '--install')
        packages = (self.home / 'npm.log').read_text()
        for pkg in ('@openai/codex@', '@anthropic-ai/claude-code@', '@bytedance/doubao-cli@', '@larksuite/cli@'):
            self.assertIn(pkg, packages)
        self.stub('npm', 'raise SystemExit(8)')
        self.invoke(*self.setup, '--install')
        self.invoke(*self.setup, '--doctor')
        self.assertFalse((self.home / '.bashrc').exists())

    def test_managed_update_and_no_overwrite(self):
        self.runner.write_bytes(workflow.managed(b'#!/bin/sh\nexit 3\n'))
        self.runner.chmod(0o700)
        self.invoke(*self.setup, '--install')
        self.assertIn('preview only', self.invoke('ai-task', 'spec'))
        edited = self.runner.read_bytes() + b'# personal changes\n'
        self.runner.write_bytes(edited)
        self.invoke(*self.setup, '--doctor', code=3)
        self.invoke(*self.setup, '--install', code=1)
        self.assertEqual(self.runner.read_bytes(), edited)
        self.runner.unlink()
        self.runner.symlink_to(self.home / 'elsewhere')
        self.invoke(*self.setup, '--install', code=1)
        self.assertFalse((self.home / 'elsewhere').exists())

    def test_one_client_and_no_fallback(self):
        self.invoke(*self.setup, '--install')
        for task, expected in [('logs', '5101'), ('cases', '5102'), ('review', '5102'),
                               ('compare', '5102'),
                               ('implement', 'codex')]:
            self.invoke('ai-task', task, '--recommended', '--run', data='approved sample')
            args, body, leaked = json.loads(self.calls.read_text())
            self.calls.unlink()
            self.assertFalse(leaked)
            self.assertIn('approved sample', body)
            if expected.isdigit():
                self.assertEqual(Path(args[0]).name, 'doubao')
                self.assertEqual(args[args.index('--model') + 1], expected)
                self.assertEqual(args[args.index('--effort') + 1], 'low' if task == 'logs' else 'high')
            else:
                self.assertEqual(Path(args[0]).name, expected)
        self.invoke('ai-task', 'logs', '--provider', 'doubao', '--model', '9', '--effort', 'medium',
                    '--run', data='abc')
        argv = json.loads(self.calls.read_text())[0]
        self.assertEqual(argv[1:5], ['--model', '9', '--effort', 'medium'])
        self.calls.unlink()
        self.stub('doubao', 'raise SystemExit(19)')
        self.invoke('ai-task', 'logs', '--recommended', '--run', data='abc', code=19)
        self.assertFalse(self.calls.exists())

    def test_disabled_model_cannot_dispatch(self):
        self.invoke(*self.setup, '--install')
        listing = self.invoke('ai-task', '--list')
        self.assertNotIn('glm', listing.lower())
        for task in ('cases', 'review', 'compare'):
            self.assertIn(f'{task} -> doubao / Kimi K3.1 Pro [5102] / high', listing)
        for model in ('12263429378', 'GLM-5', 'glm'):
            self.invoke('ai-task', 'cases', '--provider', 'doubao', '--model', model,
                        '--run', data='synthetic', code=2)
        self.assertFalse(self.calls.exists())

    def test_refuse_ambiguous_calls(self):
        self.invoke(*self.setup, '--install')
        for args in (['audit', '--recommended', '--run'], ['--list', '--run'], ['logs', '--provider', 'claude', '--model', '9'],
                     ['logs', '--recommended', '--provider', 'doubao', '--run'],
                     ['logs', '--model=--bad'], ['logs', '--recommended', '--ru'],
                     ['--check-models', '--run']):
            self.invoke('ai-task', *args, code=2, data='abc')
        self.assertFalse(self.calls.exists())

    def test_model_checks(self):
        self.invoke(*self.setup, '--install')
        models = [dict(id=k, name=v, efforts=['low', 'high']) for k, v in ai_task.MODELS.items()]
        def mock_catalog():
            raw = json.dumps({'result': {'models': models}})
            self.stub('doubao', f'import sys\nassert sys.argv[1:] == ["model", "list", "--json"]\nprint({raw!r})')
        mock_catalog()
        listing = self.invoke('ai-task', '--check-models')
        self.assertIn('OK quick -> doubao / DeepSeek V4.1 Flash', listing)
        self.assertEqual(listing.count('OK '), sum(t.provider == 'doubao' for t in ai_task.TASKS.values()))
        models[0]['efforts'] = ['low']
        models[1]['name'] = 'changed'
        del models[2]
        mock_catalog()
        out = self.invoke('ai-task', '--check-models', code=1)
        for task in ('script', 'notes', 'docs'):
            self.assertIn('CHECK ' + task, out)
        self.assertIn('OK logs', out)
        self.stub('doubao', 'print("unexpected")')
        self.invoke('ai-task', '--check-models', code=1)

    @unittest.skipUnless(PWSH, 'PowerShell runtime not available')
    def test_powershell_entry(self):
        (self.bin / 'python.exe').symlink_to(sys.executable)
        command = [PWSH, '-NoProfile', '-NonInteractive', '-File', str(ROOT / 'setup-windows.ps1'), '-Workflow']
        self.invoke(*command, '-Install')
        self.assertEqual(json.loads(self.invoke(*command, '-Doctor', '-Json'))['status'], 'ready')
        self.assertIn('preview only', self.invoke('ai-task', 'review'))

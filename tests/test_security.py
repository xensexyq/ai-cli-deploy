"""Exercise the managed command with synthetic metadata and no external requests."""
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

PWSH = os.environ.get('AI_CLI_TEST_PWSH') or shutil.which('pwsh')
APP = 'cli_test1234'
READ = 'docx:document:readonly'
SECRET = 'should-never-be-printed'


@unittest.skipIf(os.name == 'nt', 'POSIX fake clients')
class SecurityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='security check ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.env = dict(HOME=temp.name, PATH=f'{self.bin}:/usr/bin:/bin', ANTHROPIC_API_KEY=SECRET,
                        LARK_APP_SECRET=SECRET, OPENAI_API_KEY=SECRET)
        self.setup = ['bash', ROOT / 'setup-linux.sh', '--workflow']
        self.run_check = ['ai-task', 'security-check', '--json']
        self.calls = self.home / 'calls'
        for name in ('codex', 'claude', 'doubao', 'lark-cli', 'ai-coworker'):
            stub = self.bin / name
            stub.write_text('''#!/usr/bin/env python3
import os, sys, pathlib
assert not set(os.environ).intersection({'ANTHROPIC_API_KEY', 'LARK_APP_SECRET', 'OPENAI_API_KEY'})
home = pathlib.Path.home()
args = sys.argv[1:]
with (home / 'calls').open('a') as f:
    print(args, file=f)
if args[:2] == ['auth','status']:
    print((home / 'user').read_text())
elif args[:2] == ['api','GET']:
    reply = (home / 'bot').read_text()
    if reply.startswith('99991672'):
        print(reply, file=sys.stderr)
        sys.exit(3)
    print(reply)
elif args == ['status']:
    print((home / 'remote').read_text())
else:
    sys.exit(7)
''')
            stub.chmod(0o700)
        self.user = dict(available=True, verified=True, status='ready', tokenStatus='valid',
                         scope=READ + ' auth:user.id:read offline_access', userName=SECRET)
        self.save_user()
        self.bot = dict(app_id=APP, scopes=[dict(scope=READ, token_types=['tenant', 'user']),
                                          dict(scope='offline_access', token_types=['user'])])
        self.save_bot()
        (self.home / 'remote').write_text('安装状态: 未安装\n后台进程: 未运行\n长连接: 离线 (后台进程未运行)')
        self.invoke(*self.setup, '--install')
        self.assertFalse(self.calls.exists())

    def save_user(self):
        (self.home / 'user').write_text(json.dumps(dict(brand='feishu', appId=APP, identities=dict(user=self.user))))

    def save_bot(self):
        (self.home / 'bot').write_text(json.dumps(dict(data=dict(app=self.bot))))

    def invoke(self, *cmd, code=0):
        result = subprocess.run(cmd, cwd=self.home, env=self.env, capture_output=True, text=True)
        self.assertNotIn(SECRET, result.stdout + result.stderr)
        self.assertNotIn(APP, result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_passive_and_local(self):
        self.assertNotIn('security', json.loads(self.invoke(*self.setup, '--dry-run', '--json')))
        doctor = json.loads(self.invoke(*self.setup, '--doctor', '--json'))
        self.assertEqual(doctor['security']['mode'], 'passive')
        self.invoke(*self.setup, '--dry-run', '--online', code=2)
        self.invoke(*self.run_check, '--run', code=2)
        self.assertFalse(self.calls.exists())
        report = json.loads(self.invoke(*self.run_check))
        self.assertEqual(report['status'], 'incomplete')
        self.assertEqual(report['checks']['user_scopes']['status'], 'pass')
        self.assertEqual(self.calls.read_text().strip(), "['auth', 'status', '--json']")
        self.invoke(*self.run_check, '--strict', code=1)

    def test_online_and_shell(self):
        report = json.loads(self.invoke(*self.run_check, '--online', '--strict'))
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(len(self.calls.read_text().splitlines()), 3)
        self.assertIn('--verify', self.calls.read_text())
        self.assertIn("'--as', 'bot'", self.calls.read_text())
        for template in ('bash.sh', 'bash-preserve.sh'):
            result = self.invoke('bash', '-c', 'source "$1"; ai-status --security-check --json',
                                 'test', ROOT / 'templates' / template)
            self.assertEqual(json.loads(result)['mode'], 'local')

    def test_denied_never_implies_safe(self):
        (self.home / 'bot').write_text('99991672 ' + SECRET)
        report = json.loads(self.invoke(*self.setup, '--doctor', '--online', '--json', '--strict', code=1))
        self.assertEqual(report['status'], 'ready')
        bot = report['security']['checks']['bot_scopes']
        self.assertEqual(bot['status'], 'unknown')
        self.assertIn('99991672', bot['detail'])
        self.assertNotIn('login', self.calls.read_text())

    def test_user_drift_blocks_both_doctors(self):
        self.user['scope'] += ' im:message:send_as_user some:new_scope'
        self.save_user()
        self.assertEqual(json.loads(self.invoke(*self.run_check, code=1))['status'], 'fail')
        for cmd in (self.setup, self.setup[:-1]):
            report = json.loads(self.invoke(*cmd, '--doctor', '--json', '--security-check', code=1))
            self.assertEqual(report['security']['checks']['user_scopes']['status'], 'fail')
        self.assertIn('FAIL', self.invoke(*self.setup, '--install', '--security-check', code=1))

    def test_bot_drift_and_wrong_app(self):
        self.bot['scopes'].append(dict(scope='docx:document:write_only', token_types=['tenant']))
        self.save_bot()
        res = json.loads(self.invoke(*self.run_check, '--online', code=1))
        self.assertEqual(res['checks']['bot_scopes']['status'], 'fail')
        self.bot['app_id'] = 'cli_other'
        self.save_bot()
        res = json.loads(self.invoke(*self.run_check, '--online'))
        self.assertEqual(res['checks']['bot_scopes']['status'], 'unknown')

    def test_export_cannot_replace_live_evidence(self):
        path = self.home / 'snapshot.json'
        path.write_text(json.dumps(dict(app_id=APP, scopes={'tenant': [READ]})))
        report = json.loads(self.invoke(*self.run_check, '--bot-scopes', path))
        self.assertEqual(report['checks']['bot_snapshot']['status'], 'pass')
        self.assertEqual(report['checks']['bot_scopes']['status'], 'unknown')
        path.write_text(json.dumps(dict(app_id=APP, scopes={'tenant': [READ, 'im:message:readonly']})))
        self.invoke(*self.run_check, '--bot-scopes', path, code=1)
        path.write_text(SECRET)
        self.invoke(*self.run_check, '--bot-scopes', path, '--strict', code=1)

    def test_bad_output_or_timeout(self):
        (self.home / 'user').write_text(SECRET)
        self.assertEqual(json.loads(self.invoke(*self.run_check, '--online'))['status'], 'incomplete')
        with patch.object(ai_task, 'client_path', return_value='fake'), \
                patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('fake', 12)):
            self.assertEqual(ai_task.security_report('online')['status'], 'incomplete')

    def test_connector_and_expired_auth(self):
        self.user['tokenStatus'] = 'expired'
        self.save_user()
        (self.home / 'remote').write_text('unexpected output')
        checks = json.loads(self.invoke(*self.run_check, '--online'))['checks']
        self.assertEqual(checks['user_auth']['status'], 'unknown')
        self.assertEqual(checks['remote_dispatch']['status'], 'unknown')
        for value in ('安装状态: 已安装', '后台进程: 运行中', '长连接: 在线'):
            (self.home / 'remote').write_text(value)
            self.invoke(*self.run_check, '--online', code=1)

    def test_git_index_only_and_redaction(self):
        self.invoke('git', 'init', '-q')
        path = self.home / 'sample'
        path.write_text('safe')
        self.invoke('git', 'add', 'sample')
        path.write_text('API_KEY = "' + SECRET * 2 + '"')
        self.invoke(*self.run_check, '--repo', '.')
        self.invoke('git', 'add', 'sample')
        result = json.loads(self.invoke(*self.run_check, '--repo', '.', code=1))
        self.assertEqual(result['checks']['git_index']['status'], 'fail')

    @unittest.skipUnless(PWSH, 'PowerShell runtime not available')
    def test_windows_switches(self):
        (self.bin / 'python.exe').symlink_to(sys.executable)
        cmd = [PWSH, '-NoProfile', '-NonInteractive', '-File', ROOT / 'setup-windows.ps1', '-Workflow']
        out = self.invoke(*cmd, '-Doctor', '-SecurityCheck', '-Online', '-Strict', '-Json')
        self.assertEqual(json.loads(out)['security']['status'], 'pass')

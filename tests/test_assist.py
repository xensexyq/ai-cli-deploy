"""Exercise the installed ai-task assist command without provider credentials, a network or a real account."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples/validation'
BODY = b'Queue capacity is two. Check boundaries.'


@unittest.skipUnless(os.name == 'posix', 'POSIX ai-cli-deploy fixture')
class AssistTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='assist home ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.session = self.home / 'task'
        self.session.mkdir(mode=0o700)
        self.project = self.home / 'project'
        self.project.mkdir()
        self.env = dict(HOME=tmp.name, CODEX_THREAD_ID='thread1', PATH=str(self.project),
                        ANTHROPIC_AUTH_TOKEN='fake', DEEPSEEK_API_KEY='fake', OPENAI_API_KEY='fake',
                        NODE_OPTIONS='fake', KIMI_CODE_API_KEY='fake', LARK_APP_SECRET='fake')
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        for path in [self.project / 'ai-task', self.project / 'doubao', self.bin / 'claude',
                     self.bin / 'codex', self.bin / 'doubao']:
            path.write_text('#!/bin/sh\n: > "$HOME/unexpected"\nexit 1\n')
            path.chmod(0o700)
        self.calls = self.home / 'calls'
        self.tool = self.bin / 'ai-task'
        subprocess.run(['bash', ROOT / 'setup-linux.sh', '--tools', 'ai-task', '--install'],
                       env=dict(HOME=tmp.name, PATH=f'{self.bin}:/usr/bin:/bin'),
                       check=True, capture_output=True)
        self.client = self.bin / 'doubao'
        self.client.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys, time
home = pathlib.Path.home()
with (home / 'calls').open('a') as log:
    print(json.dumps([sys.argv[1:], sys.stdin.read(), sorted(os.environ),
                      os.getcwd(), sys.argv[0]]), file=log)
print('private diagnostic', file=sys.stderr)
if (home / 'wait').exists():
    time.sleep(10)
if (home / 'fail').exists():
    print('private partial reply')
    sys.exit(1)
answer = home / 'answer'
print(answer.read_text() if answer.exists() else 'untrusted draft')
""")

    def totals(self):
        return json.loads(subprocess.check_output(
            [sys.executable, '-I', '-B', self.tool, 'stats'], env=self.env))['totals']

    def tearDown(self):
        self.assertFalse((self.home / 'unexpected').exists())

    def call(self, route='cases', body=BODY, send=None, data='synthetic', code=0, extra=()):
        command = [sys.executable, '-I', '-B', self.tool, 'assist', route, '--data', data, '--session', self.session]
        if send is not None:
            command.extend(['--send-doubao', send])
        result = subprocess.run([*command, *extra], cwd=self.project, env=self.env,
                                input=body, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn(b'private diagnostic', result.stderr + result.stdout)
        self.assertNotIn(b'private partial reply', result.stderr + result.stdout)
        return json.loads(result.stdout) if result.stdout else None

    def test_offline_preview_and_scoped_confirmation(self):
        preview = self.call()
        self.assertEqual(preview['status'], 'preview')
        self.assertNotIn(BODY.decode(), str(preview))
        token = preview['fingerprint']
        for change in (dict(route='logs'), dict(body=BODY+b'!'), dict(data='public')):
            self.assertEqual(self.call(send=token, code=2, **change)['reason'], 'preview_mismatch')
        self.env['CODEX_THREAD_ID'] = 'thread2'
        self.call(send=token, code=2)
        self.env['CODEX_THREAD_ID'] = 'thread1'
        self.tool.write_text(self.tool.read_text() + '\n')
        self.call(send=token, code=2)
        self.assertFalse(self.calls.exists())
        self.assertFalse(list(self.session.iterdir()))

    def test_route_environment_and_working_directory(self):
        expected = dict(quick=('5101', 'low'), cases=('5102', 'high'), logs=('5101', 'low'), review=('5102', 'high'),
                        algorithm=('5577991426', 'high'), compare=('5102', 'high'),
                        vision=('12259585282', 'high'), script=('5101', 'high'))
        routes = list(expected)
        for route in routes:
            body = BODY + route.encode()
            preview = self.call(route, body)
            result = self.call(route, body, preview['fingerprint'])
            self.assertEqual(result['untrusted_text'], 'untrusted draft')
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), len(routes))
        for route, call in zip(routes, calls):
            argv, payload, env, cwd, client = json.loads(call)
            self.assertEqual(argv, ['--model', expected[route][0], '--effort', expected[route][1],
                                    '--permission-mode', 'ask_always', '-p', '-'])
            self.assertTrue(payload.endswith('\n\n' + BODY.decode() + route))
            self.assertEqual(client, str(self.bin / 'doubao'))
            self.assertFalse(set(env) & (set(self.env) - {'PATH', 'HOME'}))
            self.assertEqual(Path(cwd).parent, self.session)
            self.assertFalse(Path(cwd).exists())

    def test_no_provider_escape_or_unclassified_input(self):
        for route in ('audit', 'spec', 'implement', 'claude'):
            self.call(route, code=2)
        for option in ('claude', 'kimi', 'deepseek', 'codex'):
            self.call(extra=('--provider', option), code=2)
        self.call(data='internal', code=2)
        for body in (b'', b'\xff', b'abc\0def', b'x' * 4097, b'/home/test/file',
                     b'https://example.invalid', b'API_KEY=example', b'Bearer test',
                     b'user@example.invalid', b'10.0.0.1', '密钥 abc'.encode(), b'ghp_example'):
            result = self.call(body=body, code=2)
            self.assertEqual(result['status'], 'unavailable')
            if body:
                self.assertNotIn(body, json.dumps(result).encode())
        self.assertFalse(self.calls.exists())

    def test_quick_handoff_skips_repeated_work(self):
        p = self.call('quick')
        self.assertEqual((p['model'], p['effort'], p['timeout']), ('5101', 'low', 60))
        self.assertFalse(self.calls.exists())
        self.call('quick', send=p['fingerprint'])
        # The second owner needs neither a client nor reference inputs.
        self.client.unlink()
        result = self.call('transform', extra=['--contract', self.home / 'absent'])
        self.assertEqual(result, {'status': 'already_attempted', 'sent': False})
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_preview_defers_math_but_bad_inputs_cannot_dispatch(self):
        contract = self.home / 'bad.json'
        contract.write_text('{"kind":"transform"}')
        opts = ['--contract', contract]
        self.call('kinematics', extra=opts, code=2)
        preview = self.call('transform', extra=opts)
        self.assertTrue(preview['validation_required'])
        self.call('transform', extra=opts, send=preview['fingerprint'], code=2)
        self.assertFalse(self.calls.exists())
        self.assertFalse(list(self.session.iterdir()))

    def test_concurrent_handoff_across_owners_and_routes(self):
        tokens = {r: self.call(r)['fingerprint'] for r in ('cases', 'review')}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda r: self.call(r, send=tokens[r]), tokens))
        self.assertCountEqual([r['status'] for r in results], ['draft', 'already_attempted'])
        self.assertEqual(self.call('logs', BODY + b'\r\n')['status'], 'already_attempted')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        marker, = self.session.iterdir()
        self.assertRegex(marker.name, r'^[a-f0-9]{64}$')
        self.assertEqual(marker.read_bytes(), b'')
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: self.call(), range(10)))
        totals = self.totals()
        self.assertEqual((totals['calls'], totals['dedup']), (1, 12))

    def test_unicode_handoff_in_both_directions(self):
        # Fixed expectations independent of the implementation. The second owner
        # sends only when preview says this is a new question.
        pairs = [
            ('é', 'e\u0301', True), ('e\u0300\u0301', 'e\u0301\u0300', False),
            ('가', '\u1100\u1161', True), ('ﬁ', 'fi', False),
            ('A', 'a', False), ('A B', 'AB', False),
            ('same', 'same', True), ('A\nB', 'A\r\nB', True), ('A', 'A  ', True),
            ('x²', 'x2', False), ('A B', 'A  B', False), ('Ａ', 'A', False),
            ('Å', 'A\u030a', True), ('ώ', 'ω\u0301', True),
            ('각', '\u1100\u1161\u11a8', True), ('a\u0323\u0301', 'a\u0301\u0323', True),
            ('a', 'á', False), ('①', '1', False),
        ]
        for index, (left, right, same) in enumerate(pairs):
            for reverse in (False, True):
                with self.subTest(pair=index, reverse=reverse, equivalent=same):
                    first, second = (right, left) if reverse else (left, right)
                    prefix = f'Title {index} {reverse} '
                    a, b = (prefix + first).encode(), (prefix + second).encode()
                    token = self.call('cases', a)['fingerprint']
                    self.assertEqual(self.call('cases', a, token)['status'], 'draft')
                    preview = self.call('algorithm', b)
                    if preview['status'] == 'preview':
                        self.assertEqual(self.call('algorithm', b, preview['fingerprint'])['status'], 'draft')
                    self.assertEqual(preview['status'], 'already_attempted' if same else 'preview')
        expected_calls = 2 * sum(1 if same else 2 for _, _, same in pairs)
        self.assertEqual(len(self.calls.read_text().splitlines()), expected_calls)

    def test_deduplication_does_not_change_the_approved_bytes(self):
        original = 'Cafe\u0301'.encode()
        token = self.call(body=original)['fingerprint']
        self.assertEqual(self.call(body='Café'.encode(), send=token, code=2)['reason'], 'preview_mismatch')
        self.call(body=original, send=token)
        self.assertEqual(json.loads(self.calls.read_text())[1].split('\n\n')[-1].encode(), original)

    def test_failure_consumes_attempt_without_fallback(self):
        (self.home / 'fail').touch()
        token = self.call()['fingerprint']
        self.assertEqual(self.call(send=token, code=2)['status'], 'unavailable')
        self.assertEqual(self.call(send=token)['status'], 'already_attempted')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_timeout_does_not_dispatch_again(self):
        (self.home / 'wait').touch()
        args = ('--timeout','1')
        result = self.call(extra=args, send=self.call(extra=args)['fingerprint'], code=2)
        self.assertEqual(result['reason'], 'interrupted_or_timeout')
        self.assertEqual(self.totals()['timeout'], 1)
        self.assertEqual(self.call()['status'], 'already_attempted')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_robotics_plan_change_and_rejected_output_share_attempt(self):
        contract = self.home / 'reference.json'
        for route, seconds in [('kinematics',240),('transform',120),('filter',180)]:
            self.call(route, code=2)
            contract.write_bytes((EXAMPLES / (route + '.json')).read_bytes())
            opts = ['--contract', contract]
            if route == 'filter':
                self.assertEqual(self.call('filter', extra=opts)['status'], 'local')
                opts += ['--remote']
            p = self.call(route, extra=opts)
            self.assertTrue(p['validation_required'])
            self.assertEqual(p['timeout'], seconds)
        token = p['fingerprint']
        self.call('filter', send=token, extra=opts+['--timeout','300'], code=2)
        contract.write_bytes(contract.read_bytes() + b' ')
        self.call('filter', send=token, extra=opts, code=2)
        self.call('filter', extra=opts[:-1])
        self.assertEqual(self.call('filter', send=token, extra=opts, code=2)['reason'], 'preview_mismatch')
        self.assertFalse(self.calls.exists())
        (self.home / 'answer').write_text('{"v": [], "method": "private diagnostic"}')
        preview = self.call('filter', extra=opts)
        res = self.call('filter', send=preview['fingerprint'], extra=opts, code=2)
        self.assertEqual(res['reason'], 'value_count')
        self.assertEqual(self.call('review')['status'], 'already_attempted')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_local_filter_without_client_concurrent_reuse(self):
        (self.bin / 'doubao').unlink()
        contract = self.home / 'filter.json'
        contract.write_bytes((EXAMPLES / 'filter.json').read_bytes())
        opts = ['--contract', contract]
        def compute(_):
            return self.call('filter', body=b'', extra=opts)['status']
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(compute, range(2)), ['local', 'already_computed'])
        totals = self.totals()
        self.assertEqual((totals['local'], totals['local_reuse'], totals['calls']), (1, 1, 0))
        contract.write_bytes(contract.read_bytes() + b' ')
        self.assertEqual(compute(0), 'local')
        self.assertTrue(all(p.stat().st_size == 0 for p in self.session.iterdir()))
        self.assertFalse(self.calls.exists())

    def test_remote_requires_local_and_preserves_safe_locations(self):
        c = self.home / 'filter.json'
        c.write_bytes((EXAMPLES / 'filter.json').read_bytes())
        opts = ['--contract', c]
        remote = opts + ['--remote']
        self.assertEqual(self.call('filter', extra=remote, code=2)['reason'], 'local_filter_required')
        self.call('filter', extra=opts)
        token = self.call('filter', extra=remote)['fingerprint']
        self.call('filter', send=token, extra=opts, code=2)
        answer = json.loads((EXAMPLES / 'filter-answer.json').read_bytes())
        answer['v'][9] = 25.858585858586
        answer['method'] = 'private diagnostic'
        (self.home / 'answer').write_text(json.dumps(answer))
        failure = self.call('filter', extra=remote, send=token, code=2)
        self.assertFalse(failure['retry_allowed'])
        self.assertEqual(failure['validation'],dict(kind='filter', errors=['numeric_mismatch'],
            error_count=1, expected_count=12, received_count=12, failed_indices=[9], failed_fields=['NIS3']))
        self.assertEqual(self.call('cases')['status'], 'already_attempted')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_insecure_directory_or_missing_install(self):
        self.session.chmod(0o755)
        self.assertEqual(self.call(code=2)['reason'], 'private_session_required')
        self.session.chmod(0o700)
        self.client.unlink()
        self.assertEqual(self.call(code=2)['reason'], 'local_install_required')
        self.assertFalse(self.calls.exists())

    def test_checked_draft_and_local_only_inputs(self):
        opts = ['--contract', EXAMPLES / 'filter.json']
        self.call('filter', extra=opts)
        opts.append('--remote')
        token = self.call('filter', extra=opts)['fingerprint']
        (self.home / 'answer').write_bytes((EXAMPLES / 'filter-answer.json').read_bytes())
        draft = self.call('filter', send=token, extra=opts)
        self.assertTrue(draft['checked'] and draft['review_required'])
        self.assertEqual(self.totals()['checked'], 1)
        payload = json.loads(self.calls.read_text())[1]
        for value in ('filter.json', '0.25', '38.438', str(self.session)):
            self.assertNotIn(value, payload)

    def test_session_and_client_changes_invalidate_preview(self):
        token = self.call()['fingerprint']
        previous = self.session
        self.session = self.home / 'other'
        self.session.mkdir(mode=0o700)
        self.call(send=token, code=2)
        self.session.rmdir()
        self.session.symlink_to(previous)
        self.call(send=token, code=2)
        self.session = previous
        self.client.write_text(self.client.read_text() + '\n')
        self.call(send=token, code=2)
        for extra in (['--run'], ['--provider', 'doubao'], ['--model', '9'], ['--timeout', '301'],
                      ['--effort', 'low'], ['--remote'], ['--recommended']):
            self.call(extra=extra, code=2)
        self.assertFalse(self.calls.exists())

    def test_bad_drafts_are_not_retried_or_counted_as_success(self):
        for i, value in enumerate((b' ', b'\xff', b'x' * 65537)):
            (self.home / 'answer').write_bytes(value)
            body = BODY + str(i).encode()
            preview = self.call(body=body)
            self.call(body=body, send=preview['fingerprint'], code=2)
            self.assertEqual(self.call(body=body)['status'], 'already_attempted')
        counts = self.totals()
        self.assertEqual((counts['failed'], counts['unchecked'], counts['calls']), (3, 0, 3))

"""Offline numerical checks and dispatch with an isolated client stand-in."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples/validation'
with patch.object(sys, 'path', [str(ROOT), *sys.path]):
    import ai_task as task


def sample(name):
    return (EXAMPLES / (name + '.json')).read_bytes()


def encode(obj):
    return json.dumps(obj).encode()


class OutputTests(unittest.TestCase):
    def test_replay_and_contradictory_filter(self):
        ref = task.reference(sample('filter'))
        raw = sample('filter-answer')
        self.assertEqual(task.validate_output(raw, ref)['errors'], [])
        obj = json.loads(raw)
        for key, value, issue in [
            ('v', obj['v'][:6] + obj['v'][4:], 'value_count'),
            ('v', obj['v'][:-1] + [1.01], 'invalid_variance_nis_or_gain'),
            ('actions', ['update'] * 4, 'gate_actions'),
            ('update_when', 'nis_gt_gate', 'gate_rule'),
            ('method', '仅NIS>9时K=P/S，更新x，否则或缺测保留预测', 'reversed_gate_text'),
            ('check', '要求方差单调有界', 'nonmonotone_variance'),
            ('edge', ['reject', 'predict_only'], 'edge_mismatch'),
        ]:
            with self.subTest(key=key, issue=issue):
                errors = task.validate_output(encode(dict(obj, **{key: value})), ref)['errors']
                self.assertIn(issue, errors)
        obj['method'] = 'NIS>9拒绝更新，缺测时仅预测。'
        self.assertFalse(task.validate_output(encode(obj), ref)['errors'])

    def test_equality_missing_and_final_rejection(self):
        ref = task.reference(encode(dict(kind='filter', x=0, P=3, Q=0, R=1, z=[6, None, 20], gate=9)))
        self.assertEqual(ref.actions, ['update', 'predict_only', 'reject'])
        self.assertEqual(ref.values[:6], [4.5, 0.75] * 3)
        self.assertEqual(ref.values[6], 9)
        self.assertEqual(ref.values[-1], 0)
        ans = dict(
            v=ref.values.copy(),
            edge=ref.edge,
            actions=ref.actions,
            update_when='nis_le_gate',
            method='Joseph',
            check='threshold equality',
        )
        self.assertFalse(task.validate_output(encode(ans), ref)['errors'])
        ans['v'][6] += 1e-6
        ans['v'][-1] = 1e-6
        self.assertEqual(
            task.validate_output(encode(ans), ref)['errors'], ['nis_decision_mismatch', 'unexpected_gain']
        )

    def test_fk_ik_units_and_branch(self):
        ref = task.reference(sample('kinematics'))
        ans = dict(
            v=[
                0.71961524,
                -0.04641016,
                0.04641016,
                0.34641016,
                0.71961524,
                0.2,
                -0.06339746,
                0.30980762,
                0,
                90,
                67.38,
                -90,
            ],
            edge=['unreachable', 'singular'],
            method='FK',
            check='finite differences',
        )
        self.assertFalse(task.validate_output(encode(ans), ref)['errors'])
        ans['v'][8:] = ans['v'][10:] + ans['v'][8:10]
        self.assertIn('ik_branch', task.validate_output(encode(ans), ref)['errors'])
        changed = dict(json.loads(sample('kinematics')), lengths=[2, 1], q_deg=[90, 0], target=[1, 2])
        values = task.reference(encode(changed)).values
        self.assertAlmostEqual(values[1], 3)
        self.assertAlmostEqual(values[2], -3)

    def test_compose_and_reject_translation_of_vector(self):
        ref = task.reference(sample('transform'))
        ans = dict(
            v=[-0.1, -1.8, 2.5, 2.5, 0, 0.5, -2.2, 0.4, -1, 0.5, -0.8, 4.1],
            edge=['reflection', 'nonorthogonal'],
            method='SE3',
            check='inverse',
        )
        self.assertFalse(task.validate_output(encode(ans), ref)['errors'])
        ans['v'][6:9] = [x + y for x, y in zip(ans['v'][6:9], ans['v'][:3])]
        self.assertEqual(task.validate_output(encode(ans), ref)['indices'], [6, 7, 8])

    def test_strict_json_and_tolerances(self):
        ref = task.reference(sample('numeric'))
        ans = dict(v=[1, 2, 3.009], edge=['zero', 'positive'], method='private', check='private')
        self.assertFalse(task.validate_output(encode(ans), ref)['errors'])
        invalid = [
            b'',
            b'\xff',
            b'[]',
            b'{"a":1,"a":2}',
            b'[' * 2000,
            b' ' * 65537,
            b'{"v":null,' + encode(ans)[1:],
            encode(dict(ans, check=' ')),
            encode(dict(ans, other=1)),
            b'~~~' + encode(ans),
        ]
        for x in (True, '1', None, float('inf'), float('nan'), 1.1, [1]):
            invalid.append(encode(dict(ans, v=[x, 2, 3])))
        for raw in invalid:
            report = task.validate_output(raw, ref)
            self.assertEqual(report['status'], 'invalid')
            self.assertNotIn('private', str(report))

    def test_bad_contracts(self):
        for kind, fields in [
            ('numeric', dict(atol=[1, -1, 2])),
            ('filter', dict(R=0)),
            ('filter', dict(z=[True])),
            ('kinematics', dict(target=[0, 0])),
            ('transform', dict(R_ab=[[1, 0, 0], [0, 1, 0], [0, 0, -1]])),
        ]:
            with self.assertRaises(ValueError):
                task.reference(encode(dict(json.loads(sample(kind)), **fields)))


@unittest.skipUnless(os.name == 'posix', 'POSIX fixture')
class DispatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = dict(HOME=tmp.name, PATH=tmp.name + ':/usr/bin:/bin')
        self.calls = self.home / 'calls'
        stub = self.home / 'doubao'
        stub.write_text("""#!/usr/bin/env python3
import pathlib,sys,json,time
base=pathlib.Path.home()
with (base/'calls').open('a') as f:
    print(json.dumps([sys.argv[1:],sys.stdin.read()]),file=f)
if (base/'wait').exists():
    time.sleep(8)
print((base/'answer').read_text())
""")
        stub.chmod(0o700)
        self.args = ['filter', '--contract', EXAMPLES / 'filter.json', '--provider', 'doubao']

    def cli(self, *args, body=b'synthetic example', code=0):
        result = subprocess.run(
            [sys.executable, '-I', '-B', ROOT / 'ai_task.py', *args],
            env=self.env,
            cwd=self.home,
            input=body,
            capture_output=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout

    def test_route_and_validation_no_secondary_client(self):
        for name, mid, seconds in [
            ('kinematics', '5102', 240),
            ('transform', '5577991426', 120),
            ('filter', '5102', 180),
        ]:
            plan = json.loads(self.cli(name, '--contract', EXAMPLES / (name + '.json'), '--plan'))
            self.assertEqual((plan['model'], plan['effort'], plan['timeout']), (mid, 'high', seconds))
        raw = sample('filter-answer')
        self.cli('validate', '--contract', EXAMPLES / 'filter.json', body=raw)
        self.assertFalse(self.calls.exists())
        (self.home / 'answer').write_bytes(raw)
        self.assertEqual(json.loads(self.cli(*self.args, '--run')), json.loads(raw))
        argv, prompt = json.loads(self.calls.read_text())
        self.assertEqual(argv[:4], ['--model', '5102', '--effort', 'high'])
        self.assertIn('synthetic example', prompt)
        self.assertNotIn('filter.json', prompt)
        self.assertNotIn('0.25', prompt)
        (self.home / 'answer').write_text('private malformed answer')
        output = self.cli(*self.args, '--run', code=1)
        self.assertEqual(json.loads(output)['status'], 'invalid')
        self.assertNotIn(b'private', output)
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)

    def test_local_first_and_fault_location(self):
        args = ['filter', '--contract', EXAMPLES / 'filter.json']
        local = json.loads(self.cli(*args))
        self.assertEqual(local['status'], 'local')
        self.assertFalse(local['sent'])
        self.assertEqual(local['fields'][9], 'NIS3')
        answer = local['answer']
        self.assertAlmostEqual(answer['v'][9], 12800 / 333)
        self.assertEqual(answer['actions'], ['update', 'predict_only', 'reject', 'update'])
        validate = ['validate', *args[1:]]
        self.cli(*validate, body=encode(answer))
        answer['v'][9] = 25.858585858586
        issue = json.loads(self.cli(*validate, body=encode(answer), code=1))
        self.assertEqual(issue['failed_indices'], [9])
        self.assertEqual(issue['failed_fields'], ['NIS3'])
        self.assertEqual(issue['expected_count'], issue['received_count'])
        self.assertEqual(issue['error_count'], 1)
        self.assertNotIn('25.858', str(issue))
        self.cli(*args, '--recommended', '--run', code=2)
        self.assertFalse(self.calls.exists())

    def test_preflight_refusals(self):
        for args in (
            ['filter', '--recommended'],
            self.args + ['--timeout', '0'],
            self.args + ['--timeout', '301'],
            self.args + ['--model', '9'],
            ['filter', '--contract', EXAMPLES / 'transform.json', '--recommended'],
            ['filter', '--contract', EXAMPLES / 'filter.json', '--provider', 'kimi'],
        ):
            self.cli(*args, '--run', code=2)
        self.assertFalse(self.calls.exists())

    def test_timeout_one_attempt(self):
        (self.home / 'wait').touch()
        self.cli(*self.args, '--timeout', '1', '--run', code=124)
        self.assertEqual(json.loads(self.cli('stats'))['totals']['timeout_rate'], 1)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_stats_no_replays_previews_or_sensitive_data(self):
        self.cli(*self.args, '--plan')
        self.cli('validate', '--contract', EXAMPLES/'filter.json', body=sample('filter-answer'))
        self.cli('filter', '--local', '--contract', EXAMPLES/'filter.json')
        (self.home/'answer').write_bytes(sample('filter-answer'))
        self.cli(*self.args, '--run', body=b'synthetic-private-text')
        (self.home/'answer').write_text('private-bad-response')
        self.cli(*self.args, '--run', code=1)
        self.cli('cases', '--provider', 'doubao', '--model', 'private-model-name', '--run')
        stats = json.loads(self.cli('stats', '--json'))
        counts = stats['totals']
        self.assertEqual(counts['calls'], 3)
        for field in ('local', 'checked', 'invalid', 'unchecked'):
            self.assertEqual(counts[field], 1)
        self.assertEqual(counts['validation_pass_rate'], .5)
        self.assertEqual(counts['dedup_rate'], 0)
        self.assertGreater(counts['mean_ms'], 0)
        db = self.home/'.local/state/ai-task/performance.sqlite3'
        self.assertEqual(db.stat().st_mode & 0o077, 0)
        self.assertEqual(db.parent.stat().st_mode & 0o077, 0)
        for needle in (b'private', b'synthetic', b'Joseph', b'filter.json', str(self.home).encode()):
            self.assertNotIn(needle, db.read_bytes())
            self.assertNotIn(needle, encode(stats))
        self.env['AI_TASK_STATS'] = '0'
        self.cli('filter', '--contract', EXAMPLES/'filter.json')
        self.assertEqual(json.loads(self.cli('stats'))['totals'], counts)
        reset = json.loads(self.cli('stats', '--reset'))['totals']
        self.assertEqual(reset['calls'], 0)
        self.assertIsNone(reset['validation_pass_rate'])

    def test_stats_read_only(self):
        self.assertEqual(json.loads(self.cli('stats'))['totals']['calls'], 0)
        self.assertFalse((self.home/'.local/state/ai-task').exists())
        self.assertFalse(self.calls.exists())

    def test_stats_failure_does_not_repeat_dispatch(self):
        folder = self.home/'.local/state/ai-task'
        folder.mkdir(parents=True, mode=0o700)
        (folder/'performance.sqlite3').write_bytes(b'broken database')
        (self.home/'answer').write_bytes(sample('filter-answer'))
        self.cli(*self.args, '--run')
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        self.cli('stats', code=1)

    def test_dynamic_labels_and_safe_structural_errors(self):
        ref = task.reference(encode(dict(kind='filter', x=0, P=1, Q=.25, R=1, z=[None, 2, None], gate=9)))
        ans = task.local_filter(ref)
        self.assertEqual(ans['fields'], ['x1','P1','x2','P2','x3','P3','NIS2','K3'])
        bad = ans['answer']
        bad['actions'] = ['predict_only', 'reject', 'predict_only']
        bad['v'][6] = -1
        bad['private_name'] = 'private'
        report = task.validate_output(encode(bad), ref)
        self.assertEqual(report['failed_indices'], [6])
        self.assertIn('NIS2', report['failed_fields'])
        self.assertIn('actions[1]', report['failed_fields'])
        self.assertNotIn('private', str(report))

"""Verify the standalone, read-only status interface."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DoctorTests(unittest.TestCase):
    def test_structured_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(HOME=tmp, PATH='/usr/bin:/bin')
            cmd = ['bash', 'setup-linux.sh']

            def check(expected, command=cmd):
                result = subprocess.run([*command, '--doctor', '--json'], env=env,
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
                return json.loads(result.stdout)

            self.assertEqual(check(1)['status'], 'missing')
            self.assertEqual(list(home.iterdir()), [])

            rc = home / '.bashrc'
            rc.write_text('# >>> AI CLI >>>\n')
            self.assertEqual(check(3)['status'], 'conflict')
            self.assertEqual(rc.read_text(), '# >>> AI CLI >>>\n')
            provider = ['python3', '-B', 'provider-switch/scripts/setup.py', '--platform', 'linux', '--no-shell']
            self.assertEqual(check(1, provider)['status'], 'missing')
            self.assertFalse((home / '.codex').exists())
            subprocess.run(provider, cwd=ROOT, env=env, check=True, capture_output=True)
            self.assertEqual(check(0, provider)['status'], 'ready')

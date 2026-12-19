"""Exercise release comparison on real local Git histories, without a network or vault."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from v3_package_helpers import ROOT, isolated_env

SCRIPT = ROOT / 'scripts/fork_update.py'


class UpdateCheckTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = isolated_env(self.root / 'home')
        self.git_path = shutil.which('git') or 'git'
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        PATH=str(Path(self.git_path).parent) + os.pathsep + self.env['PATH'])
        self.git('init', '-q', '-b', 'integration')
        self.base = self.commit('1.0.0', 'old', 'base')
        self.git('switch', '-qc', 'release')
        self.up = self.commit('1.1.0', 'upstream', 'new section routing')
        self.git('switch', '-q', 'integration')

    def git(self, *args):
        return subprocess.check_output([self.git_path, *args], cwd=self.root, env=self.env).decode().strip()

    def commit(self, version, text, title):
        for name, value in [('VERSION', version), ('context.py', text)]:
            (self.root / name).write_text(value + '\n', encoding='utf-8')
        self.git('add', 'VERSION', 'context.py')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid', 'commit', '-qm', title)
        return self.git('rev-parse', 'HEAD')

    def compare(self, revision, code=0):
        before = [self.git('rev-parse', 'HEAD'), self.git('status', '--porcelain'), self.git('show-ref')]
        p = subprocess.run([sys.executable, '-B', SCRIPT, '--local', revision], cwd=self.root,
                           env=self.env, capture_output=True, timeout=30)
        self.assertEqual(p.returncode, code, p.stderr)
        self.assertEqual(before, [self.git('rev-parse', 'HEAD'), self.git('status', '--porcelain'), self.git('show-ref')])
        return json.loads(p.stdout)

    def test_overlap_and_clean_merge_are_different(self):
        self.assertEqual(self.compare(self.base)['status'], 'included')
        self.commit('1.0.0', 'upstream', 'independent implementation')
        plan = self.compare(self.up)
        self.assertEqual(plan['status'], 'review')
        self.assertEqual(plan['shared_paths'], ['context.py'])
        self.assertEqual(plan['incoming'], 1)
        self.assertIn('new section routing', plan['commits'][0])

    def test_conflict_blocks_candidate(self):
        self.commit('1.0.0', 'fork', 'different implementation')
        self.assertEqual(self.compare(self.up, 1)['status'], 'conflict')

    def test_prepares_separate_detached_candidate(self):
        original = self.git('rev-parse', 'HEAD')
        with tempfile.TemporaryDirectory() as parent:
            candidate = Path(parent) / 'candidate'
            p = subprocess.run([sys.executable, '-B', SCRIPT, '--local', self.up, '--prepare', candidate],
                               cwd=self.root, env=self.env, capture_output=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            report = json.loads(p.stdout)
            self.assertEqual(report['status'], 'prepared')
            self.assertEqual(self.git('-C', str(candidate), 'write-tree'), report['tree'])
            self.assertEqual(self.git('-C', str(candidate), 'branch', '--show-current'), '')
            self.assertEqual(self.git('-C', str(candidate), 'rev-parse', 'MERGE_HEAD'), self.up)
            self.assertEqual(self.git('rev-parse', 'HEAD'), original)
            self.assertEqual(self.git('status', '--porcelain'), '')

    def test_prepare_refuses_dirty_source_and_existing_target(self):
        with tempfile.TemporaryDirectory() as parent:
            target = Path(parent) / 'candidate'
            command = [sys.executable, '-B', SCRIPT, '--local', self.up, '--prepare', target]
            dirty = self.root / 'unfinished.txt'
            dirty.write_text('uncommitted', encoding='utf-8')
            refused = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True, timeout=30)
            self.assertEqual(refused.returncode, 2)
            self.assertFalse(target.exists())
            dirty.rename(Path(parent) / 'saved.txt')
            target.mkdir()
            refused = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True, timeout=30)
            self.assertEqual(refused.returncode, 2)
            self.assertEqual(list(target.iterdir()), [])

    def test_only_immutable_local_ids(self):
        self.assertEqual(self.compare('HEAD', 2)['status'], 'error')


if __name__ == '__main__':
    unittest.main()

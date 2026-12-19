"""Exercise the opt-in numbered layout with the installed CLI in a disposable home."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from v3_package_helpers import INSTALLER, ROOT, isolated_env, run_python


EXAMPLE = ROOT / 'docs/v3/examples/numbered-vault'


class NumberedVaultTest(unittest.TestCase):
    def test_existing_layout_and_local_routes(self):
        self.assertTrue((EXAMPLE / 'parts.json').is_file(), 'missing numbered vault preset')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / 'vault'
            shutil.copytree(EXAMPLE / 'vault', vault)
            shutil.copyfile(EXAMPLE / 'parts.json', vault / '.beyin-parts.json')
            profile = root / 'questions.json'
            shutil.copyfile(EXAMPLE / 'questions.json', profile)
            env = isolated_env(root / 'home')
            env['BEYIN_UPDATES_OFF'] = '1'
            args = ['--vault', vault, '--state', root / 'state', '--exclude-component', 'agents_block',
                    '--exclude-component', 'harnesses/antigravity', '--index-exclude-dir', '00-raw']

            def notes():
                return {path.relative_to(vault).as_posix(): path.read_bytes()
                        for path in vault.rglob('*.md') if not path.relative_to(vault).parts[0].startswith('.')}

            def run(script, flags):
                result = run_python(script, flags, vault, env)
                self.assertEqual(result.returncode, 0, result.stderr[:500])
                return result.stdout

            before = notes()
            self.assertEqual({s.split('/')[0] for s in before}, {
                '00HomePage.md', '00-raw', '01-system', '02-library', '03-projects', '04-wiki', '05-outputs'})
            run(INSTALLER, args + ['--plan'])
            self.assertEqual(notes(), before)
            run(INSTALLER, args)
            cli = vault / 'beyin.py'
            for _ in range(3):
                run(cli, ['sync'])
            env['BEYIN_V3_CONTEXT_PROFILE'] = str(profile)

            def records(query, *extra):
                return json.loads(run(cli, ['context', query, '--json', '--no-sync', *extra]))['records']

            def project(query, *extra):
                hits = [row for row in records(query, *extra) if row['source'] == '03-projects/amber/amber.md']
                self.assertEqual(len(hits), 1)
                return hits[0]['text']

            query = 'Amber nerede kalmıştık?'
            current = project(query)
            self.assertIn('06:00', current)
            self.assertNotIn('03:40', current)
            self.assertIn('etiketi doğrula', current)
            past = project('Amber eskiden nasıldı?')
            self.assertIn('03:40', past)
            self.assertNotIn('06:00', past)
            default = project(query, '--no-profile')
            self.assertIn('03:40', default)
            self.assertIn('06:00', default)
            device = project('Amber hangi sürüm kurulu?')
            self.assertIn('1.0.0', device)
            self.assertNotIn('03:40', device)
            threads = [row for row in records('Amber hangi projeler açık?')
                       if row['source'] == '01-system/continuity/Active Threads.md']
            self.assertEqual(len(threads), 1)
            self.assertIn('Amber', threads[0]['text'])
            self.assertNotIn('ClosedMarker', threads[0]['text'])
            self.assertIn('RawMarker', (vault / '00-raw/input.md').read_text(encoding='utf-8'))
            self.assertFalse(any(row['source'].startswith('00-raw/') for row in records('RawMarker')))
            self.assertEqual(notes(), before)


if __name__ == '__main__':
    unittest.main()

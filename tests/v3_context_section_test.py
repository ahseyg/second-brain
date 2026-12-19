"""Installed CLI: opt-in Markdown section scope without changing ordinary context."""
import json
from pathlib import Path
import tempfile
import unittest

from v3_package_helpers import install, isolated_env, run_python


class SectionContextTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.vault = root / 'vault'
        self.vault.mkdir()
        self.env = isolated_env(root / 'home')
        result = install(self.vault, root / 'state', self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.note = self.vault / 'schedule.md'
        self.note.write_text('## Güncel karar\nAmber calibration 06:00. Verify report.\n'
                             '## Tarihsel kanıt\nAmber calibration 03:40. Closed.\n', encoding='utf-8')

    def context(self, *args):
        result = run_python(self.vault / 'beyin.py', ['context', *args, '--json'], self.vault, self.env)
        self.assertEqual(result.returncode, 0, (result.stderr, result.stdout[:400]))
        return json.loads(result.stdout)['records']

    def role(self, role):
        profile = self.vault.parent / 'roles.json'
        profile.write_text(json.dumps({'current': ['Güncel durum', 'Durum'],
                                       'past': ['Geçmiş', 'Tarihsel kanıt']}), encoding='utf-8')
        return self.context('Amber', '--section-role', role, '--section-map', str(profile))

    def test_local_roles_match_different_layouts_and_keep_source_labels(self):
        self.note.write_text('## Güncel durum\nAmber 06:00\n## Geçmiş\nAmber 03:40\n', encoding='utf-8')
        other = self.vault / 'other.md'
        other.write_text('## Tarihsel kanıt\nAmber 03:40\n## Durum — 18.12.2026\nAmber 06:00\n', encoding='utf-8')
        now = self.role('current')
        self.assertEqual({r['section'] for r in now}, {'Güncel durum', 'Durum — 18.12.2026'})
        self.assertTrue(all('06:00' in r['text'] and '03:40' not in r['text'] for r in now))
        past = self.role('past')
        self.assertEqual({r['section'] for r in past}, {'Geçmiş', 'Tarihsel kanıt'})
        self.assertNotIn('06:00', str(past))
        self.assertEqual(self.context('Amber', '--section', 'Durum'), [])

    def test_role_skips_conflicts_invalid_dates_and_other_suffixes(self):
        self.note.write_text('## Durum — 2026-12-17\nAmber first\n## Güncel durum\nAmber second\n', encoding='utf-8')
        self.assertEqual(self.role('current'), [])
        self.note.write_text('## Durum — 31.02.2026\nAmber invalid\n', encoding='utf-8')
        self.assertEqual(self.role('current'), [])
        self.note.write_text('## Durum — arşiv\nAmber older\n## Durum — 2026-12-17\nAmber current\n', encoding='utf-8')
        records = self.role('current')
        self.assertEqual(records[0]['section'], 'Durum — 2026-12-17')
        self.assertNotIn('older', str(records))

    def test_invalid_role_requests_fail_closed(self):
        profile = self.vault.parent / 'bad.json'
        profile.write_text('{"current": "bad"}', encoding='utf-8')
        for flags in (['--section-map', profile], ['--section-role', 'current'],
                      ['--section-role', 'current', '--section-map', profile],
                      ['--section-role', 'missing', '--section-map', profile]):
            result = run_python(self.vault / 'beyin.py', ['context', 'Amber', '--json', *flags], self.vault, self.env)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b'03:40', result.stdout + result.stderr)

    def test_selects_before_ranking_and_preserves_default(self):
        original = self.context('Amber')
        self.assertIn('03:40', original[0]['text'])
        self.assertIn('06:00', original[0]['text'])
        current = self.context('Amber', '--section', 'Güncel karar', '--no-sync')
        self.assertEqual(current[0]['source'], 'schedule.md')
        self.assertIn('06:00. Verify report.', current[0]['text'])
        self.assertNotIn('03:40', str(current))
        self.assertEqual(self.context('Closed', '--section', 'Güncel karar'), [])
        self.assertEqual(self.context('Amber', '--no-sync'), original)

    def test_history_is_explicit_and_missing_or_duplicate_never_falls_back(self):
        old = self.context('Amber', '--section', 'Tarihsel kanıt')
        self.assertEqual(old[0]['section'], 'Tarihsel kanıt')
        self.assertIn('03:40', old[0]['text'])
        self.assertNotIn('06:00', str(old))
        self.assertEqual(self.context('Amber', '--section', 'Missing'), [])
        self.note.write_text('## Now\nAmber one\n## Now\nAmber two\n', encoding='utf-8')
        self.assertEqual(self.context('Amber', '--section', 'Now'), [])

    def test_subheadings_and_fences_are_content_but_next_heading_ends_scope(self):
        self.note.write_text('## Now\nAmber live\n```md\n## Now\n```\n### Steps\nVerify report.\n'
                             '  ## Archive\nAmber obsolete\n', encoding='utf-8')
        current = self.context('Amber', '--section', 'Now')
        self.assertIn('Verify report.', current[0]['text'])
        self.assertNotIn('obsolete', str(current))
        self.assertIn('obsolete', self.context('Amber', '--section', 'Archive')[0]['text'])

    def test_does_not_read_private_stale_or_superseded_notes(self):
        self.note.write_text('---\nvisibility: private\n---\n## Now\nAmber private\n', encoding='utf-8')
        self.assertEqual(self.context('Amber', '--section', 'Now'), [])
        self.note.write_text('## Now\nAmber original\n', encoding='utf-8')
        self.assertTrue(self.context('Amber', '--section', 'Now'))
        self.note.write_text('## Now\nAmber changed\n', encoding='utf-8')
        self.assertEqual(self.context('Amber', '--section', 'Now', '--no-sync'), [])
        (self.vault / 'next.md').write_text('---\nsupersedes: ["schedule.md"]\n---\n## Future\nAmber next\n',
                                            encoding='utf-8')
        self.assertEqual(self.context('Amber', '--section', 'Now'), [])
        self.assertTrue(self.context('Amber', '--section', 'Future'))


if __name__ == '__main__':
    unittest.main()

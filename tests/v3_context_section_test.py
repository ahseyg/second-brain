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

    def enable_profile(self):
        profile = self.vault.parent / 'profile.json'
        profile.write_text(json.dumps({
            'current': ['Status', 'Durum'], 'past': ['History'],
            '$routes': {'current': ['nerede kalmıştık', 'son durum'], 'past': ['eskiden']},
            '$latest_topics': ['build'],
        }), encoding='utf-8')
        self.env['BEYIN_V3_CONTEXT_PROFILE'] = str(profile)
        self.note.write_text('## Durum — 2026-12-03\nAmber\n> [!success] 1.0.0 build — 2026-12-01\n> retired\n\n'
                             '> [!success] 1.1.0 build — 2026-12-02\n> live\n\n## History\nAmber\n'
                             '> [!success] 1.0.0 build — 2026-12-01\n> original\n\n'
                             '> [!success] 1.1.0 build — 2026-12-02\n> previous\n', encoding='utf-8')
        return profile

    def test_profile_routes_local_questions_without_filtering_history(self):
        self.enable_profile()
        now = self.context('Amber: nerede kalmıştık?')[0]
        self.assertEqual(now.get('section'), 'Durum — 2026-12-03')
        self.assertIn('live', now['text'])
        self.assertNotIn('retired', now['text'])
        self.assertNotIn('original', now['text'])
        past = self.context('Amber ESKİDEN nasıldı?', '--no-sync')[0]
        self.assertEqual(past['section'], 'History')
        self.assertIn('original', past['text'])
        self.assertIn('previous', past['text'])
        self.assertNotIn('live', past['text'])

    def test_profile_is_opt_in_and_explicit_scope_wins(self):
        self.enable_profile()
        self.assertNotIn('section', self.context('Amber eskidendi')[0])
        record = self.context('Amber son durum', '--section', 'History')[0]
        self.assertEqual(record['section'], 'History')
        self.assertIn('original', record['text'])
        self.assertNotIn('section', self.context('Amber son durum', '--no-profile')[0])
        del self.env['BEYIN_V3_CONTEXT_PROFILE']
        self.assertNotIn('section', self.context('Amber son durum')[0])

    def test_profile_refuses_mixed_queries_and_malformed_maps_before_sync(self):
        profile = self.enable_profile()
        for query, extra in [('Amber son durum ve eskiden', []), ('Amber son durum', ['--also', 'eskiden']),
                             ('Amber son durum', [])]:
            if not extra and query.endswith('durum'):
                profile.write_text('{"$routes":{"current":["son durum"]}}', encoding='utf-8')
            result = run_python(self.vault / 'beyin.py', ['context', query, '--json', *extra], self.vault, self.env)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b'retired', result.stdout + result.stderr)
            self.assertNotIn(str(profile), (result.stdout + result.stderr).decode('utf-8'))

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

    def test_latest_per_topic_keeps_independent_work_and_original_source(self):
        rows = ['> [!todo] Lab — 20.11.2026\n> Amber backlog',
                '> [!todo] Audit — 2026-12-03\n> Amber pending',
                '> [!success] 1.0.0 build — 20.11.2026\n> obsolete',
                '> [!success] 1.1.0 build — 2026-12-02\n> current',
                '> [!todo] 0.9.0 build — 01.11.2026\n> independent',
                '> [!success] 1.0.0 shipped — 03.11.2026\n> installed']
        args = ('--section', 'Status', '--latest-topic', 'build')
        for items in (rows, rows[::-1]):
            self.note.write_text('## Status\n\n' + '\n\n'.join(items), encoding='utf-8')
            before = self.note.read_bytes()
            record = self.context('Amber', *args)[0]
            for word in ('backlog', 'pending', 'current', 'independent', 'installed'):
                self.assertIn(word, record['text'])
            self.assertNotIn('obsolete', record['text'])
            self.assertEqual(self.context('obsolete', *args, '--no-sync'), [])
            self.assertIn('obsolete', self.context('Amber', '--section', 'Status')[0]['text'])
            self.assertEqual(self.note.read_bytes(), before)

    def test_latest_topic_retains_ties_unknown_dates_examples_and_other_subsections(self):
        self.note.write_text('## Status\nAmber\n> [!todo] Lab — 01.12.2026\n> retired\n\n'
                             '> [!todo] Lab — 02.12.2026\n> first\n\n> [!todo] Lab — 2026-12-02\n> second\n\n'
                             '> [!todo] Lab — 31.02.2026\n> invalid\n\n> [!todo] Lab\n> undated\n\n'
                             '```md\n> [!todo] Lab — 2026-12-03\n> example\n```\n'
                             '### Other\n> [!todo] Lab — 2026-12-04\n> unrelated\n', encoding='utf-8')
        record = self.context('Amber', '--section', 'Status', '--latest-topic', 'Lab')[0]
        self.assertNotIn('retired', record['text'])
        for word in ('first', 'second', 'invalid', 'undated', 'example', 'unrelated'):
            self.assertIn(word, record['text'])
        self.assertEqual(record['topic_ties'], 1)

    def test_older_block_stops_at_an_adjacent_untitled_callout(self):
        self.note.write_text('## Status\nAmber\n> [!success] build — 2026-12-01\n> obsolete\n'
                             '> [!todo]\n> independent\n\n> [!success] build — 2026-12-02\n> current\n',
                             encoding='utf-8')
        record = self.context('Amber', '--section', 'Status', '--latest-topic', 'build')[0]
        self.assertNotIn('obsolete', record['text'])
        self.assertIn('> [!todo]', record['text'])
        self.assertIn('independent', record['text'])

    def test_latest_topic_needs_a_section(self):
        result = run_python(self.vault / 'beyin.py', ['context', 'Amber', '--latest-topic', 'Lab', '--json'],
                            self.vault, self.env)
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

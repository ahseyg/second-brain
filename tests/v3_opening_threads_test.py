"""Opt-in opening sections are read only from trusted, source-verified nested notes."""
import json
from pathlib import Path
import tempfile
import unittest

from v3_package_helpers import install, isolated_env, run_python


class OpeningThreadsPilotTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='opening-threads-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.vault = self.root / 'vault'
        self.vault.mkdir()
        self.state = self.root / 'state'
        self.env = isolated_env(self.root / 'home')
        self.env.update(TMPDIR=self.env['TMP'], BEYIN_UPDATES_OFF='1')
        (self.vault / '.beyin-parts.json').write_text(
            json.dumps({'version': 1, 'parts': {'seed/companion': 'off'}}), encoding='utf-8')
        installed = install(self.vault, self.state, self.env)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.source_dir = self.vault / 'knowledge' / 'nested'
        self.source_dir.mkdir(parents=True)
        self.source = self.source_dir / 'Threads.md'
        self.source.write_text('## Sistem\nSISTEM_CANARY güncel durum.\n\n'
                               '## Projeler\nPROJE_CANARY açık iş.\n\n'
                               '## Limit sonu bakılabilecekler\nLATER_CANARY\n\n'
                               '## Kapananlar\nKAPALI_CANARY geçmiş.\n', encoding='utf-8')
        self.sync()
        self.config = self.root / 'opening.json'
        self.write_config(['Sistem', 'Projeler'])

    def write_config(self, headings, source_dir='knowledge/nested', source_name='Threads.md'):
        self.config.write_text(json.dumps({'source_directory': source_dir, 'source_name': source_name,
                                           'headings': headings}), encoding='utf-8')

    def opening(self, config=None, harness='claude'):
        env = dict(self.env)
        if config is not None:
            env['BEYIN_V3_OPENING_THREADS_CONFIG'] = str(config)
        payload = {'hook_event_name': 'SessionStart', 'session_id': 'synthetic-session',
                   'cwd': str(self.vault)}
        result = run_python(self.vault / '.claude/scripts/beyin_v3_hook.py',
                            ['--vault', self.vault, '--state', self.state, '--harness', harness],
                            self.root, env, payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)['hookSpecificOutput']['additionalContext']

    def sync(self):
        result = run_python(self.vault / 'beyin.py', ['sync'], self.vault, self.env)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nested_active_threads_refresh_and_single_source(self):
        active = self.vault / '01-system' / 'continuity' / 'Active Threads.md'
        active.parent.mkdir(parents=True)
        self.source.rename(active)
        self.write_config(['Sistem', 'Projeler'], '01-system/continuity', active.name)
        self.sync()
        for harness in ('claude', 'codex', 'hermes'):
            with self.subTest(harness=harness):
                text = self.opening(self.config, harness)
                self.assertEqual(text.count('SISTEM_CANARY'), 1)
                self.assertEqual(text.count('PROJE_CANARY'), 1)
                self.assertEqual(text.count('\n[01-system/continuity/Active Threads.md]\n'), 1)
                self.assertNotIn('LATER_CANARY', text)
                self.assertNotIn('KAPALI_CANARY', text)
        current = active.read_text(encoding='utf-8').replace('PROJE_CANARY', 'NEW_MARKER')
        active.write_text(current, encoding='utf-8')
        self.assertNotIn('PROJE_CANARY', self.opening(self.config))
        self.sync()
        fresh = self.opening(self.config)
        self.assertEqual(fresh.count('NEW_MARKER'), 1)
        self.assertNotIn('KAPALI_CANARY', fresh)
        active.write_text(current + '\n## Sistem\nDuplicate\n', encoding='utf-8')
        self.sync()
        ambiguous = self.opening(self.config)
        self.assertNotIn('NEW_MARKER', ambiguous)
        self.assertNotIn('KAPALI_CANARY', ambiguous)

    def test_explicit_off_and_config_select_only_named_sections(self):
        text = self.opening(self.config)
        self.assertIn('SISTEM_CANARY', text)
        self.assertIn('PROJE_CANARY', text)
        self.assertNotIn('KAPALI_CANARY', text)

    def test_missing_opt_in_keeps_default_opening_untouched(self):
        text = self.opening()
        self.assertNotIn('SISTEM_CANARY', text)
        self.assertNotIn('PROJE_CANARY', text)

    def test_ambiguous_or_missing_heading_fails_closed_without_whole_note_fallback(self):
        for headings in (['Sistem', 'Sistem'], ['Yok']):
            with self.subTest(headings=headings):
                self.write_config(headings)
                text = self.opening(self.config)
                self.assertNotIn('SISTEM_CANARY', text)
                self.assertNotIn('PROJE_CANARY', text)
                self.assertNotIn('KAPALI_CANARY', text)

    def test_missing_source_directory_fails_closed(self):
        self.write_config(['Sistem'], source_dir='knowledge/absent')
        text = self.opening(self.config)
        self.assertNotIn('SISTEM_CANARY', text)
        self.assertNotIn('KAPALI_CANARY', text)

    def test_stale_source_fails_closed(self):
        self.source.write_text(self.source.read_text(encoding='utf-8') + '\nSTALE_EDIT\n', encoding='utf-8')
        text = self.opening(self.config)
        self.assertNotIn('SISTEM_CANARY', text)
        self.assertNotIn('STALE_EDIT', text)

    def test_private_and_untrusted_sources_are_not_opened(self):
        original = self.source.read_text(encoding='utf-8')
        for marker in ('visibility: private', 'trust: untrusted'):
            with self.subTest(marker=marker):
                self.source.write_text(f'---\n{marker}\n---\n' + original, encoding='utf-8')
                self.sync()
                text = self.opening(self.config)
                self.assertNotIn('SISTEM_CANARY', text)
                self.assertNotIn('PROJE_CANARY', text)

    def test_pilot_does_not_run_when_companion_is_not_explicitly_off(self):
        (self.vault / '.beyin-parts.json').unlink()
        # Normal retrieval may include this note. Compare against the actual default,
        # excluding the clock in the receipt, and forbid a second, selected block.
        baseline = self.opening()
        text = self.opening(self.config)
        self.assertIn('Use AGENTS.md companion protocol.', baseline)
        self.assertEqual(text.partition('\n')[2], baseline.partition('\n')[2])
        self.assertNotIn('\n[knowledge/nested/Threads.md]\n', text)

    def test_relative_config_path_is_not_an_opt_in(self):
        self.assertNotIn('SISTEM_CANARY', self.opening(self.config.name))

    def test_invalid_or_duplicate_configuration_is_ignored(self):
        for directory in ('knowledge/../knowledge/nested', 'knowledge//nested', r'knowledge\nested'):
            with self.subTest(directory=directory):
                self.write_config(['Sistem'], directory)
                self.assertNotIn('SISTEM_CANARY', self.opening(self.config))
        self.write_config(['Sistem'])
        valid = self.config.read_text(encoding='utf-8')
        for bad in ('{', '{"headings": [],' + valid[1:], valid + ' ' * 16384):
            self.config.write_text(bad, encoding='utf-8')
            self.assertNotIn('SISTEM_CANARY', self.opening(self.config))

    def test_config_link_is_rejected(self):
        link = self.root / 'alias.json'
        try:
            link.symlink_to(self.config)
        except OSError as error:
            if getattr(error, 'winerror', None) != 1314:
                raise
            # Windows may not grant symlink privileges. Exercise a directory
            # reparse point instead, with both ends inside this test's root.
            import _winapi
            real = self.root / 'settings'
            real.mkdir()
            self.config.rename(real / self.config.name)
            alias = self.root / 'alias'
            _winapi.CreateJunction(str(real), str(alias))
            self.addCleanup(alias.rmdir)
            link = alias / self.config.name
        self.assertTrue(link.is_file())
        self.assertNotIn('SISTEM_CANARY', self.opening(link))


if __name__ == '__main__':
    unittest.main()

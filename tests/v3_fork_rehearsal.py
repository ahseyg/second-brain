"""Exercise two reviewed local Git trees on a disposable numbered vault, never a real vault."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

from v3_package_helpers import ROOT, isolated_env, run_python, snapshot


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, timeout=120).decode().strip()


def source(tree, target):
    archive = target.with_suffix('.zip')
    git('archive', '--format=zip', '--output', str(archive), tree)
    with zipfile.ZipFile(archive) as release:
        release.extractall(target)
    version = (target / 'VERSION').read_text(encoding='utf-8').strip()
    require(re.fullmatch(r'3\.[0-9]+\.[0-9]+', version), 'Not a stable v3 tree')
    return version


def rehearse(base, root):
    require(re.fullmatch('[0-9a-f]{40}', base) and git('cat-file', '-t', base) == 'commit',
            'Use the full SHA of the last trusted fork commit')
    require(git('merge-base', base, 'HEAD') == base, 'Baseline must be a trusted ancestor or HEAD')
    require(not git('diff', '--name-only'), 'Unstaged changes: review and stage first')
    tree = git('write-tree')
    previous, candidate = root / 'previous', root / 'candidate'
    old, new = source(base, previous), source(tree, candidate)
    require(tuple(map(int, old.split('.'))) < tuple(map(int, new.split('.'))), 'Expected a version increase')
    example = candidate / 'docs/v3/examples/numbered-vault'
    vault = root / 'vault'
    state = root / 'state'
    shutil.copytree(example / 'vault', vault)
    parts = vault / '.beyin-parts.json'
    shutil.copyfile(example / 'parts.json', parts)
    profile = root / 'questions.json'
    shutil.copyfile(example / 'questions.json', profile)
    env = isolated_env(root / 'home')
    env.update(BEYIN_UPDATES_OFF='1', BEYIN_V3_CONTEXT_PROFILE=str(profile), TMPDIR=env['TMP'])
    cli = vault / 'beyin.py'
    core = vault / '.claude/scripts/beyin_v3.py'
    package = root / 'update.zip'

    def run(script, *args):
        p = run_python(script, args, vault, env)
        require(p.returncode == 0, f'{script.name} {args[0]} failed: {p.stderr[:260]!r} {p.stdout[:120]!r}')
        return json.loads(p.stdout)

    def protected():
        return {name: digest for name, digest in snapshot(vault).items()
                if name == parts.name or (name.endswith('.md') and not name.startswith('.'))}

    original = protected()
    require('00-raw/input.md' in original, 'Missing raw input control')

    def check(version):
        require((vault / '.beyin-version').read_text().strip() == version, 'Wrong installed version')
        run(cli, 'sync')

        def query(question):
            return run(cli, 'context', question, '--json', '--no-sync')['records']

        for question, expected, forbidden in [('Amber nerede kalmıştık?', '06:00', '03:40'),
                                              ('Amber eskiden nasıldı?', '03:40', '06:00')]:
            hits = [row['text'] for row in query(question) if row['source'] == '03-projects/amber/amber.md']
            require(len(hits) == 1 and expected in hits[0] and forbidden not in hits[0], 'Routing changed')
        require(not any(row['source'].startswith('00-raw/') for row in query('RawMarker')), 'Raw input indexed')
        require(protected() == original and profile.read_bytes() == (example / 'questions.json').read_bytes(),
                'Notes or configuration changed')

    args = ['--vault', vault, '--state', state, '--exclude-component', 'agents_block',
            '--exclude-component', 'harnesses/antigravity', '--index-exclude-dir', '00-raw']
    run(previous / 'scripts/install_v3.py', *args)
    check(old)
    old_core = core.read_bytes()
    built = run(candidate / 'scripts/build_v3_release.py', '--version', new, '--output', package)
    require(hashlib.sha256(package.read_bytes()).hexdigest() == built['sha256'], 'Package checksum mismatch')
    before = snapshot(vault), snapshot(state)
    require(run(cli, 'update', '--plan', '--package', package)['status'] == 'plan', 'No update plan')
    require(before == (snapshot(vault), snapshot(state)), 'Plan changed the installation')
    require(run(cli, 'update', '--package', package)['status'] == 'updated', 'Update failed')
    check(new)
    require(core.read_bytes() == (candidate / 'template/.claude/scripts/beyin_v3.py').read_bytes(),
            'Candidate runtime differs from source')
    require(run(cli, 'rollback')['status'] == 'rolled_back', 'Rollback failed')
    check(old)
    require(core.read_bytes() == old_core, 'Rollback did not restore the previous runtime')
    require(git('write-tree') == tree, 'Candidate index changed during rehearsal')
    return dict(status='passed', baseline=base, tree=tree, versions=[old, new, old],
                checks=['notes', 'parts', 'profile', 'routing', 'raw exclusion', 'plan', 'core rollback'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', help='trusted full commit SHA before the upgrade')
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='fork-check-') as tmp:
        print(json.dumps(rehearse(options.baseline, Path(tmp).resolve()), indent=2))

#!/usr/bin/env python3
"""Compare a stable upstream release with this Git checkout, without moving any refs."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request


REMOTE = 'https://github.com/avenoxai/avenoxbeyin.git'
LATEST = 'https://api.github.com/repos/avenoxai/avenoxbeyin/releases/latest'
STABLE = re.compile(r'v3\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)')
SHA = re.compile('[0-9a-f]{40}')


def run(*args, allowed=(0,)):
    result = subprocess.run(['git', *args], capture_output=True, timeout=120,
                            env=dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never'))
    if result.returncode not in allowed:
        raise ValueError('Git operation failed: ' + args[0])
    return result


def git(*args):
    return run(*args).stdout.decode('utf-8').rstrip('\n')


def latest():
    with urllib.request.urlopen(LATEST, timeout=20) as response:
        release = json.load(response)
    tag = release['tag_name']
    if release['draft'] or release['prerelease'] or not STABLE.fullmatch(tag):
        raise ValueError('Expected a stable v3 release')
    ref = 'refs/tags/' + tag
    refs = {name: sha for sha, name in (line.split() for line in
            git('ls-remote', '--tags', REMOTE, ref, ref + '^{}').splitlines())}
    revision = refs.get(ref + '^{}', refs.get(ref, ''))
    if not SHA.fullmatch(revision):
        raise ValueError('Release tag not found')
    if run('cat-file', '-e', revision + '^{commit}', allowed=(0, 1, 128)).returncode:
        git('fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', REMOTE, ref)
    if 'v' + git('show', revision + ':VERSION').strip() != tag:
        raise ValueError('Release tag does not match VERSION')
    return revision


def compare(revision):
    if not SHA.fullmatch(revision) or git('cat-file', '-t', revision) != 'commit':
        raise ValueError('Expected a full commit ID')
    head = git('rev-parse', 'HEAD')
    base = git('merge-base', '--all', head, revision)
    if not SHA.fullmatch(base):
        raise ValueError('Expected one common ancestor')
    version = 'v' + git('show', revision + ':VERSION').strip()
    report = dict(head=head, release=version, upstream=revision, base=base,
                  incoming=int(git('rev-list', '--count', head + '..' + revision)),
                  downstream=int(git('rev-list', '--count', revision + '..' + head)))
    if base == revision:
        return dict(report, status='included')

    def paths(tip):
        names = git('diff', '--name-only', '--no-renames', '-z', base, tip)
        return set(names.split('\0')) - {''}

    upstream = paths(revision)
    report.update(shared_paths=sorted(upstream & paths(head)), incoming_paths=sorted(upstream),
                  commits=git('log', '--reverse', '--format=%h %s', head + '..' + revision).splitlines())
    merge = run('merge-tree', '--write-tree', head, revision, allowed=(0, 1))
    if merge.returncode:
        return dict(report, status='conflict')
    return dict(report, status='review', tree=merge.stdout.decode().splitlines()[0])


def prepare(report, target):
    if report['dirty']:
        raise ValueError('Commit or finish local work before preparing a candidate')
    if not target.is_absolute() or target.is_symlink() or target.exists():
        raise ValueError('Use a new, absolute destination outside the checkout')
    parent = target.parent.resolve(strict=True)
    if not parent.is_dir() or parent.is_relative_to(Path.cwd().resolve()) or target.name in ('', '..'):
        raise ValueError('Choose a separate existing parent directory')
    path = str(parent / target.name)
    Path(path).mkdir()  # Claim a new destination before invoking Git.
    git('worktree', 'add', '--detach', path, report['head'])
    git('-C', path, '-c', 'user.name=Local preview', '-c', 'user.email=preview@example.invalid',
        'merge', '--no-ff', '--no-commit', report['upstream'])
    if git('-C', path, 'write-tree') != report['tree'] or git('-C', path, 'rev-parse', 'MERGE_HEAD') != report['upstream']:
        raise ValueError('Candidate differs from preview; inspect the separate worktree')
    report['status'] = 'prepared'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local', metavar='SHA', help='compare a local commit offline instead of GitHub latest')
    parser.add_argument('--prepare', type=Path, metavar='NEW_PATH',
                        help='stage the reviewed --local commit in a separate detached worktree')
    args = parser.parse_args()
    try:
        if git('rev-parse', '--is-shallow-repository') != 'false' or git('rev-parse', '--show-prefix'):
            raise ValueError('Run from the root of a full clone')
        if args.local is None and (Path.cwd().resolve() != Path(__file__).resolve().parents[1]
                                   or git('branch', '--show-current') != 'integration'):
            raise ValueError('Run from the integration checkout')
        if args.prepare and not args.local:
            raise ValueError('--prepare requires a reviewed --local commit')
        report = compare(latest() if args.local is None else args.local)
        report['dirty'] = bool(git('status', '--porcelain'))
        if args.prepare and report['status'] == 'review':
            prepare(report, args.prepare)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'error', 'reason': str(error) if type(error) is ValueError
                          else type(error).__name__}))
        return 2
    print(json.dumps(report, indent=2))
    return int(report['status'] == 'conflict')


if __name__ == '__main__':
    raise SystemExit(main())

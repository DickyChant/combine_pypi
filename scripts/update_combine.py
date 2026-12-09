#!/usr/bin/env python3
"""Merge an upstream release with our packaging changes before re-vendoring."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PATHS = ('CMakeLists.txt', 'LICENSE', 'bin', 'interface', 'src', 'python', 'scripts', 'data')


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()


def copy_sources(source, destination):
    for name in PATHS:
        src, dst = source / name, destination / name
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.exists():
            dst.unlink()
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.exists():
            shutil.copy2(src, dst)
    for name in ('ci', 'tutorials'):
        shutil.rmtree(destination / 'data' / name, ignore_errors=True)
    for path in (destination / 'data').rglob('*.root'):
        path.unlink()


def update(project, tag, upstream):
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise ValueError(f'Expected a stable release tag, got {tag!r}')
    vendor = project / 'vendor/CombinedLimit'
    provenance = dict(line.split(': ', 1) for line in (vendor / 'UPSTREAM_COMMIT').read_text().splitlines())
    if tag == provenance['tag']:
        return
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / 'upstream'
        subprocess.run(['git', 'clone', '--quiet', '--filter=blob:none', upstream, str(repo)], check=True)
        git(repo, 'config', 'user.name', 'github-actions[bot]')
        git(repo, 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
        git(repo, 'checkout', '--detach', provenance['commit'])
        # Overlay the tracked subset on the old upstream tree. Git can then
        # recognize fixes already present in the new release during the merge.
        for name in PATHS:
            source, destination = vendor / name, repo / name
            if source.is_dir():
                shutil.copytree(source, destination, dirs_exist_ok=True)
            elif source.exists():
                shutil.copy2(source, destination)
        git(repo, 'add', '--all')
        git(repo, 'commit', '--allow-empty', '-m', 'Apply wheel packaging changes and backports')
        commit = git(repo, 'rev-parse', f'{tag}^{{commit}}')
        # A conflict fails before modifying the project; never discard a patch.
        git(repo, 'merge', '--no-edit', commit)
        copy_sources(repo, vendor)
    (vendor / 'UPSTREAM_COMMIT').write_text(f'tag: {tag}\ncommit: {commit}\nsource: {upstream}\n')
    version = tag.removeprefix('v')
    path = project / 'pyproject.toml'
    text = re.sub(r'^version = "[^"]+"', f'version = "{version}"', path.read_text(), count=1, flags=re.M)
    text = text.replace(f'CombinedLimit/{provenance["tag"]}/', f'CombinedLimit/{tag}/')
    path.write_text(text)
    path = project / 'VENDORED.md'
    text = path.read_text().replace(f'tag `{provenance["tag"]}`', f'tag `{tag}`', 1).replace(f'`{provenance["commit"]}`', f'`{commit}`', 1)
    text = text.replace('Backported upstream fix (version', 'Historical backport (original wheel version')
    text += f'\nUpgrade to `{tag}`: upstream was merged with the existing packaging changes.\nReview the historical backport notes against this release before merging the PR.\n'
    path.write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('--project', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--upstream', default='https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit')
    args = parser.parse_args()
    update(args.project, args.tag, args.upstream)

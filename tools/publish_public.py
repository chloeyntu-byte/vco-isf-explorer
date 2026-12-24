#!/usr/bin/env python3
"""Export the public tree of this repository (docs/OVERLAY.md, "Publishing").

    python3.11 tools/publish_public.py --out DIR [--ref HEAD] [--scan RELEASE_SCAN.py] [--compare CHECKOUT]
                                       [--commit-to CHECKOUT --message TEXT --author-name N --author-email E]

The export is the committed tree of --ref, byte for byte, without ``private/`` and without the paths listed
under ``exclude`` in ``private/publish.json``. Uncommitted edits are not exported. --scan runs a release scan on
the export (``python3 SCAN DIR [--allow DIR/.oss-allow]``; a non-zero exit fails the publish). --compare lists
the files that differ from another checkout (its working tree, .git ignored). --commit-to copies the export into
a clean git checkout, removes the tracked files that are no longer exported and commits there. Nothing is pushed.
"""
import argparse
import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = 'private/'


def _git(*args, cwd=None):
    out = subprocess.run(['git', *args], cwd=str(cwd or ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if out.returncode:
        raise SystemExit('git %s: %s' % (args[0], out.stderr.decode('utf-8', 'replace').strip()))
    return out.stdout


def tree(ref='HEAD'):
    """Committed files of ``ref``: {path: (mode, blob id)}."""
    rows = {}
    for line in _git('ls-tree', '-r', '-z', ref).decode('utf-8').split('\0'):
        if line:
            meta, _, name = line.partition('\t')
            mode, _, blob = meta.split()
            rows[name] = (mode, blob)
    return rows


def excludes(ref='HEAD'):
    """Excluded path prefixes / globs: private/ and the list in private/publish.json at ``ref``."""
    if 'private/publish.json' not in tree(ref):
        return [PRIVATE]
    data = json.loads(_git('show', ref + ':private/publish.json').decode('utf-8'))
    return [PRIVATE] + [str(x) for x in data.get('exclude') or []]


def excluded(rel, patterns):
    return any(rel.startswith(p) if p.endswith('/') else fnmatch.fnmatch(rel, p) for p in patterns)


def _blobs(ids):
    """Contents of the given blobs, in order (git cat-file --batch)."""
    out = subprocess.run(['git', 'cat-file', '--batch'], cwd=str(ROOT), input='\n'.join(ids).encode() + b'\n',
                         stdout=subprocess.PIPE, check=True).stdout
    start = 0
    for blob in ids:
        end = out.index(b'\n', start)
        name, kind, size = out[start:end].decode().split()
        assert (name, kind) == (blob, 'blob')
        start = end + 1 + int(size) + 1
        yield out[end + 1:start - 1]


def export(ref, out):
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit('output folder %s is not empty' % out)
    out.mkdir(parents=True, exist_ok=True)
    patterns = excludes(ref)
    rows = {name: row for name, row in tree(ref).items() if not excluded(name, patterns)}
    for (name, (mode, _)), content in zip(rows.items(), _blobs([blob for _, blob in rows.values()])):
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if mode == '120000':
            os.symlink(content.decode('utf-8'), str(dest))
            continue
        dest.write_bytes(content)
        dest.chmod(0o755 if mode == '100755' else 0o644)
    return sorted(rows)


def tree_files(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix() for p in folder.rglob('*')
            if (p.is_file() or p.is_symlink()) and '.git' not in p.relative_to(folder).parts}


def compare(out, other):
    a, b = tree_files(out), tree_files(other)
    changed = sorted(f for f in a & b if (Path(out) / f).read_bytes() != (Path(other) / f).read_bytes())
    return {'only_export': sorted(a - b), 'only_other': sorted(b - a), 'changed': changed}


def commit_to(out, target, message, name, email):
    target = Path(target)
    if not (target / '.git').exists():
        raise SystemExit('%s is not a git checkout' % target)
    if _git('status', '--porcelain', cwd=target).strip():
        raise SystemExit('%s has uncommitted changes' % target)
    files = tree_files(out)
    for f in _git('ls-files', '-z', cwd=target).decode('utf-8').split('\0'):
        if f and f not in files:
            (target / f).unlink()
    for f in sorted(files):
        dest = target / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            dest.unlink()
        shutil.copy2(str(Path(out) / f), str(dest), follow_symlinks=False)
    _git('add', '-A', '.', cwd=target)
    if not _git('status', '--porcelain', cwd=target).strip():
        return None
    _git('-c', 'user.name=' + name, '-c', 'user.email=' + email, 'commit', '-q', '-m', message, cwd=target)
    return _git('rev-parse', 'HEAD', cwd=target).decode().strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--ref', default='HEAD')
    ap.add_argument('--scan', help='release scan script, run as: python3 SCAN OUT')
    ap.add_argument('--compare')
    ap.add_argument('--commit-to')
    ap.add_argument('--message', default='Publish')
    ap.add_argument('--author-name')
    ap.add_argument('--author-email')
    a = ap.parse_args(argv)
    if a.commit_to and not (a.author_name and a.author_email):
        ap.error('--commit-to needs --author-name and --author-email')
    report = {'ref': _git('rev-parse', a.ref).decode().strip(), 'out': str(Path(a.out).resolve()),
              'excluded': excludes(a.ref)}
    report['files'] = len(export(a.ref, a.out))
    status = 0
    if a.scan:
        cmd = [sys.executable, a.scan, a.out]
        if (Path(a.out) / '.oss-allow').is_file():       # reviewed false positives shipped with the tree
            cmd += ['--allow', str(Path(a.out) / '.oss-allow')]
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        report['scan'] = {'exit': r.returncode, 'tail': r.stdout.decode('utf-8', 'replace')[-2000:]}
        status = 1 if r.returncode else 0
    if a.compare:
        report['compare'] = compare(a.out, a.compare)
    if a.commit_to and status == 0:
        report['commit'] = commit_to(a.out, a.commit_to, a.message, a.author_name, a.author_email)
    print(json.dumps(report, indent=2))
    return status


if __name__ == '__main__':
    sys.exit(main())

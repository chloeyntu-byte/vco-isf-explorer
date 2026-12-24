"""The public tree is this repository minus the personal files on the exclude list."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('publish_public', ROOT / 'tools/publish_public.py')
publish = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(publish)


def git(root, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args], cwd=root,
                          check=True, stdout=subprocess.PIPE).stdout.decode()


@unittest.skipUnless((ROOT / '.git').exists(), 'needs the git checkout')
class RepositoryExportTests(unittest.TestCase):
    def test_export_differs_only_by_the_excluded_personal_files(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'public'
            publish.export('HEAD', out)
            exported, committed = publish.tree_files(out), publish.tree('HEAD')
            patterns = publish.excludes('HEAD')
            missing = set(committed) - exported
            self.assertEqual(missing, {name for name in committed if publish.excluded(name, patterns)})
            self.assertEqual(exported - set(committed), set())
            for name in exported:
                mode, blob = committed[name]
                content = (out / name).read_bytes()
                self.assertEqual(hashlib.sha1(b'blob %d\0' % len(content) + content).hexdigest(), blob, name)
                self.assertEqual((out / name).stat().st_mode & 0o111 != 0, mode == '100755', name)

    def test_only_reviewed_paths_are_excluded(self):
        # Extending the list hides a difference from the public tree: it needs a change here.
        self.assertEqual(publish.excludes('HEAD'), ['private/'])


class ExportToolTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = self.base / 'repo'
        for name, text in {'a.py': 'one\n', 'bin/run': 'two\n', 'private/config/site.json': '{}',
                           'private/publish.json': '{"exclude": ["NOTES.md"]}', 'NOTES.md': 'local\n'}.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        (self.repo / 'bin/run').chmod(0o755)
        git(self.repo, 'init', '-q')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'first')
        patcher = mock.patch.object(publish, 'ROOT', self.repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_committed_bytes_and_modes_without_excluded_files(self):
        (self.repo / 'a.py').write_text('uncommitted\n')
        out = self.base / 'out'
        self.assertEqual(publish.export('HEAD', out), ['a.py', 'bin/run'])
        self.assertEqual((out / 'a.py').read_text(), 'one\n')
        self.assertTrue((out / 'bin/run').stat().st_mode & 0o100)
        with self.assertRaises(SystemExit):
            publish.export('HEAD', out)

    def test_commit_replaces_tracked_files_and_refuses_a_dirty_checkout(self):
        out, target = self.base / 'out', self.base / 'target'
        publish.export('HEAD', out)
        target.mkdir()
        (target / 'old.py').write_text('old\n')
        git(target, 'init', '-q')
        git(target, 'add', '-A')
        git(target, 'commit', '-q', '-m', 'old')
        (target / 'draft.py').write_text('draft\n')
        with self.assertRaises(SystemExit):
            publish.commit_to(out, target, 'Publish', 't', 't@example.com')
        (target / 'draft.py').unlink()
        self.assertTrue(publish.commit_to(out, target, 'Publish', 't', 't@example.com'))
        self.assertEqual(publish.compare(out, target), {'only_export': [], 'only_other': [], 'changed': []})
        self.assertIsNone(publish.commit_to(out, target, 'Publish', 't', 't@example.com'))

    def test_failed_scan_blocks_the_commit(self):
        scan = self.base / 'scan.py'
        scan.write_text('raise SystemExit(1)\n')
        with mock.patch.object(publish, 'commit_to') as commit, mock.patch.object(sys, 'stdout'):
            self.assertEqual(publish.main(['--out', str(self.base / 'out'), '--scan', str(scan), '--commit-to', 'x',
                                           '--author-name', 't', '--author-email', 't@example.com']), 1)
        commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()

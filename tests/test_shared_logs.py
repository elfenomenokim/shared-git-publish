"""Shared logs that two writers changed, and edits made while a publication runs. Temporary repositories only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = [sys.executable, '-m', 'shared_git_publish']


class SharedLogs(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='shared-logs-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.remote, self.work, self.peer = root / 'remote.git', root / 'work', root / 'peer'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', self.remote], check=True)
        subprocess.run(['git', 'init', '-q', '-b', 'main', self.work], check=True)
        self.identity(self.work)
        self.git(self.work, 'remote', 'add', 'origin', str(self.remote))

    def git(self, repo, *args):
        return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True).stdout

    def identity(self, repo):
        self.git(repo, 'config', 'user.name', 'Tester')
        self.git(repo, 'config', 'user.email', 'tester@example.invalid')

    def commit(self, repo, name, content):
        (repo / name).write_bytes(content)
        self.git(repo, 'add', '--', name)
        self.git(repo, 'commit', '-qm', 'Change ' + name)
        self.git(repo, 'push', '-q', 'origin', 'HEAD:main')

    def both_change(self, name, before, theirs, ours):
        self.commit(self.work, name, before)
        subprocess.run(['git', 'clone', '-q', self.remote, self.peer], check=True)
        self.identity(self.peer)
        self.commit(self.peer, name, theirs)
        (self.work / name).write_bytes(ours)

    def publish(self, name):
        done = subprocess.run([*CLI, 'publish', '--repo', str(self.work), '--path', name, '--message', 'Mine'],
                              capture_output=True, text=True, timeout=60)
        return done.returncode, json.loads(done.stdout)

    def on_remote(self, name):
        return self.git(self.remote, 'cat-file', 'blob', 'main:' + name)

    def test_a_log_with_a_nul_byte_changed_on_both_sides_is_a_conflict(self):
        """0.2.0 published an empty file here and answered "published"."""
        for name in ('log.jsonl', 'CHANGELOG.md'):
            with self.subTest(name):
                self.setUp()
                theirs, ours = b'theirs\n\0two\nthree\n', b'one\n\0two\nours\n'
                self.both_change(name, b'one\n\0two\nthree\n', theirs, ours)
                code, answer = self.publish(name)
                self.assertEqual((code, answer['publication']['status']), (1, 'error'), answer)
                self.assertIn('merge conflict: ' + name, answer['publication']['error'])
                self.assertEqual(self.on_remote(name), theirs)
                self.assertEqual((self.work / name).read_bytes(), ours)

    def test_a_staged_edit_of_a_log_with_a_nul_byte_is_a_conflict(self):
        before = b'one\n\0two\nthree\n'
        self.commit(self.work, 'log.jsonl', before)
        (self.work / 'log.jsonl').write_bytes(b'staged\n\0two\nthree\n')
        self.git(self.work, 'add', '--', 'log.jsonl')
        (self.work / 'log.jsonl').write_bytes(b'staged\n\0two\nours\n')
        code, answer = self.publish('log.jsonl')
        self.assertEqual((code, answer['publication']['status']), (1, 'error'), answer)
        self.assertEqual(self.on_remote('log.jsonl'), before)

    def test_a_log_with_a_nul_byte_changed_here_alone_is_published_whole(self):
        self.commit(self.work, 'log.jsonl', b'one\n\0two\n')
        (self.work / 'log.jsonl').write_bytes(b'one\n\0two\nours\n')
        code, answer = self.publish('log.jsonl')
        self.assertEqual((code, answer['publication']['status'], answer['adoption']['status']), (0, 'published', 'adopted'))
        self.assertEqual(self.on_remote('log.jsonl'), b'one\n\0two\nours\n')

    def test_entries_that_both_sides_added_to_a_log_are_kept(self):
        self.both_change('log.jsonl', b'{"n":1}\n', b'{"n":1}\n{"theirs":2}\n', b'{"n":1}\n{"ours":2}\n')
        code, answer = self.publish('log.jsonl')
        self.assertEqual((code, answer['publication']['status']), (0, 'published'), answer)
        self.assertEqual(sorted(self.on_remote('log.jsonl').splitlines()), [b'{"n":1}', b'{"ours":2}', b'{"theirs":2}'])

    def test_the_command_in_the_changelog_finds_a_log_that_became_empty(self):
        self.commit(self.work, 'log.jsonl', b'one\n')
        self.commit(self.work, 'log.jsonl', b'')
        empty = self.git(self.work, 'hash-object', '/dev/null').decode().strip()
        found = self.git(self.work, 'log', '--all', '--format=%s', '--find-object=' + empty, '--', '*.md', '*.jsonl')
        self.assertEqual(found, b'Change log.jsonl\n')

    def test_an_edit_made_while_the_checkout_follows_stands_on_the_published_file(self):
        from shared_git_publish.adopt import adopt_checkout
        self.commit(self.work, 'note.txt', b'one\n')
        head = self.git(self.work, 'rev-parse', 'HEAD').decode().strip()
        self.commit(self.work, 'note.txt', b'published\n')
        target = self.git(self.work, 'rev-parse', 'HEAD').decode().strip()
        blob = self.git(self.work, 'rev-parse', 'HEAD:note.txt').decode().strip()
        self.git(self.work, 'update-ref', 'refs/heads/main', head)
        self.git(self.work, 'read-tree', head)
        (self.work / 'note.txt').write_bytes(b'published\nand more\n')
        result = adopt_checkout(self.work, 'main', target, publish_local=False, published={'note.txt': blob})
        self.assertEqual((result['status'], result['preserved_paths']), ('adopted', []), result)
        self.assertEqual((self.work / 'note.txt').read_bytes(), b'published\nand more\n')
        self.assertEqual(self.git(self.work, 'diff', '--cached', '--name-only'), b'')
        self.assertEqual(self.git(self.work, 'diff', '--name-only'), b'note.txt\n')


if __name__ == '__main__':
    unittest.main()

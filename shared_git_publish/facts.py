"""Repository facts asked once per publication or adoption, and hashing that needs no child process."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import os
import re
import subprocess

# Fixed for the length of one publication. HEAD, refs and the index are never kept here.
_ABSOLUTE = ('rev-parse', '--path-format=absolute')
_TOPLEVEL = ('rev-parse', '--show-toplevel')
_COMMON = (*_ABSOLUTE, '--git-common-dir')
_INDEX = (*_ABSOLUTE, '--git-path', 'index')
_FORMAT = ('rev-parse', '--show-object-format')
_MARKERS = tuple(('rev-parse', '--git-path', name) for name in
                 ('MERGE_HEAD', 'REBASE_HEAD', 'CHERRY_PICK_HEAD', 'rebase-merge', 'rebase-apply'))
_PATHS = (_TOPLEVEL, _COMMON, _INDEX, _FORMAT, *_MARKERS)
_SETTINGS = (('config', '--bool', 'core.filemode'),)
_OID = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
_known = ContextVar('repository_facts', default=None)


@contextmanager
def repository_facts():
    """Answer repeated questions about fixed facts once; an outer scope is reused."""
    if _known.get() is not None:
        yield
        return
    token = _known.set({})
    try:
        yield
    finally:
        _known.reset(token)


def _ask(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], capture_output=True, timeout=120,
                          env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))


def _read_paths(known, repo):
    asked = [arg for question in _PATHS for arg in question[1:] if arg != '--path-format=absolute']
    lines = _ask(repo, *_ABSOLUTE, *asked)
    rows = lines.stdout.split(b'\n')
    if lines.returncode or len(rows) != len(_PATHS) + 1:
        return
    toplevel = os.fsdecode(rows[0])
    for question, row in zip(_PATHS, rows):
        # The same worktree answers for its own top directory.
        known[repo, question] = known[toplevel, question] = row + b'\n'


def lookup(repo, args):
    """The kept answer as a completed process, or None when Git has to be asked."""
    known = _known.get()
    if known is None or 'GIT_DIR' in os.environ or 'GIT_WORK_TREE' in os.environ or 'GIT_INDEX_FILE' in os.environ:
        return None
    key = str(repo), args
    if key not in known:
        if args in _PATHS:
            _read_paths(known, key[0])
        elif args in _SETTINGS:
            known[key] = _ask(key[0], *args).stdout
        elif args[0] == 'diff' and '--raw' in args and sum(bool(_OID.fullmatch(arg)) for arg in args) == 2:
            # Two commits always differ in the same way.
            answer = _ask(key[0], *args)
            if answer.returncode == 0:
                known[key] = answer.stdout
    if key not in known:
        return None
    return subprocess.CompletedProcess(['git', '-C', *key[:1], *args], 0, known[key], b'')


def digest(kind, size, chunks, algorithm='sha1'):
    """Git's object name for these bytes; None when they are not `size` long."""
    value = hashlib.new(algorithm, b'%s %d\0' % (kind, size), usedforsecurity=False)
    seen = 0
    for chunk in chunks:
        value.update(chunk)
        seen += len(chunk)
    return value.hexdigest() if seen == size else None


def file_digest(file, algorithm='sha1'):
    """Object name of a regular file's raw bytes, read in pieces; None when it changed while being read."""
    with open(file, 'rb') as handle:
        return digest(b'blob', os.fstat(handle.fileno()).st_size, iter(lambda: handle.read(1 << 20), b''), algorithm)

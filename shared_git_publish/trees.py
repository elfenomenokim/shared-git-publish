"""Put files into a commit's tree by rewriting only the directories above them.

An index of the whole tree gives the same object, but reads and writes every entry for each step.
"""
import os

from .facts import digest

TREE, GITLINK = b'40000', b'160000'


def _parent(path):
    return path.rpartition(b'/')[0]


def _parse(raw, width):
    entries, at = {}, 0
    while at < len(raw):
        space = raw.index(b' ', at)
        end = raw.index(b'\0', space)
        entries[raw[space + 1:end]] = raw[at:space].lstrip(b'0'), raw[end + 1:end + 1 + width].hex()
        at = end + 1 + width
    return entries


def _order(item):
    name, (mode, _) = item
    return name + b'/' if mode == TREE else name


def read_batch(output, names):
    """Split a `cat-file --batch` answer: name -> (kind, oid, bytes), or None for a missing object."""
    found, at = {}, 0
    for name in names:
        end = output.index(b'\n', at)
        header = output[at:end].split(b' ')
        at = end + 1
        if len(header) != 3 or not header[2].isdigit():
            found[name] = None
            continue
        size = int(header[2])
        if output[at + size:at + size + 1] != b'\n':
            raise RuntimeError('incomplete object answer')
        found[name] = header[1], header[0].decode(), output[at:at + size]
        at += size + 1
    if at != len(output):
        raise RuntimeError('unexpected object answer')
    return found


def rewrite_tree(git, repo, commit, changes):
    """Return (new tree, tree of `commit`) with `changes`: path -> (mode, blob), or None to remove it."""
    changes = {os.fsencode(path): entry for path, entry in changes.items()}
    if any(b'\n' in path for path in changes):
        raise RuntimeError('a path with a line break cannot be published')
    folders = {b''}
    for path in changes:
        while path := _parent(path):
            folders.add(path)
    asked = sorted(folders)
    names = [commit.encode() + (b':' + folder if folder else b'^{tree}') for folder in asked]
    answers = read_batch(git(repo, 'cat-file', '--batch', data=b'\n'.join(names) + b'\n').stdout, names)
    root = answers[names[0]]
    if root is None or root[0] != b'tree':
        raise RuntimeError('cannot read the tree of ' + commit)
    width = len(root[1]) // 2
    algorithm = 'sha1' if width == 20 else 'sha256'
    trees = {folder: _parse(answer[2], width) if answer and answer[0] == b'tree' else {}
             for folder, answer in zip(asked, (answers[name] for name in names))}
    before = {folder: answer[1] for folder, answer in zip(asked, (answers[name] for name in names))
              if answer and answer[0] == b'tree'}
    for path, entry in changes.items():
        folder, name = _parent(path), path.rpartition(b'/')[2]
        existing = trees[folder].get(name)
        if entry is None:
            if existing and existing[0] != TREE:
                del trees[folder][name]
            continue
        if existing and existing[0] == TREE:
            raise RuntimeError('a directory has this name on the remote: ' + os.fsdecode(path))
        trees[folder][name] = entry[0].encode(), entry[1]
    written, oids = [], {}
    for folder in sorted(folders, key=lambda one: (one.count(b'/') + bool(one)), reverse=True):
        entries = sorted(trees[folder].items(), key=_order)
        if folder:
            above, name = trees[_parent(folder)], folder.rpartition(b'/')[2]
            existing = above.get(name)
            if not entries:
                if existing and existing[0] == TREE:
                    del above[name]
                continue
            if existing and existing[0] != TREE:
                raise RuntimeError('a file has the name of this directory on the remote: ' + os.fsdecode(folder))
            if existing and folder not in before:
                raise RuntimeError('cannot read a directory of ' + commit + ': ' + os.fsdecode(folder))
        raw = b''.join(mode + b' ' + name_ + b'\0' + bytes.fromhex(oid) for name_, (mode, oid) in entries)
        oids[folder] = digest(b'tree', len(raw), (raw,), algorithm)
        if folder:
            above[name] = TREE, oids[folder]
        if oids[folder] != before.get(folder):
            kind = lambda mode: b'tree' if mode == TREE else b'commit' if mode == GITLINK else b'blob'
            written.append((oids[folder], b''.join(b'%s %s %s\t%s\0' % (mode, kind(mode), oid.encode(), name_)
                                                   for name_, (mode, oid) in entries) + b'\0'))
    if written:
        # --missing: untouched entries keep their exact names without fetching them in a blobless clone.
        stored = git(repo, 'mktree', '-z', '--missing', '--batch', data=b''.join(rows for _, rows in written)).stdout
        if stored.decode().split() != [oid for oid, _ in written]:
            raise RuntimeError('Git stored a different tree than the one prepared')
    return oids[b''], root[1]

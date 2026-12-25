"""Publish owned working files without the shared index. Unstaged foreign edits cannot be distinguished."""
from contextvars import copy_context
import difflib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
import time
import unicodedata

from .adopt import (
    _object_preparation_deadline, adopt_checkout, fetch_missing_objects,
    object_preparation_budget, path_batches, prefetch_adoption_objects, publication_lock, read_local_bases,
)
from . import facts
from .ledger_merge import try_merge_diff3
from .profile import commit_message, profile
from .transport import push as push_once, deterministic_race, run_with_file_input
from .trees import read_batch, rewrite_tree

def git(repo, *args, data=None, env=None, check=True):
    if data is None and env is None and (known := facts.lookup(repo, args)):
        return known
    env = dict(os.environ if env is None else env, GIT_NO_LAZY_FETCH='1', GIT_LITERAL_PATHSPECS='1')
    deadline = _object_preparation_deadline.get()
    timeout = 120 if deadline is None else min(120, deadline - time.monotonic())
    if timeout <= 0:
        raise RuntimeError('object preparation exceeded 300-second total budget')
    try:
        p = run_with_file_input(['git', '-C', str(repo), *args], input_data=data,
                                capture_output=True, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError('timed out waiting for git ' + ' '.join(args[:2]) +
                           ('; push outcome unknown, do not resend' if args[0] == 'push' else ''))
    if check and p.returncode:
        raise RuntimeError(p.stderr.decode(errors='replace').strip() or 'git ' + ' '.join(args) + ' failed')
    return p


def _fix_segment_typos(root, parts):
    cur = root
    rebuilt = []
    fixed_any = False
    for part in parts:
        nxt = cur / part
        if nxt.exists():
            rebuilt.append(part)
            cur = nxt
            continue
        if not cur.is_dir():
            return None
        try:
            children = sorted(c.name for c in cur.iterdir())
        except OSError:
            return None
        matches = difflib.get_close_matches(part, children, n=1, cutoff=0.6)
        if not matches:
            return None
        rebuilt.append(matches[0])
        cur = cur / matches[0]
        fixed_any = True
    if fixed_any and len(rebuilt) == len(parts) and cur.is_file():
        return '/'.join(rebuilt)
    return None


def _suggest_missing_paths(repo, source_root, path):
    """Suggest close existing repository paths for a typo or doubled-prefix path."""
    # 0. A path typed from a subfolder: paths start at the repository root.
    here = Path.cwd() / path
    if here.is_file() and here.resolve().is_relative_to(Path(repo).resolve()):
        return [here.resolve().relative_to(Path(repo).resolve()).as_posix()]
    suggestions = []
    # 1. Embedded absolute path (e.g. "proj//Users/.../agents-workspace/docs/a.md").
    repo_str = str(repo).rstrip('/')
    if repo_str + '/' in path:
        head, tail = path.split(repo_str + '/', 1)
        head = head.rstrip('/')
        tail = tail.lstrip('/')
        for cand in (tail, f'{head}/{tail}' if head else ''):
            if cand and ((source_root / cand).is_file() or (repo / cand).is_file()):
                suggestions.append(cand)
    # 2. Doubled prefix (e.g. "A/B/C/A/B/C/docs/x.md" or "A/B/C/0_my_data/...").
    parts = [p for p in Path(path).parts if p and p != '.']
    for i in range(1, len(parts)):
        candidate = '/'.join(parts[i:])
        if candidate != path and ((source_root / candidate).is_file() or (repo / candidate).is_file()):
            suggestions.append(candidate)
            break
    # 3. Walk parent segments and fix a single segment typo (e.g. 0_my_data -> 00_my_data, ocs -> docs, pps -> apps).
    if not suggestions and parts:
        base = source_root if source_root != repo else repo
        for root in dict.fromkeys((base, repo)):
            fixed = _fix_segment_typos(root, parts)
            if fixed:
                suggestions.append(fixed)
                break
            # Also handle doubled prefix combined with a typo (e.g. "proj/0_my_data/.../proj/docs/x.md").
            for i in range(1, len(parts)):
                if difflib.get_close_matches(parts[i], [parts[0]], n=1, cutoff=0.75):
                    fixed = _fix_segment_typos(root, parts[i:])
                    if fixed:
                        suggestions.append(fixed)
                        break
            if suggestions:
                break
    # 4. Bounded tracked-file basename match as a last resort.
    if not suggestions and parts:
        target_name = parts[-1]
        listed = git(repo, 'ls-files', '--', f'*{target_name}', check=False).stdout.decode(errors='replace').splitlines()
        same_base = [p for p in listed if Path(p).name == target_name]
        if same_base:
            close = difflib.get_close_matches(path, same_base, n=2, cutoff=0.65)
            suggestions.extend(close or same_base[:2])
    deduped = []
    for s in suggestions:
        if s != path and s not in deduped:
            deduped.append(s)
    return deduped[:3]


def merge(repo, td, ours, base, theirs, path):
    paths = [Path(td) / name for name in ('ours', 'base', 'theirs')]
    for p, content in zip(paths, (ours, base, theirs)):
        p.write_bytes(content)
    merged, preview = try_merge_diff3(repo, paths[0], paths[1], paths[2], path)
    if merged is not None:
        return merged
    result = git(repo, 'merge-file', '-p', *(str(p) for p in paths), check=False)
    # The publication scratch tree expires on return. Retain the actual inputs
    # in a private sibling, never conflict markers in the shared checkout/index.
    saved = Path(tempfile.mkdtemp(prefix='publish-conflict-', dir=Path(td).parent))
    for name, data in (('ours', ours), ('base', base), ('theirs', theirs), ('merge-attempt', result.stdout)):
        (saved / name).write_bytes(data)
    detail = f'\n{preview}' if preview else ''
    raise RuntimeError(f'merge conflict: {path}. Compare ours/base/theirs and merge-attempt in {saved}; '
                       'reapply only the owned edit to the current upstream file in a scratch '
                       'source tree, then publish that path with --base and --source-root. '
                       'No conflict markers were published.' + detail)


def in_background(work, *args):
    """Start independent work with this publication's profile; the returned call waits for its answer."""
    answer = []
    thread = threading.Thread(target=copy_context().run, args=(lambda: answer.append(work(*args)),), daemon=True)
    thread.start()

    def wait():
        thread.join()
        return answer[0] if answer else None
    return wait


def fetch_tip(repo, remote, branch):
    """Fetch the branch and name its commit from the same connection."""
    ref = 'refs/heads/' + branch
    fetched = git(repo, 'fetch', '--porcelain', '--no-recurse-submodules', remote, ref, check=False)
    if fetched.returncode == 129:  # Git before 2.41 does not know --porcelain.
        tip = git(repo, 'ls-remote', '--exit-code', remote, ref).stdout.split()[0].decode()
        git(repo, 'fetch', remote, ref)
        return tip
    if fetched.returncode:
        reason = fetched.stderr.decode(errors='replace').strip() or 'git fetch failed'
        if "couldn't find remote ref" in reason:
            reason += f' (no branch {branch} on {remote}; name one with --branch)'
        raise RuntimeError(reason)
    for line in fetched.stdout.splitlines():
        if line.endswith(b' FETCH_HEAD'):
            return line[2:].split()[1].decode()
    raise RuntimeError('git fetch did not name the remote commit')


def _named_rows(repo, paths, *question):
    """(exact path, fields) for a listing command that takes paths; children of a named directory are left out."""
    for batch in path_batches(paths):
        for row in git(repo, *question, '--', *batch).stdout.split(b'\0'):
            if row:
                meta, name = row.split(b'\t', 1)
                if (path := os.fsdecode(name)) in paths:
                    yield path, meta.split()


def tree_entries(repo, commit, paths):
    """path -> [mode, kind, oid] of these exact paths in a commit."""
    return dict(_named_rows(repo, paths, 'ls-tree', '-z', commit))


def index_stages(repo, paths):
    """path -> [[mode, oid, stage], ...] of these exact paths in the shared index."""
    found = {}
    for path, fields in _named_rows(repo, paths, 'ls-files', '-s', '-z'):
        found.setdefault(path, []).append(fields)
    return found


def store_blobs(repo, td, contents):
    """Write these exact bytes with one Git process; oid per content."""
    names = []
    for n, content in enumerate(contents):
        file = Path(td) / f'blob-{n}'
        file.write_bytes(content)
        names.append(os.fsencode(file) + b'\n')
    stored = git(repo, 'hash-object', '-w', '--no-filters', '--stdin-paths', data=b''.join(names)).stdout.decode().split()
    if len(stored) != len(names):
        raise RuntimeError('Git did not store every file')
    return stored


def outside_toplevel(repo, folder):
    """Whether this folder belongs to a repository inside this one."""
    one = folder
    while one != repo and one.is_relative_to(repo):
        if (one / '.git').exists() or (one / 'HEAD').exists():
            return Path(git(folder, 'rev-parse', '--show-toplevel').stdout.decode().strip()) != repo
        one = one.parent
    return one != repo and Path(git(folder, 'rev-parse', '--show-toplevel').stdout.decode().strip()) != repo


def parser(ap):
    ap.add_argument('--repo', required=True)
    ap.add_argument('--path', action='append', default=[], help='literal repository-relative working file')
    ap.add_argument('--delete', action='append', default=[], help='literal repository-relative path to delete from remote')
    ap.add_argument('--message', '-m', required=True)
    ap.add_argument('--base', help='commit the working edits started from (defaults to checkout HEAD)')
    ap.add_argument('--source-root', help='reviewed file tree containing only owned bytes, at repository-relative paths')
    ap.add_argument('--allow-empty', action='store_true',
                    help='allow --path to replace a nonempty base file with empty content')
    ap.add_argument('--no-adopt', action='store_true',
                    help='Publish only; do not fast-forward this checkout afterwards')
    ap.add_argument('--remote', default='origin')
    ap.add_argument('--branch', default='main')
    return ap


def publish(a):
    with facts.repository_facts():
        return _publish(a)


def read_work(a, settings, repo, source_root):
    """path -> (bytes, mode), or None for a deletion, of every named path."""
    files = {}
    for path in a.path + a.delete:
        if not path or path.startswith(('-', ':')):
            raise RuntimeError(f'invalid path: {path!r}')
        if path.startswith('/'):
            raise RuntimeError(f'path must be repository-relative (got absolute path): {path}')
        if '..' in Path(path).parts:
            raise RuntimeError(f'path escapes repository: {path}')
        if path in files:
            raise RuntimeError(f'duplicate path: {path}')
        f = repo / path
        if not f.resolve().is_relative_to(repo) or f.is_symlink():
            raise RuntimeError('path must be inside repository and not a symlink: ' + path)
        parent = f.parent
        while not parent.exists():
            parent = parent.parent
        if outside_toplevel(repo, parent):
            raise RuntimeError('nested repository or unresolved index conflict: ' + path)
        content = None
        if path not in a.delete:
            source_file = source_root / path
            if not source_file.resolve().is_relative_to(source_root) or source_file.is_symlink():
                raise RuntimeError('owned source must be inside source-root and not a symlink: ' + path)
            if source_file.is_dir():
                raise RuntimeError(f'path is a directory, not a file: {path}; pass individual files')
            if not source_file.is_file():
                suggestions = _suggest_missing_paths(repo, source_root, path)
                hint = f'; did you mean: {", ".join(suggestions)}?' if suggestions else ''
                raise RuntimeError(f'working file is missing or not regular: {path}{hint}')
            content = source_file.read_bytes()
        if settings.check_path:
            settings.check_path(path, lambda: content, committed=False)
        files[path] = None if content is None else (
            content, '100755' if source_file.stat().st_mode & stat.S_IXUSR else '100644')
    return files


def _publish(a):
    if not a.path and not a.delete:
        raise RuntimeError('at least one --path or --delete is required')
    if a.remote.startswith('-'):
        raise RuntimeError('remote must be a name or URL, not an option')
    settings = profile.get()
    repo = Path(git(a.repo, 'rev-parse', '--show-toplevel').stdout.decode().strip())
    if git(repo, 'config', '--bool', 'core.precomposeunicode', check=False).stdout.strip() == b'true':
        # Git on a Mac keeps names composed. The tree is written without Git's own reading of the arguments.
        a.path, a.delete = ([unicodedata.normalize('NFC', path) for path in paths] for paths in (a.path, a.delete))
    source_root = Path(a.source_root).resolve() if a.source_root else repo
    common = Path(git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir').stdout.decode().strip())
    named_base = a.base and git(repo, 'rev-parse', '--verify', a.base + '^{commit}').stdout.decode().strip()
    head_commit = git(repo, 'rev-parse', 'HEAD').stdout.decode().strip()
    if settings.check_repo:
        settings.check_repo(str(repo))
    files = read_work(a, settings, repo, source_root)
    git(repo, 'check-ref-format', 'refs/heads/' + a.branch)
    with publication_lock(repo) as lock:
        head_now = git(repo, 'rev-parse', 'HEAD').stdout.decode().strip()
        if head_now != head_commit:
            # Another publication moved this checkout while this one waited. Its files may have
            # moved too: read them again, so that bytes and base belong together.
            head_commit, files = head_now, read_work(a, settings, repo, source_root)
        base = named_base or head_commit
        read = {path: item[0] for path, item in files.items() if item}
        preparation_deadline = time.monotonic() + 300
        with tempfile.TemporaryDirectory(prefix=settings.scratch_prefix + 'publish-', dir=common) as td:
            excluded = []
            stages = index_stages(repo, files)
            for path, rows in stages.items():
                if any(stage != b'0' for _, _, stage in rows):
                    raise RuntimeError('nested repository or unresolved index conflict: ' + path)
            heads = {} if a.source_root else tree_entries(repo, head_commit, files)
            for path, item in ([] if a.source_root else list(files.items())):
                head = heads.get(path)
                index = stages[path][0] if path in stages else None
                if (head and not index) or (index and not head):
                    raise RuntimeError('staged addition/deletion cannot be separated safely: ' + path)
                if head and index and (index[0] != head[0] or index[1] != head[2]):
                    if item is None or index[0] != head[0]:
                        raise RuntimeError('staged change overlaps deletion or mode change: ' + path)
                    staged = git(repo, 'cat-file', 'blob', index[1].decode()).stdout
                    head_bytes = git(repo, 'cat-file', 'blob', head[2].decode()).stdout
                    files[path] = (merge(repo, td, item[0], staged, head_bytes, path), item[1])
                    excluded.append(path)
            on_branch = not a.no_adopt and git(repo, 'symbolic-ref', '--short', '-q', 'HEAD',
                                               check=False).stdout.decode().strip() == a.branch
            local_bases = {} if (a.base or a.source_root) else read_local_bases(repo)
            prefetches = []
            for attempt in range(4):
                # A later advance produces a deterministic NFF retry.
                tip = fetch_tip(repo, a.remote, a.branch)
                if git(repo, 'merge-base', '--is-ancestor', base, tip, check=False).returncode:
                    raise RuntimeError('working base is not an ancestor of the remote tip')
                if on_branch and tip != head_commit:
                    # Adoption needs what others published since this checkout's commit. Fetch it while the
                    # commit is built and pushed; adoption looks again and fetches what is still missing.
                    prefetches.append(in_background(prefetch_adoption_objects, repo, head_commit, tip, a.remote))
                with object_preparation_budget(preparation_deadline):
                    olds, upstreams = tree_entries(repo, base, files), tree_entries(repo, tip, files)
                    required = sorted({entry[2] for entry in (*olds.values(), *upstreams.values()) if entry[1] == b'blob'})
                    fetch_missing_objects(repo, {oid.decode() for oid in required}, remote=a.remote)
                    blobs = read_batch(git(repo, 'cat-file', '--batch', data=b'\n'.join(required) + b'\n').stdout,
                                       required) if required else {}
                content_of = lambda entry: blobs[entry[2]][2] if entry and entry[1] == b'blob' else b''
                text_changes = {}
                edits = {}  # path -> (mode, bytes), or None for a deletion
                for path, item in files.items():
                    old_entry, upstream_entry = olds.get(path), upstreams.get(path)
                    if old_entry and upstream_entry and old_entry[0] != upstream_entry[0]:
                        raise RuntimeError('upstream changed file mode; resolve conflict: ' + path)
                    if item is not None and not item[0] and not a.allow_empty and old_entry:
                        if content_of(old_entry):
                            raise RuntimeError('refusing empty --path with nonempty base: ' + path +
                                               '; use --allow-empty for intentional empty content, --delete for deletion')
                    old, upstream = content_of(old_entry), content_of(upstream_entry)
                    recorded = local_bases.get(path)
                    if recorded and (recorded.get('base') is None or recorded.get('head') is None):
                        raise RuntimeError('local work overlaps an upstream addition or deletion; resolve conflict: ' + path)
                    if (recorded and old_entry
                            and recorded.get('head') == old_entry[2].decode()):
                        # Adoption kept these local bytes over a conflicting incoming change;
                        # they derive from the recorded blob, not HEAD. Merging against HEAD
                        # would silently revert the incoming change.
                        kept = git(repo, 'cat-file', 'blob', recorded['base'], check=False)
                        if kept.returncode:
                            raise RuntimeError('recorded local base is missing; resolve conflict: ' + path)
                        old = kept.stdout
                    if not old_entry and upstream_entry:
                        raise RuntimeError('upstream added path; resolve conflict: ' + path)
                    if old_entry and not upstream_entry:
                        raise RuntimeError('upstream deleted path; resolve conflict: ' + path)
                    if item is None:
                        if not old_entry or not upstream_entry or old != upstream:
                            raise RuntimeError('deletion requires the unchanged last version on remote: ' + path)
                        edits[path] = None
                        if settings.check_working_changes:
                            text_changes[path] = (upstream, None)
                        continue
                    content, mode = item
                    if old_entry and old != upstream:
                        content = merge(repo, td, content, old, upstream, path)
                    edits[path] = mode, content
                    if settings.check_working_changes and (
                            not upstream_entry or upstream_entry[1] != b'blob'
                            or (mode.encode(), content) != (upstream_entry[0], upstream)):
                        text_changes[path] = (upstream, content)
                if settings.check_working_changes and text_changes:
                    with object_preparation_budget(preparation_deadline):
                        patched = settings.check_working_changes(repo, tip, a.remote, text_changes)
                    if isinstance(patched, dict):
                        for p_path, p_bytes in patched.items():
                            if p_path in files and files[p_path] is not None and files[p_path][0] != p_bytes:
                                _, p_mode = files[p_path]
                                files[p_path] = (p_bytes, p_mode)
                                edits[p_path] = p_mode, p_bytes
                                target_file = source_root / p_path
                                if target_file.is_file() and not target_file.is_symlink():
                                    import shutil
                                    fd, scratch = tempfile.mkstemp(prefix='.record-sweep-', dir=target_file.parent)
                                    try:
                                        with os.fdopen(fd, 'wb') as out:
                                            out.write(p_bytes)
                                        shutil.copymode(target_file, scratch)
                                        os.replace(scratch, target_file)
                                    finally:
                                        if os.path.exists(scratch):
                                            os.unlink(scratch)
                message = commit_message(a.message)
                written = [path for path, edit in edits.items() if edit is not None]
                oids = dict(zip(written, store_blobs(repo, td, [edits[path][1] for path in written]))) if written else {}
                tree, tip_tree = rewrite_tree(git, repo, tip, {
                    path: edit and (edit[0], oids[path]) for path, edit in edits.items()})
                if tree == tip_tree:
                    # Nothing differs from the remote tip: report it instead of pushing an empty commit.
                    return {'status': 'unchanged', 'base': tip, 'paths': list(files)}
                commit = git(repo, 'commit-tree', tree, '-p', tip, '-m', message).stdout.decode().strip()
                push = push_once(repo, a.remote, commit, a.branch)
                if push.returncode == 0:
                    break
                nff = deterministic_race(push.stdout.decode(errors='replace'), push.stderr.decode(errors='replace'))
                if not nff:
                    raise RuntimeError('push outcome uncertain; do not resend: ' + push.stderr.decode(errors='replace'))
                if attempt == 3:
                    raise RuntimeError('push rejected non-fast-forward after 3 rebuilds')
        result = {'status': 'published', 'commit': commit, 'base': tip,
                  'push_reconciled': push.reconciled, 'slow_push_diagnostic': push.diagnostic,
                  'staged_deltas_excluded': excluded, 'nff_rebuilds': attempt}
        # Files whose published bytes are the bytes read here, unmerged: later edits stand on them.
        published = {} if a.source_root else {path: oids[path] for path, content in read.items()
                                              if path in oids and edits[path][1] == content}
        # The push is confirmed. Reading the remote's own checkout does not depend on this one.
        remote_state = (in_background(settings.remote_checkout, repo, a.remote, commit)
                        if settings.remote_checkout else None)
        for prefetched in prefetches:
            prefetched()
        adoption = None if a.no_adopt else adopt_checkout(repo, a.branch, commit, remote=a.remote,
                                                publish_local=settings.publish_local_on_adopt, _publish_lock=lock,
                                                published=published)
        if not a.no_adopt:
            result['adoption'] = adoption
        if remote_state:
            result['remote_checkout'] = remote_state()
        drift = settings.flow_maps(repo, list(files)) if settings.flow_maps else None
        if drift is not None:
            result['flowMaps'] = drift
        return result

"""Structured merge helpers for shared ledgers and append-style notes.

Never silently drops an edit from either side:
- Pure add-add hunks (empty base) keep both sides (deduplicating exact overlaps).
- Subsumed hunks (one side already contains the other side's exact line delta) keep the superset.
- Markdown entry/section hunks (### / ## headings, table rows, bullet items) merge when the
  edits touch different entries.
- True edits of the same line or entry are refused with all three versions (base, ours, theirs).
"""
from collections import Counter
from pathlib import PurePosixPath
import re
import subprocess

SHARED_LEDGER_NAMES = frozenset({
    'backlog.md',
    'changelog.md',
    'decision_log.md',
    'progress.md',
    'release-ledger.md',
    'memory.md',
    'shopping.md',
    '.workflow-state.md',
})
DAILY_NOTE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}\.md$', re.I)
HEADING_RE = re.compile(r'^(#{1,6})[ \t]+(\S.*)$')
ACTIVE_ID_RE = re.compile(r'^(#{3})[ \t]+([A-Za-z0-9][A-Za-z0-9_.-]*)\b')


def is_shared_ledger(path):
    p = PurePosixPath(path)
    name = p.name.lower()
    if name in SHARED_LEDGER_NAMES or (name.startswith('active') and name.endswith('.md')):
        return True
    if name.endswith('.jsonl'):
        return True
    if DAILY_NOTE_RE.match(name) and any(part.lower() in ('memory', '.agent-memory') for part in p.parts[:-1]):
        return True
    return False


def _is_jsonl(path):
    return PurePosixPath(path).name.lower().endswith('.jsonl')


def _is_markdown_ledger(path):
    return is_shared_ledger(path) and not _is_jsonl(path)


def _parse_diff3_segments(text):
    """Parse git merge-file --diff3 output into ('ok', lines) and ('conflict', ours, base, theirs)."""
    lines = text.splitlines(keepends=True)
    segments = []
    i = 0
    n = len(lines)
    while i < n:
        if lines[i].startswith('<<<<<<<'):
            i += 1
            ours = []
            while i < n and not lines[i].startswith('|||||||') and not lines[i].startswith('======='):
                ours.append(lines[i])
                i += 1
            base = []
            if i < n and lines[i].startswith('|||||||'):
                i += 1
                while i < n and not lines[i].startswith('======='):
                    base.append(lines[i])
                    i += 1
            theirs = []
            if i < n and lines[i].startswith('======='):
                i += 1
                while i < n and not lines[i].startswith('>>>>>>>'):
                    theirs.append(lines[i])
                    i += 1
            if i >= n or not lines[i].startswith('>>>>>>>'):
                return None
            i += 1
            segments.append(('conflict', ours, base, theirs))
        else:
            start = i
            while i < n and not lines[i].startswith('<<<<<<<'):
                i += 1
            segments.append(('ok', lines[start:i]))
    return segments


def _nonempty(lines):
    return [line for line in lines if line.strip()]


def _ends_with_blank(lines):
    return bool(lines) and not lines[-1].strip()


def _starts_with_blank(lines):
    return bool(lines) and not lines[0].strip()


def _ensure_eol(lines):
    if lines and not lines[-1].endswith(('\n', '\r\n')):
        return [*lines[:-1], lines[-1] + '\n']
    return list(lines)


def _merge_add_add(ours, theirs, *, jsonl=False):
    """Keep both sides of a pure insertion conflict, deduplicating exact overlaps."""
    if ours == theirs:
        return list(ours)
    o_ne = _nonempty(ours)
    t_ne = _nonempty(theirs)
    if not t_ne:
        return list(ours)
    if not o_ne:
        return list(theirs)
    # One side is already a full superset of the other's inserted lines.
    o_counts = Counter(o_ne)
    t_counts = Counter(t_ne)
    if not (t_counts - o_counts):
        return list(ours)
    if not (o_counts - t_counts):
        return list(theirs)
    if jsonl:
        seen = set(ours)
        extra = [line for line in theirs if line not in seen]
        return _ensure_eol(ours) + extra
    # Markdown: preserve both complete blocks with a clean line break between headings.
    left = _ensure_eol(ours)
    right = list(theirs)
    sep = []
    if (not _ends_with_blank(left) and not _starts_with_blank(right)
            and (any(HEADING_RE.match(l.strip()) for l in left)
                 or any(HEADING_RE.match(l.strip()) for l in right))):
        sep = ['\n']
    return left + sep + right


def _subsumed(ours, base, theirs):
    """Return the superset side if one side strictly contains the other's exact line delta."""
    o_add = Counter(ours) - Counter(base)
    o_del = Counter(base) - Counter(ours)
    t_add = Counter(theirs) - Counter(base)
    t_del = Counter(base) - Counter(theirs)
    if not (t_add - o_add) and not (t_del - o_del):
        return list(ours)
    if not (o_add - t_add) and not (o_del - t_del):
        return list(theirs)
    return None


def _split_heading_entries(lines):
    """Split lines into (key, block_lines) at Markdown heading boundaries; None if unstructured."""
    heading_positions = [i for i, l in enumerate(lines) if HEADING_RE.match(l)]
    if not heading_positions:
        return None
    # Use the highest heading level present (e.g. ### if all are ###, or ## if mixed).
    levels = [len(HEADING_RE.match(lines[i]).group(1)) for i in heading_positions]
    split_level = min(levels)
    entries = []
    starts = [i for i in heading_positions if len(HEADING_RE.match(lines[i]).group(1)) == split_level]
    if starts[0] > 0:
        preamble = lines[:starts[0]]
        if _nonempty(preamble):
            entries.append(('__preamble__', preamble))
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        block = lines[start:end]
        header = block[0].rstrip('\r\n')
        m = ACTIVE_ID_RE.match(header)
        key = f'id:{m.group(2)}' if m else f'h:{header}'
        entries.append((key, block))
    # Reject ambiguous duplicate keys.
    keys = [k for k, _ in entries]
    if len(keys) != len(set(keys)):
        return None
    return entries


def _try_entry_merge(ours, base, theirs):
    """Merge by Markdown heading section when edits touch different entries."""
    b_entries = _split_heading_entries(base)
    o_entries = _split_heading_entries(ours)
    t_entries = _split_heading_entries(theirs)
    if not (b_entries and o_entries and t_entries):
        return None
    b_map = dict(b_entries)
    o_map = dict(o_entries)
    t_map = dict(t_entries)
    all_keys = []
    for entries in (o_entries, b_entries, t_entries):
        for k, _ in entries:
            if k not in all_keys:
                all_keys.append(k)
    merged = []
    for key in all_keys:
        in_b = key in b_map
        in_o = key in o_map
        in_t = key in t_map
        if in_o and not in_b and not in_t:
            merged.extend(o_map[key])
        elif in_t and not in_b and not in_o:
            merged.extend(t_map[key])
        elif in_o and in_t and not in_b:
            merged.extend(_merge_add_add(o_map[key], t_map[key]))
        elif in_b and in_o and in_t:
            b, o, t = b_map[key], o_map[key], t_map[key]
            if o == b:
                merged.extend(t)
            elif t == b:
                merged.extend(o)
            elif o == t:
                merged.extend(o)
            else:
                sub = _subsumed(o, b, t)
                if sub is not None:
                    merged.extend(sub)
                else:
                    return None
        elif in_b and not in_o and in_t:
            if t_map[key] != b_map[key]:
                return None  # delete vs edit
        elif in_b and in_o and not in_t:
            if o_map[key] != b_map[key]:
                return None  # edit vs delete
    return merged


def _try_line_set_merge(ours, base, theirs):
    """Merge independent line additions/edits in Markdown lists or tables when base lines are distinct."""
    # Only safe when base lines are unique and every side preserves base structure.
    if len(base) != len(set(base)):
        return None
    # Each side must strictly replace a disjoint subset of base lines (or only insert).
    def _is_bullet_or_row(line):
        s = line.lstrip()
        return not s or s.startswith(('- ', '* ', '| '))

    if not all(_is_bullet_or_row(l) for l in base + ours + theirs):
        return None
    sub = _subsumed(ours, base, theirs)
    if sub is not None:
        return sub
    # If neither side deleted/replaced any base line, it is pure add-add.
    o_del = set(base) - set(ours)
    t_del = set(base) - set(theirs)
    if not o_del and not t_del:
        return _merge_add_add(ours, theirs)
    return None


def _resolve_hunk(ours, base, theirs, path):
    if _is_jsonl(path):
        if not base:
            return _merge_add_add(ours, theirs, jsonl=True)
        return _subsumed(ours, base, theirs)
    if not base:
        return _merge_add_add(ours, theirs)
    sub = _subsumed(ours, base, theirs)
    if sub is not None:
        return sub
    entry = _try_entry_merge(ours, base, theirs)
    if entry is not None:
        return entry
    return _try_line_set_merge(ours, base, theirs)


def _clip(lines, limit=12):
    out = [l.rstrip('\r\n')[:200] for l in lines[:limit]]
    if len(lines) > limit:
        out.append(f'... (+{len(lines) - limit} more lines)')
    return out


def format_conflicts(segments, max_hunks=3):
    """Format base/ours/theirs preview for conflicting hunks."""
    conflicts = [seg for seg in segments if seg[0] == 'conflict']
    parts = []
    for idx, (_, ours, base, theirs) in enumerate(conflicts[:max_hunks], 1):
        lines = [f'[conflict {idx}/{len(conflicts)}]']
        lines.append('--- base ---')
        lines.extend(_clip(base) if base else ['(empty)'])
        lines.append('--- ours ---')
        lines.extend(_clip(ours) if ours else ['(empty)'])
        lines.append('--- theirs ---')
        lines.extend(_clip(theirs) if theirs else ['(empty)'])
        parts.append('\n'.join(lines))
    if len(conflicts) > max_hunks:
        parts.append(f'... (+{len(conflicts) - max_hunks} more conflict hunks)')
    return '\n'.join(parts)


def try_merge_diff3(repo, ours_path, base_path, theirs_path, path):
    """Run git merge-file --diff3 and auto-resolve safe shared-ledger hunks.

    Returns (merged_bytes, conflict_preview). On success merged_bytes is bytes and
    conflict_preview is None. On refusal merged_bytes is None and conflict_preview
    is a human-readable three-version snippet.
    """
    result = subprocess.run(
        ['git', '-C', str(repo), 'merge-file', '--diff3', '-p',
         str(ours_path), str(base_path), str(theirs_path)],
        capture_output=True,
    )
    if result.returncode == 0:
        return result.stdout, None
    try:
        text = result.stdout.decode('utf-8')
    except UnicodeDecodeError:
        return None, 'binary or non-UTF-8 conflict'
    if not text:  # Git refuses a file with a NUL byte and says nothing: that nothing is no result.
        return None, 'binary or non-UTF-8 conflict'
    segments = _parse_diff3_segments(text)
    if segments is None:
        return None, None
    if is_shared_ledger(path):
        merged = []
        unresolved = []
        for seg in segments:
            if seg[0] == 'ok':
                merged.extend(seg[1])
                continue
            _, ours, base, theirs = seg
            resolved = _resolve_hunk(ours, base, theirs, path)
            if resolved is None:
                unresolved.append(seg)
            else:
                merged.extend(resolved)
        if not unresolved:
            return ''.join(merged).encode('utf-8'), None
        return None, format_conflicts(unresolved)
    return None, format_conflicts(segments)

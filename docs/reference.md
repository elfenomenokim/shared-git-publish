# shared-git-publish reference

[README](https://github.com/elfenomenokim/shared-git-publish/blob/main/README.md) · [한국어](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/ko/reference.md)

## Commands

| Command | Effect |
| --- | --- |
| `publish --repo R --path P --message M` | Build a commit on the remote tip without touching the shared index. Repeat `--path` for each working file. |
| `publish-commit --repo R --tip OID --path P` | Send the already-committed history leading to the tip. Repeat `--path` to name the unit's paths. Review the entire outgoing history before running this command. |
| `adopt --repo R --target OID` | Advance the current branch to a locally resolvable commit. It can align patch-equivalent history and skips genuinely unpublished local commits. |

Both publish commands default to `--remote origin --branch main` and support
`--no-adopt`. For working files, `--base` records where you began editing and
`--source-root` supplies a reviewed tree of owned bytes. Use `--delete P` to
remove a file whose base version is still on the remote. Use `--allow-empty`
when an empty file is the intended replacement for a nonempty one.

When somebody else changed your file on the remote, `publish` merges both
changes if they do not touch the same lines. In shared logs it also keeps
entries that both sides added at the same place: changelogs, backlogs, a few
similar Markdown files, daily notes and `*.jsonl`. Two edits of one entry are a
conflict. A conflict sends nothing, and the error names the folder that holds
all versions.

Schema version 1 reports `publication.status` and `adoption.status`
separately. A publication can land even when the local checkout refuses to advance.
The publish commands exit 0 on success or no change. A standalone `adopt`
exits 0 when adopted or current, 2 when refused, and 3 when skipped. An
unconfirmed push needs remote reconciliation before another attempt.

`adopt` skips a checkout that has unpublished local commits. If a published
commit replaced one of them, name the old one with `--superseded COMMIT`.

On successful adoption, `adoption.preserved_paths` lists unresolved local
edits with a recorded base, including those retained by earlier runs. The list
is refreshed even when the checkout is already current.

Adoption rehearses against a copy of the index. When it must retain staged
intermediates, it writes backup refs under `refs/shared-git-publish/backup/`.
Recognized automatic pairs expire after seven days. Pending recovery refs keep
their payload until a later adoption can safely reconcile it.

## Limits

A working-file publication cannot identify another writer's unstaged edits in
the same file. Use a reviewed `--source-root` when edits overlap. Working-file
publication accepts regular files and preserves their executable bit.
Adoption can refuse overlapping edits, an active Git operation, or an index
lock. The checkout holds those edits for you to resolve. A file with NUL bytes
that both sides changed is always a conflict.

CI runs the tests on macOS and Linux. On macOS we also ran them with Git 2.38.5
and 2.43.7; only tests for partial clones fail there. In a partial clone
(`git clone --filter=...`), use Git 2.45 or newer: with an older one, `adopt`
can refuse.

- `publish` and `publish-commit` default to `--remote origin --branch main`, not to your
  current branch. A repository whose branch is `master` needs `--branch master`.
- `--path` and `--delete` are paths from the top of the repository.

- Commits are built with `git commit-tree`, so `pre-commit`, `prepare-commit-msg`, `commit-msg` and `post-commit` hooks do not run. The push is a `git push`, so a `pre-push` hook runs.

## Other tools

| | Choose it when |
| --- | --- |
| shared-git-publish | writers stay in one checkout with the Git index and remote you already have |
| [Git worktree](https://git-scm.com/docs/git-worktree) | each writer can have a separate working tree and index |
| [Jujutsu](https://docs.jj-vcs.dev/latest/working-copy/) | you want the working copy recorded as a commit, with separate workspaces |
| [GitButler](https://gitbutler.com/) | you want to arrange parallel and stacked branches |


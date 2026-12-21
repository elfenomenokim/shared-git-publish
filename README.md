<div align="center">

<img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/logo.svg" width="96" height="96" alt="Two working lines, one of them published upward">

# shared-git-publish

Publish explicit Git work and advance shared checkouts while preserving local edits.

[한국어](README.ko.md) · Python 3.9+

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Install](#install) · [Quick start](#quick-start) · [Why](#why) · [Reference](#reference) · [Limits](#limits)

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/dark.gif">
    <img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/light.gif" width="900" alt="Two files are edited in one checkout; note.txt is published to the remote while the edit to api.py stays in place">
  </picture>
</p>

## Install

From the source directory, run `pipx install .` or `uv tool install .`.
In an activated virtual environment, run `python -m pip install .`.

Use Git 2.38 or newer and Python 3.9 or newer. The package uses POSIX file locks.
Install `lsof` to let it verify that an old index lock has no holder.

## Quick start

In a temporary checkout called `work`, commit `note.txt`, push it to
`origin/main`, and then edit it. These commands show the status fields from that
example. The full JSON also carries commit IDs and recovery details.

```console
$ shared-git-publish publish --repo work --path note.txt --message 'Update note' | jq -c '[.publication.status, .adoption.status]'
["published","adopted"]
$ shared-git-publish adopt --repo work --target origin/main | jq -c '.adoption.status'
"up_to_date"
$ shared-git-publish publish-commit --repo work --tip HEAD --path note.txt --no-adopt | jq -c '[.publication.status, .adoption.status]'
["up_to_date","skipped"]
```

## Why

Several people or coding agents editing one checkout share one index. A plain `git commit` takes whatever another writer had staged, and `git pull` stops on a file someone is still editing. This tool builds the commit in a private index from the paths you name, pushes it onto the remote tip, then advances the checkout. Edits it was not given stay where they are, and it reports the paths that stop it instead of overwriting them.

| | Choose it when |
| --- | --- |
| shared-git-publish | writers stay in one checkout with the Git index and remote you already have |
| [Git worktree](https://git-scm.com/docs/git-worktree) | each writer can have a separate working tree and index |
| [Jujutsu](https://docs.jj-vcs.dev/latest/working-copy/) | you want the working copy recorded as a commit, with separate workspaces |
| [GitButler](https://gitbutler.com/) | you want to arrange parallel and stacked branches |

## Reference

| Command | Effect |
| --- | --- |
| `publish --repo R --path P --message M` | Build a commit on the remote tip with a private index. Repeat `--path` for each working file. |
| `publish-commit --repo R --tip OID --path P` | Send the already-committed history leading to the tip. Repeat `--path` to name the unit's paths. Review the entire outgoing history before running this command. |
| `adopt --repo R --target OID` | Advance the current branch to a locally resolvable commit. It can align patch-equivalent history and skips genuinely unpublished local commits. |

Both publish commands default to `--remote origin --branch main` and support
`--no-adopt`. For working files, `--base` records where you began editing and
`--source-root` supplies a reviewed tree of owned bytes. Use `--delete P` to
remove a file whose base version is still on the remote. Use `--allow-empty`
when an empty file is the intended replacement for a nonempty one.

Read `publication.status` and `adoption.status` separately in schema version
1. A publication can land even when the local checkout refuses to advance.
The publish commands exit 0 on success or no change. A standalone `adopt`
exits 0 when adopted or current, 2 when refused, and 3 when skipped. An
unconfirmed push needs remote reconciliation before another attempt.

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
lock. The checkout holds those edits for you to resolve. The package has local
macOS coverage and CI jobs for macOS and Linux.

Run the local Git fixtures when contributing. [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

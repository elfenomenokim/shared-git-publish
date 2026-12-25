<div align="center">

<img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/logo.svg" width="96" height="96" alt="Two working lines, one of them published upward">

# shared-git-publish

**Push your files from a shared checkout and leave the other edits alone.**

[한국어](https://github.com/elfenomenokim/shared-git-publish/blob/main/README.ko.md) · [Install](#install) · [First use](#first-use) · [Reference](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/reference.md)

[![PyPI](https://img.shields.io/pypi/v/shared-git-publish)](https://pypi.org/project/shared-git-publish/)
[![tests](https://github.com/elfenomenokim/shared-git-publish/actions/workflows/tests.yml/badge.svg)](https://github.com/elfenomenokim/shared-git-publish/actions/workflows/tests.yml)
[![license](https://img.shields.io/github/license/elfenomenokim/shared-git-publish)](https://github.com/elfenomenokim/shared-git-publish/blob/main/LICENSE)

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/dark.gif">
    <img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/light.gif" width="880" alt="Two files are edited; note.txt is pushed to the remote and the edit to api.py stays">
  </picture>
</p>

When several people or coding agents edit one checkout, they share one Git index. A plain `git commit` takes what someone else staged, and `git pull` stops on a file they are still editing. shared-git-publish builds a commit from the files you name, pushes it, and moves the checkout forward around the other edits.

Use it to:

- push your own files while others keep editing the same folder
- push without committing what someone else has staged
- bring a checkout up to date without losing local edits

## Why use it

- **Only the files you name go out.** Other files, staged or not, are not committed.
- **No pull first.** The commit is built on the newest remote commit.
- **It merges, or it stops.** Edits in different parts of one file are combined. A conflict sends nothing.
- **It tells the two results apart.** JSON says whether the push worked and whether your checkout moved.
- **It does not push blindly again.** After an unclear push it checks the remote.

If each writer can have a separate folder, another tool fits better: see the [comparison](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/reference.md#other-tools).

## Install

You need macOS or Linux (not Windows), Git 2.38 or newer and Python 3.9 or newer. With [uv](https://docs.astral.sh/uv/getting-started/installation/):

```sh
uv tool install shared-git-publish
```

Or `pipx install shared-git-publish`. If the command is not found, run `uv tool update-shell` and open a new terminal.

## First use

Try it on a practice repository first: it pushes only to a folder on your disk. Git needs your `user.name` and `user.email` set.

**1. Make the practice repository.**

```sh
git init -q --bare -b main practice.git
git clone -q practice.git work
cd work
echo 'first note' > note.txt
echo 'def ping(): return "ok"' > api.py
git add note.txt api.py
git commit -qm Start
git push -q origin HEAD:main
```

**2. Edit both files,** as two people would.

```sh
echo 'second note' >> note.txt
echo '# still editing' >> api.py
```

**3. Push only your file.** In a real repository on another branch, add `--branch NAME`: without it this pushes to `main`.

```sh
shared-git-publish publish --repo . --path note.txt --message 'Update note'
git status --short
```

The first command prints one line of JSON with `"publication": {"status": "published"` (it was pushed) and `"adoption": {"status": "adopted"` (your checkout moved up). `git status` then shows only ` M api.py`: the other edit is still there.

## Before you use it

- **It works file by file.** Someone else's uncommitted edits inside a file you name go out too.
- **Commit hooks do not run** (`pre-commit`, `commit-msg`). A `pre-push` hook does.
- It really pushes. There is no dry run.
- Give paths from the top of the repository, not from the folder you are in.
- `refused` or `skipped` under `adoption` means your checkout did not move. If it says `published`, do not push again: read `reason`, fix that, then run `shared-git-publish adopt --repo . --target origin/main`.
- It writes backup refs under `refs/shared-git-publish/` in your repository.
- In a partial clone use Git 2.45 or newer.
- Version 0.2.0 could push a shared log as an empty file. If you used it, [check your logs](https://github.com/elfenomenokim/shared-git-publish/blob/main/CHANGELOG.md#030---2026-12-24).

Every command, the merge rules and the exit codes are in the [reference](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/reference.md).

[Changelog](https://github.com/elfenomenokim/shared-git-publish/blob/main/CHANGELOG.md) · [Contributing](https://github.com/elfenomenokim/shared-git-publish/blob/main/CONTRIBUTING.md) · [Security](https://github.com/elfenomenokim/shared-git-publish/blob/main/SECURITY.md) · [Report a problem](https://github.com/elfenomenokim/shared-git-publish/issues/new/choose)

---

If it kept someone's work safe, a [star](https://github.com/elfenomenokim/shared-git-publish) helps others find it.

[MIT licence](https://github.com/elfenomenokim/shared-git-publish/blob/main/LICENSE)

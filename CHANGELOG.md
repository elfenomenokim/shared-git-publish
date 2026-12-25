# Changelog

## [0.3.1] - 2026-12-26

### Fixed

- A branch that the remote does not have now says so and names `--branch`.
- A path typed from a subfolder now suggests the path from the repository root, not another file.

### Changed

- README pages rewritten around a practice repository; commands, limits and the comparison moved
  to `docs/reference.md` and `docs/ko/reference.md`.

## 0.3.0 - 2026-12-24

### Fixed

- **Data loss in 0.2.0.** `publish` could replace a shared log on the remote with an empty file
  and still answer `"status": "published"`. This happened when the log held a NUL byte and both
  you and somebody else had changed it since your checkout's commit. 0.3.0 reports a merge
  conflict and sends nothing. 0.1.0 is not affected.

  Shared logs are `*.jsonl`; `CHANGELOG.md`, `BACKLOG.md`, `DECISION_LOG.md`, `PROGRESS.md`,
  `MEMORY.md`, `RELEASE-LEDGER.md`, `SHOPPING.md`, `.workflow-state.md` and `active*.md` in
  upper or lower case; and daily notes such as `memory/2026-12-24.md`.

  If you used 0.2.0, look for such files that became empty:

  ```sh
  git fetch origin
  git log --all --oneline --find-object=$(git hash-object /dev/null) -- '*.md' '*.jsonl'
  ```

  The list also names files that were emptied on purpose or were empty from the start. For a real
  loss, `git show COMMIT^:PATH` prints the version that was on the remote before. Your own
  version was left in the checkout that published it.

- With an older Git (seen with 2.38 to 2.45), backup refs were not recognised: they never expired,
  and after enough of them `adopt` refused with `backup_ref_cap`.

### Changed

- `publish` and `adopt` start fewer Git processes, which shortens most runs. Commands, options
  and JSON are unchanged. `publish` writes the new tree directly instead of filling a private index.
- An edit you make to a file while its publication runs stays in the checkout as an ordinary change
  on top of the published version.
- When another publication moved the checkout while `publish` waited for the lock, it reads the
  named files again.
- `adopt` counts its backup refs in full at most every six hours. It notes the time in
  `.git/shared-git-publish-backups-checked`.

### Removed

- For Python callers: `cli.legacy_publish` and the `record_files` argument of `publish.publish`.
  The command line never used them.

## 0.2.0 - 2026-12-21

### Added

- `publish` merges shared logs (changelogs, backlogs, JSON Lines and daily notes) when both sides
  changed different entries, and refuses an edit of the same entry with all three versions.
- `publish` suggests the closest existing path for a mistyped or doubled path.
- `adopt` lists local edits it kept in `adoption.preserved_paths`, also when the checkout is
  already current.

### Fixed

- `adopt` advances past untracked files that are byte-identical to the incoming ones and past
  tracked CRLF files that the incoming commit deletes.

## 0.1.0 - 2026-11-23

### Added

- Publish explicit working paths from a private index, with bounded recovery from
  remote ref races.
- Publish an already-committed tip with `publish-commit`.
- Advance a checkout with `adopt`, preserving local staging and working edits or
  reporting the paths that prevent adoption.
- Return schema version 1 JSON with separate publication and adoption results.

# Changelog

## Unreleased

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

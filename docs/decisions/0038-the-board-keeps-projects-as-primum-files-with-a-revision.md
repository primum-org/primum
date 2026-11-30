# 0038. The board keeps projects as `.primum` files, and a change says the revision it saw

- Status: Accepted
- Date: 2026-11-30

## Context
Block 5.4b puts the project on the board, so that a phone can edit it with the operations of
`core` (decision 0037). Until now the board only kept packages. Open: how a project is kept
on the card, what happens when two devices edit the same one, and what is taken as a
project from outside.

## Decision
- **One `.primum` file per project**, `projects/<id>.primum` in the data directory, written
  by `primum_core.archive` and replaced whole with a rename. One file is one atomic change,
  and the archive is deterministic, so its hash names the project's content.
- **That hash is the revision.** An operation says the revision it was made on and is
  refused if the project is another by then (`project.revision_stale`); an upload replaces
  a project the board keeps only by naming the revision it replaces (`project.exists`).
  Nothing is merged and nothing is locked.
- **Projects and packages are apart.** Storing or editing a project touches nothing that
  runs. The project store (`primum_runtime.projects`) knows nothing of the controller.
- **A project is kept with its problems** and checked whole each time it is read or
  changed, against every shipped board profile and driver, off the event loop.
- **A zip made by hand is taken when it is clear what it holds** (one top folder with
  `project.json`; `__MACOSX/` and `.DS_Store` left out). This lives in `core`'s reader, so
  the CLI and Primum Studio read the same files the board does.
- **Uploads are capped at 8 MiB**, before the zip is read.

## Alternatives considered
- A folder per project, a file per project file: readable on the card, but a change of
  several files is not atomic without a journal, and the revision would need a walk.
- The last change wins: simplest, and a phone left open on a table silently undoes what
  another did. Merging per field: operations are small enough to allow it later, but it
  needs a history of operations, which nothing asks for yet.
- A counter as revision: shorter, but two boards (or a board and a laptop) would give the
  same number to different projects; the hash is the same wherever the project is the same.
- Refusing hand-made zips: stricter, and the first thing a person without the CLI does is
  compress the folder.

## Consequences
- Every operation reads, checks and writes the whole project: fine for the projects of v1
  (the largest example, 6 kB); projects with audio will want their media kept apart.
- A client must keep the revision it read and handle `project.revision_stale` by reading
  again. The revision of the answer is the one for its next change.
- The archive of a given zlib is the same bytes; a board updated to another zlib gives the
  same project another revision the next time it writes it, which is only a stale answer.
- No project is deleted yet, and the trace says nothing of projects.

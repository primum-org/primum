# 0041. Files are created, moved and deleted by operations that name them by id

- Status: Accepted
- Date: 2026-12-01

## Context
Block 5.5 brings the file explorer: a person adds a sequence, renames it, puts it in a
folder, throws it away. Until now the two operations of `core` changed what is inside a
file. What was open: how a file is named in an operation, whether folders are things to
operate on, what a new file holds and who makes its id, which paths are taken, and what
becomes of whoever uses a file that is deleted.

## Decision
- **Three operations, on files alone**: `create_file`, `move_file` (a rename is a move),
  `delete_file`. A project is its files by path (decision 0037) and a folder is there while
  a file is inside it: there is nothing else to create, move or delete.
- **A file is named by its id; only where it goes is a path.** As every operation names
  what it changes (decision 0037), and so an operation asked on a list of files that is no
  longer the one names the same file wherever it now is.
- **Whoever asks makes the id of a new file.** `core` makes none (it is pure), and refuses
  one that anything in the project already has.
- **A new file is the least its schema takes**, and must read on its own. An automation
  has no such form, so it cannot be created until the operation can carry what it needs.
- **A path is taken under the rules of the `.primum` file**, which moved to
  `primum_core.paths` to be shared: names every system can hold, sixteen folders at most,
  no two files a disk would make one. Besides: no name starting with a dot (a hidden file
  is no part of a project), no character a person would not see (two names would look
  the same), an extension of a project file, and, moved, the one it had.
- **Deleting is never refused for what uses the file.** The project is left with the
  problems `load_workspace` lists at whoever referred to it, as decision 0037 has it for
  every operation. Whoever shows the project asks before, and says what it broke after.

## Alternatives considered
- Naming files by path: an operation made on an old list of files would move or delete
  whatever is now at that path.
- Operations on folders: a second way to do what moving each file does, with its own rules
  for what is inside and no id to name a folder by. A screen that moves a folder sends one
  operation per file; that it is not made whole is noted.
- `core` making the id from the content or the path: two files created alike would clash,
  and an id would mean something.
- Refusing to delete what something refers to: it cannot be known for a `.vars` file,
  whose names are used by name within scopes; it needs every file to read, which a project
  being fixed does not give; and an element a sequence uses could not be deleted until
  there is an editor to take it out of the sequence first.
- A new automation with empty `when` and `do`: a file that does not validate stops the
  checks of the whole project until it is filled, and nothing can fill it yet.

## Consequences
- A file that is not JSON, or has no id, cannot be moved or deleted by an operation; nor
  can either of two files with the same id.
- Moving a `.vars` file changes who sees its names; the project may be left with problems.
- Deleting cannot be undone by `core`: whoever keeps the project decides what to keep of
  before (the board keeps nothing yet).
- Renaming a folder is one operation, and one revision, per file.

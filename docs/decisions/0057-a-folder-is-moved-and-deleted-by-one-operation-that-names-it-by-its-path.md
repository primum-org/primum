# 0057. A folder is moved and deleted by one operation that names it by its path

- Status: Accepted
- Date: 2026-12-11

## Context
A project has no folders of its own: a folder is there while a file is inside it (decision
0041). So the web UI moved and deleted a folder file by file, each a change of the project
by itself (decision 0042). That had three costs, each found in review of the folder
chooser (decision 0055):

- It was not all or nothing. A file the board refused, or a board out of reach, part of
  the way left the folder in two places, its sequences away from their variables.
- To refuse beforehand what the board would refuse part of the way, the web UI repeated
  rules of `primum_core.paths` in TypeScript (which two paths are one place, what is in the
  way of a move), and each rule it did not repeat was a bug: a name ending in a dot, two
  folders that differ in their capitals, a `variables.vars` where another is.
- A file with no id to read (a `.wav`, a file that is not JSON) stayed behind: no
  operation could name it.

## Decision
- **`move_folder` and `delete_folder` are operations of `core`**
  (`primum_core.folder_operations`, `docs/specs/operations.md`). Each changes every file
  under a folder, or none.
- **A folder is named by its path**, in `folder`. This is the one place an operation names
  something by where it is: a folder has no id, and no file refers to one. Files still
  refer to each other by id only, and a file is still named by its id.
- **The files of a folder are every file under it**, whatever they are. None is read.
- **A folder is told as a disk tells it**: `Scenes` names `scenes`. A folder moved to where
  one is, but for its capitals or how an accent is written, joins it under the name that
  one has, and so does every folder inside it that meets one there, however deep, so a
  move never leaves two folders, and two scopes, where a disk holds one.
- **Nothing of what a move means is judged**, as with a file (decision 0037): who sees
  which names is a problem `load_workspace` lists.

## Alternatives considered
- **Keep it in the web UI, with a test that holds its rules to `core`'s.** The mirror would
  not drift unseen, but a change that stops part of the way would still leave a folder in
  two places. The test is kept for what the web UI still makes by itself (below).
- **A list of operations applied as one** (a batch). More general, and more to decide: what
  a revision is inside it, what its issues point at. Nothing else needs it yet.
- **Give folders ids.** A change of every format for something no file refers to.

## Consequences
- The web UI asks one operation for a folder and says what the board answers; it no longer
  finds what is in the way, nor resolves capitals, and has no "stopped part of the way".
- What it still makes by itself is held to `core` by cases both test suites read
  (`packages/core/tests/cases/paths.json`): the name of a folder from what was typed, which
  two folders that have no file yet are one place, and how deep a folder holds another.
- `create_file` and `move_file` to a folder that differs from one there only in its
  capitals still write the path as given: only `move_folder` joins under the name there
  is. The web UI offers folders from the ones there are, so it does not ask for one.
- Any client (the MCP server, a script) moves a folder the same way.
- This replaces what decisions 0042 and 0055 say of a folder being changed file by file.

# 0042. The explorer shows the files as a tree and changes a folder file by file

- Status: Accepted
- Date: 2026-12-01

## Context
Block 5.5b puts the operations on files (decision 0041) on a screen. What was open: where
the explorer is, what a file shows before its editor exists, who makes the id of a new
file, what is done with a whole folder when no operation names one, and what a person is
told before deleting something others use.

## Decision
- **A section of the project's page**, between what the project says of itself and its
  variables: a tree of folders, each file a row that opens. No page of its own until the
  editors make the project's page too long.
- **A row says the file's name, its kind in a word and how many problems it has.** Opened:
  its problems, the form that renames or moves it (one field for the name without its
  extension, one for the folder: one `move_file`) and the button that deletes it. What is
  inside a file is for the editor of its kind. The kinds have no icons yet
  (`design/README.md` lists them as missing), so the word stands alone.
- **The web UI judges no name.** It sends the path as typed, without the spaces and bars
  around it, and shows why the board refused it. The rules are in one place, `core`.
- **The browser makes the id of a new file**, with `crypto.getRandomValues`: the board is
  reached without HTTPS, where `crypto.randomUUID` is not there.
- **An automation is not offered as a kind to create**: `create_file` has no empty form
  for it (decision 0041). Its row is shown, moved and deleted as any other.
- **A file no operation can name is shown and says so**: one that is no project file, is
  not JSON or has no id to read. The project's own file and hidden files are not shown.
- **A whole folder is renamed, moved or deleted file by file**, one operation each, on the
  revision the one before left. It is not one change: the first the board refuses stops
  the rest, the ones before it stay made, and the form says how many of how many were done
  and why it stopped; when the board did not answer, that nobody knows whether the
  next one was made. A file no operation can name stays, and the form says how many will.
- **The files of a folder go in the order that leaves each a free place**: taken deeper
  inside itself, the deepest first; taken anywhere else, the least deep first.
- **The changes a project's page asks for are made one at a time**, each on the revision
  the one before left: two forms saved at once do not find each other's revision stale.
- **Two files with one id are two rows with nothing to do**: the id names neither
  (decision 0041), so the screen offers neither what the board would refuse.
- **Deleting is asked for twice and says nothing is kept.** Deleting a file also lists
  the files that hold an id it defines: found in their text, so it is a warning that may
  name a file that only happens to hold it, not what the board will say.

## Consequences
- A folder half moved is a state a person can be left in: files in both places, each
  valid as a path. Asking again finishes it. Making it one change needs an operation of
  `core` on a folder, or one that carries several: not decided.
- Each file of a folder moved is a revision, so a project with many files asks the board
  many times and another device sees each step.
- A file moved to another folder is another row of the tree: it closes, and what says it
  was saved goes with it; the file where it now is says so.
- The same refusal reads slightly off for a name: the screen says the project "would be
  left with a problem" above the reason. The reason below is exact.

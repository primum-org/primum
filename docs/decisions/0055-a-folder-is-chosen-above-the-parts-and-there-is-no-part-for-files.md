# 0055. A folder is chosen above the parts, and there is no part for files

- Status: Accepted
- Date: 2026-12-11

## Context
The project's page had a part, *Files*, that listed every file as a tree (decision 0042).
Everything in it was a variable file, a hardware file, a sequence, an event, a schedule or
an automation: things the other parts already showed and made. A person who does not
program had to learn what a `.vars` file is to make their first variable, and to type a
path to put a sequence in a folder. What a folder is for (a scope for names, and a way to
keep a large project in order) was nowhere to be seen.

## Decision
- **The folder is chosen above the parts**, in a tree that opens in place: the project's
  own folder first, each folder a level in from the one it is inside. Variables, Sequences
  and Automations show what is in the folder chosen and make what is new there. Summary
  and Hardware are of the whole project, and Hardware says so when another folder is
  chosen.
- **Each folder has its actions in its row**, as icons with a name: a new folder inside,
  rename or move, delete. Each is one operation on the folder, all of it or nothing
  (decision 0057).
- **A new folder is only a place until something is in it.** A project has no folders of
  its own, so the page keeps the new one, says it is empty, and forgets it with the page.
  Nothing is asked of the board for it.
- **No path is typed.** The name of a folder is one name: what no name holds, a bar
  included, is a space. A folder is renamed by its name and moved by choosing the folder it
  goes inside, among the ones that are not inside it; to move it into one that is not there
  yet, that one is made first. What is a file of its own is moved by choosing too.
- **No form asks for a folder or a file name.** What is made is made in the folder chosen;
  its file is named from its name (a sequence, an event, a schedule, an automation) or
  after its kind (`variables.vars`, `hardware.hw`). The first variable or constant of a
  folder makes its `.vars` file, as a change of its own before it.
- **What a folder sees of other folders is shown, greyed, under its own variables**: all of
  the folders above, the nearest first, and what is imported, taken from what the board
  says the folder sees. No name hides another, since `core` has no shadowing: two of one
  name in sight are a problem, and both are listed. It is read there and changed in its
  folder, which pressing it chooses.
- **What is a file of its own is moved from its form** (`move_file`): a sequence, an event,
  a schedule, an automation. The page follows it to the folder it went to, so that it is
  still in sight and says it was moved. A sequence is deleted from its page, which only Files did.
- **The files no part shows are listed in Summary**, each with why nothing is done with it.
- **The folder chosen is state of the page**, not of the address: an address still names a
  part and a sequence, and a sequence's page is shown whatever folder is chosen.
- **The new folders and the folder chosen are kept for the tab**, by project (the
  browser's session storage, the first thing the web UI keeps there): whoever makes a
  folder and reads the page again finds it. Nothing of the project is kept there, only
  paths; where the browser keeps nothing, they are of the page alone.
- **What is being typed for something new is of the folder it is typed in.** Another
  folder chosen starts every such form clean, in every part: what is on the page is what
  is in the folder chosen, and nothing is made in a folder it was not typed in.

## Alternatives considered
- **Keep Files next to the chooser.** Two places that do the same, one of them in the
  words of the format.
- **Show every folder's things in each part, grouped by folder.** Long in a project that
  uses folders, and it hides what a folder sees and what it does not.
- **Put the folder in the address.** A folder's path has bars and any text; the address of
  a part and of a sequence would change for every link there is. It can be added later.
- **Take what is being typed along to the folder chosen next.** It saves typing a name
  again, but a new variable's form cannot (its section is of its folder), and one rule for
  every part is told more easily than two.
- **An operation that makes an empty folder.** A change of the project's format for
  something the page can hold; a folder with nothing in it means nothing to the board.

## Consequences
- A variable, a constant, a board or an element cannot be taken to another folder: they are
  inside a file, and there is no operation for it. Neither can a `.vars` or a `.hw` file be
  renamed or deleted by itself from the web UI; deleting its folder, or everything in it,
  is what there is.
- A file with no id to read can only be seen (as before): to take it away, the project is
  given to the board again without it.
- Hardware made from the web UI is in the project's own folder.
- The action icons are the ones the brand has (`u-plus`, `u-more`, `u-x`); one of a pencil
  and one of a folder go with the brandbook.
- This replaces what decision 0042 says of where the tree is shown; what it says of a
  folder being changed file by file is replaced by decision 0057.

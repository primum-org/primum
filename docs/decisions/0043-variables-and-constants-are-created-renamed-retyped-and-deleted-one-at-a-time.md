# 0043. Variables and constants are created, renamed, retyped and deleted one at a time

- Status: Accepted
- Date: 2026-12-01

## Context
Block 5.5a-2 gives `core` the operations the screens of variables and constants need:
until now a variable could only have its values changed, and a constant nothing. What was
open: how the new operations are shaped, what becomes of whoever writes a name that
changes, and what a change of type asks for.

## Decision
- **Three operations for each**: `create_variable`, `set_variable`, `delete_variable`, and
  the same for `constant`. One changed or deleted is named by its id; one created names the
  `.vars` file it goes in by the file's id, and brings its own id, made by whoever asks
  (decisions 0037, 0041). It goes last in its list.
- **`set_variable` also takes `name` and `type`**, and `set_constant` takes `name`, `type`
  and `value`. A constant has no optional field, so nothing to clear.
- **A rename changes that variable or constant alone** (Joan's choice). Conditions and
  actions write a name, not an id: whoever wrote the old one is left with a problem the
  project lists, the same as whoever used a deleted file (decision 0041). An operation
  that rewrote every use would change many files and judge expressions; it can come
  later, on top of this one.
- **A change of type has no rule of its own.** The rule there already is does it: the
  object must not be left with a problem it did not have. So a type the initial value is
  not of needs a new `initial` in the same operation, and a type without limits needs
  them cleared in it. Nothing is taken away that was not asked for.
- **A new variable or constant must have no problem of its own**, since there is no
  before to compare with. A name another has is the project's problem, not its own.
- **Deleting is never refused**, whatever uses it and whatever problems it has.

## Consequences
- The web UI must send `clear` with a change of type to text or yes/no, and a new
  `initial` when the old one does not fit: the form of 5.5c does it, not `core`.
- A rename can break a project that was valid. The screen should say who writes the name
  before it is changed, as the explorer does before deleting a file (decision 0042).
- The same three verbs, on the list a file holds, are what boards and elements of a `.hw`
  file need next: the code that finds, adds and removes a listed thing is shared.

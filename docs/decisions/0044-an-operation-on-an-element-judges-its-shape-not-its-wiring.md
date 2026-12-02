# 0044. An operation on an element judges its shape, not its wiring

- Status: Accepted
- Date: 2026-12-02

## Context
The second part of block 5.5a-2 gives `core` the operations on the boards and elements of
a `.hw` file. They follow decision 0043 (create, set, delete; named by id; a new one must
have no problem of its own). What was open: what a problem "of its own" is for an element,
whose validity depends on its board's profile, on the other elements and on its driver;
whether its type can change; and how its configuration is edited.

## Decision
- **Six operations**: `create_board`, `set_board`, `delete_board`, `create_element`,
  `set_element`, `delete_element`, shaped as those of variables and constants.
- **The problems of an element's own are its shape** (Joan's choice): what its schema
  says, and the fields its type needs or does not take. A pin the board does not have or
  that another element has, a board that is not there, a model with no profile, an option
  the driver does not take or a value outside its limits are problems of the project:
  the operation is applied and `load_workspace` lists them. `apply_operation` keeps taking
  only the files and the operation; it is given no profiles and no drivers.
- **A type can be changed** (Joan's choice), by the rule there already is: the same
  operation gives what the new type needs and clears what it does not take. The element
  keeps its id, and whoever uses it still does.
- **`config` is replaced whole** when given and removed with `clear`. No operation changes
  one option: the screen sends the list.
- **Deleting is never refused**: a board deleted leaves its elements wired to none, an
  element deleted leaves the sequences and events that used it with a problem.
- **`type` is one field of the operation's schema** for values and for elements, with the
  types of both; which family it must be of is judged on the object, at its place.

## Consequences
- A hardware file given with problems is fixed step by step with the same operations: a
  pin can be moved while the board is still missing.
- The web UI learns that a pin is taken or does not exist from the project's problems
  after the change, not from a refusal; the form of 5.5c shows the problems at the element
  and may check before sending, with the profile it has.
- The checks of an object's own problems moved to `primum_core.own_problems`; the order of
  the issues of a refusal is by place, code and field, the same every run.

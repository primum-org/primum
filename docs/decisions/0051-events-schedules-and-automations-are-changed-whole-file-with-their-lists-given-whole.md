# 0051. Events, schedules and automations are changed by the file, and their lists are given whole

- Status: Accepted
- Date: 2026-12-10

## Context
Block 5.7 is the part of the web UI where automations and schedules are made, in three
parts: the operations (a), then the screens. This is the first: what `core` lets anyone
change in a `.evt`, a `.sched` and a `.auto` file. Each of them is one thing, as a `.sec`
is one sequence, and `set_sequence` (decision 0048) already changes a file named by its id.
What was open: how the things inside them that have no id are changed (the times and
windows of a schedule; the events, the schedules and the actions of an automation), how an
automation is created when it has no empty form (decision 0041 left it refused), and what
a problem "of its own" is for each.

## Decision
- **Three operations**: `set_event`, `set_schedule`, `set_automation`, shaped as
  `set_sequence`: named by the id of the file, only what is given changes, `clear` takes
  away what the file may be without.
- **What has no id is given whole** (Joan's choice). `times`, `windows`, `when`, `during`
  and `do` replace the list the file had, as `arguments` in a clip and `config` in an
  element.
- **An automation is created by `create_file` with its `when` and its `do`**, which are
  needed for an `.auto` and refused for any other kind. It may be given `enabled`,
  `during` and `if` as well, so that one with a condition or a schedule, or one that is
  off, is never in the project half made. There is no `create_automation`:
  a file is still made by one operation, whatever its kind.
- **The problems of their own are their shape**: what the schema says, the fields of an
  event going with its source, the fields of an action going with the action, a window
  that closes when it opens, and an `if` that cannot be read. None of them can be made
  right by another part of the project. That what they name is there and seen, that the
  names of an `if` are known and its types go together, that the project has a time zone,
  are the project's: the operation is applied and `load_workspace` lists them.
- **A field given another value is judged as new.** The problems of the value it replaces
  are not taken off those of the one given, as they are for the rest of the file:
  nothing of the old value is left to excuse them. It holds for every field any operation
  changes, a list, an object, a text or a number (`arguments` of a clip, `config` of an
  element, the `if` of an automation, the `initial` of a variable). A file with a problem
  is still fixed field by field; what it no longer takes is one bad value for another in
  the same field.
- **A list given empty is the list taken away**, where it may be: the file has one way to
  say it.
- **The ids given are written in small letters**, as the element of a new track is
  (decision 0048).
- **`when` and `do` are never cleared nor left empty**: the schema asks for one at least,
  and an automation that nothing starts or that does nothing is not one.

## Alternatives considered
- *One operation for each time, window and action* (`add_schedule_time`, `set_…` by
  position): smaller changes, and two people would undo each other less. But they have no
  id, so they would be named by position, which another change moves; giving them ids is a
  breaking change of three formats for lists that are short and edited by one person at a
  time.
- *`create_automation`*: a second way to make a file, with the path rules of `create_file`
  said twice.
- *An empty form for an automation* (no `when`, no `do`): the format would take a file
  that can do nothing, and every reader of it would have to bear it.
- *Judge what is named* (the event exists, the variable takes that value): fewer mistakes
  get in, but an automation could not be written before its sequence, and a project
  uploaded with problems could not be fixed step by step. The project already says these
  problems.

## Consequences
- A screen that edits a schedule or an automation keeps the whole list and sends it on
  each change; two changes to one list at once, the last wins.
- Changing the source of an event, or the action of a step, is one operation that gives
  and clears the fields of the two cases.
- A form that creates an automation must ask for what starts it and one thing it does
  before there is a file.
- The steps of a `do` could be given ids later, with a migration, if editing them one by
  one is needed.

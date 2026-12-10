# 0052. Automations, events and schedules share a part, and the board gives the names each folder sees

- Status: Accepted
- Date: 2026-12-10

## Context
Block 5.7 ends with the screens that make and change automations, events and schedules
with the operations of decision 0051. What was open: where they go in a project's page,
which has five parts already; how a condition is written on a phone; how an automation is
created, since it has no empty form; whether each has a page of its own, as a sequence
does (decision 0050); and where the names a condition and an action may use come from,
which the board gave only for sequences.

## Decision
- **One part, *Automations*, with three lists** (Joan's choice): automations, events and
  schedules. Events and schedules are there for automations to use; a sixth part is
  already more than a narrow phone shows at once.
- **Each is a form that opens in its place**, as a variable or an element, with no
  address of its own: an automation is a handful of fields and has no preview to give it
  a page.
- **The condition is a text** (Joan's choice), in the language of `expressions.md`, with
  the names it may use under it, each a button that writes it. The screen does not read
  it: the board refuses one it cannot read, and the project says the names it does not
  know and the types that do not go together.
- **The board gives, with a project, the constants and variables each folder sees**
  (`seen`), not those of each automation: an automation's are its folder's, and a new one
  has names to offer before its file is there. A folder not listed sees what the nearest
  one above does.
- **Each is made where it is listed.** An event and a schedule ask for a name and a
  folder and start as the least there is. An automation is its whole form: it is made by
  one `create_file` once something starts it and it has one complete step. The file is
  named from the name of the thing, without what a path does not hold, and the name is
  kept as written: a name is free text, and never a folder. The explorer still makes no automation.
- **The steps of an automation are moved with buttons**, up and down, not dragged: their
  order is the order they are done in, and a button works with one thumb.
- **The screen judges nothing**, as decision 0050: it does not send what is plainly not
  finished (nothing starts it, a step without its sequence, a time without its hour), and
  everything else is the board's to say.

## Alternatives considered
- *Two parts* (automations; events and schedules): each list shorter, but the bar of parts
  would have seven, and making an automation would mean going to another part for the
  event it lacks.
- *A builder of conditions* (a name, a comparison, a value): no syntax to learn, but it
  covers only the simplest conditions of a language the board already reads whole, and a
  condition written by hand would have no way to be shown in it.
- *The names of each automation*, as `names` for sequences: the same answer for every
  automation of a folder, repeated, and none for the one being made.
- *Work the names out in the browser* from the `.vars` files: the rules of scopes
  (imports, exports) would be written twice.
- *A page for each automation*: one more level to go in and out of for a short form.

## Consequences
- A project's answer is larger by the names of each folder that has a `.vars` file.
- Changing an automation that is running changes nothing on the board until the project
  is deployed (5.8); the part says so.
- An automation cannot be tried from its form yet.
- A condition is as hard to write as the language is; a help for it can be added under
  the field without changing how it is kept.

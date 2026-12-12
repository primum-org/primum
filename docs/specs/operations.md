# Operations: editing a project

Every edit of a project is an operation: a small JSON document that says what to change.
`core` applies it (`primum_core.operations.apply_operation`): the project's files and the
operation in, the files with the change, or the issues that refuse it, out. The web UI, the
MCP server and Primum Studio send the same operations; none of them edits a file itself
(decision 0037). The format is `schemas/operation.schema.json`.

A project is its files, as `load_workspace` takes them (`workspace.md`): path → content. The
files given are never changed; the ones that come back are the same objects, except the one
the operation changed.

## The operations there are

| `op` | Changes | Names it by | May set | May clear |
|---|---|---|---|---|
| `set_project` | the manifest, `project.json` | nothing: a project has one | `name`, `description`, `timeZone` | `description`, `timeZone` |
| `create_variable` | the variables of a `.vars` file: a new one, last | `file`, the id of the `.vars` file | `id`, `name`, `type`, `initial` (all needed), `label`, `min`, `max`, `step`, `persistent`, `setting` | |
| `set_variable` | one variable of a `.vars` file | `variable`, its id | `name`, `type`, `label`, `initial`, `min`, `max`, `step`, `persistent`, `setting` | `label`, `min`, `max`, `step` |
| `delete_variable` | the variables of a `.vars` file: one fewer | `variable`, its id | | |
| `create_constant` | the constants of a `.vars` file: a new one, last | `file`, the id of the `.vars` file | `id`, `name`, `type`, `value` (all needed) | |
| `set_constant` | one constant of a `.vars` file | `constant`, its id | `name`, `type`, `value` | |
| `delete_constant` | the constants of a `.vars` file: one fewer | `constant`, its id | | |
| `create_board` | the boards of a `.hw` file: a new one, last | `file`, the id of the `.hw` file | `id`, `name`, `model` (all needed) | |
| `set_board` | one board of a `.hw` file | `board`, its id | `name`, `model` | |
| `delete_board` | the boards of a `.hw` file: one fewer | `board`, its id | | |
| `create_element` | the elements of a `.hw` file: a new one, last | `file`, the id of the `.hw` file | `id`, `name`, `board`, `type` (all needed), `pin`, `activeLow`, `bus`, `address`, `config` | |
| `set_element` | one element of a `.hw` file | `element`, its id | `name`, `board`, `type`, `pin`, `activeLow`, `bus`, `address`, `config` | `pin`, `activeLow`, `bus`, `address`, `config` |
| `delete_element` | the elements of a `.hw` file: one fewer | `element`, its id | | |
| `set_sequence` | what a `.sec` file says of its sequence | `sequence`, the id of the `.sec` file | `name`, `description`, `priority`, `exclusiveGroup`, `whenDone`, `whenStartedAgain` | `description`, `priority`, `exclusiveGroup`, `whenDone`, `whenStartedAgain` |
| `create_clip` | the clips of a `.sec` file: a new one, last on the track of its element | `file`, the id of the `.sec` file | `id`, `element`, `atMs`, `durationMs`, `action` (all needed), `arguments` | |
| `set_clip` | one clip of a `.sec` file | `clip`, its id | `atMs`, `durationMs`, `action`, `arguments` | `arguments` |
| `delete_clip` | the clips of a `.sec` file: one fewer | `clip`, its id | | |
| `set_event` | what a `.evt` file says of its event | `event`, the id of the `.evt` file | `name`, `source`, `element`, `trigger` | `element`, `trigger` |
| `set_schedule` | what a `.sched` file says of its schedule | `schedule`, the id of the `.sched` file | `name`, `times`, `windows` | `times`, `windows` |
| `set_automation` | what a `.auto` file says of its automation | `automation`, the id of the `.auto` file | `name`, `enabled`, `when`, `during`, `if`, `do` | `enabled`, `during`, `if` |
| `create_file` | which files there are: a new one | nothing: it gives the new file its `id` | `id`, `path` (both needed), `name`, and for an automation `when` and `do` (both needed), `enabled`, `during`, `if` | |
| `move_file` | where a file is | `file`, its id | `path` (needed) | |
| `delete_file` | which files there are: one fewer | `file`, its id | | |
| `move_folder` | where every file of a folder is | `folder`, its path | `path` (needed) | |
| `delete_folder` | which files there are: none of a folder | `folder`, its path | | |

```json
{ "op": "set_variable", "variable": "334b5eab-ff76-40b9-aafe-c7155710ff8e",
  "label": "Brightness", "max": 100, "step": 5, "clear": ["min"] }
```

- A field that is not given is left as it is. `clear` lists optional fields to take away.
  An operation on a file has none to take away: `clear` is no field of it, even empty
  (`schema.unexpected_field`).
- A whole number given with a fraction (`12.0`) is the integer it means, wherever it is in
  the operation: it is read so once, before anything judges it, as reading a file does.
- An operation is whole: it is applied with everything it says, or not at all. Limits and the
  initial value that only make sense together go in one operation.
- **A name or a type changed changes that variable or constant alone** (decision 0043).
  Conditions and actions write a variable by its name: whoever wrote the old one is left
  with a problem `load_workspace` lists, as whoever used a deleted file is. No operation
  rewrites them.
- **A type is changed with what makes sense of it, in the same operation.** No rule of its
  own: the variable must not be left with a problem it did not have, so a type its value
  to start with is not of needs an `initial` that is, and a text or a yes or no takes
  `clear` of the limits and the step the variable had.
- **Whoever asks makes the id of a new variable or constant**, as of a new file. It is
  refused (`id.duplicate`) if anything in the project has it, at any depth of any file.
- **A new variable or constant must have no problem of its own**: there is no state before
  it to have had it. Its issues have no location, there being no place in a file for them
  to point at yet; their `field` says where it would be (`variables[2].initial`). A name
  another already has is not a problem of its own: it is created, and the project says so.
- **Deleting is never refused for what uses it**, nor for what the variable or constant is:
  one with problems is deleted all the same.

Boards and elements follow the same rules (decision 0044), with these of their own:

- **An operation judges the shape of an element, not its wiring.** What refuses one is
  what its schema says and the fields its type needs or does not take: a `pin` for a
  digital or a PWM element, a `bus` and an `address` for an I2C device, no `activeLow` on a
  PWM output. Whether its board is there, has that pin and has it free, whether there is a
  profile for a board's model and whether the driver takes the configuration depend on the
  rest of the project and on the profiles and drivers `load_workspace` is given: the
  element is created or changed, and the project says so.
- **A type is changed with what it needs, in the same operation**, as a variable's: an
  input made an I2C device gives `bus` and `address` and clears `pin`. The element keeps
  its id, so the sequences and events that use it still do.
- **`config` is given whole**: the list replaces the one the element had; `clear` takes it
  away. A whole number given with a fraction inside it is written as an integer, as
  everywhere.
- **An element is wired to another board by setting `board`.** A board deleted leaves its
  elements wired to none, with the problem that says so.
- `type` is one field for variables, constants and elements; the type of one is no type of
  another, and is refused as a problem of the object (`schema.not_allowed`, at its place).

Sequences and their clips follow the same rules (decision 0048), with these of their own:

```json
{ "op": "set_sequence", "sequence": "f12a…", "priority": 10, "clear": ["exclusiveGroup"] }
{ "op": "create_clip", "file": "f12a…", "id": "4aaf…", "element": "f346…",
  "atMs": 0, "durationMs": 2000, "action": "fade", "arguments": [{ "name": "to", "value": 80 }] }
{ "op": "set_clip", "clip": "4aaf…", "atMs": 500 }
{ "op": "delete_clip", "clip": "4aaf…" }
```

- **`set_sequence` changes what the sequence says of itself**, and is named by the id of
  its `.sec` file, which is the sequence's. Its parameters, its tracks and its blocks are
  not fields it gives. What refuses it is what the schema says of the fields it changes: a
  problem in a clip or a block neither hides one of these nor counts against the
  operation. A field cleared goes back to the value the sequence has without it.
- **A track has no operation.** It is the clips of one element: `create_clip` says the
  `element`, and the clip goes last on the first track of that element, or on a new track,
  last, when the sequence has none; the track says the element as an id is written, in
  small letters. `delete_clip` of the last clip of a track takes the
  track away. A clip does not say its element, its track does: `set_clip` moves none to
  another element.
- **An operation judges the shape of a clip, not what it asks.** What refuses one is what
  its schema says (a time or a length below zero, an action that is no name) and an
  argument that is not one thing: with `value` and `valueOf` at once
  (`schema.unexpected_field`, `valueOf`) or with neither (`schema.missing_field`,
  `value`), or a name two of its arguments have (`operation.argument_repeated`, `name`,
  at the second), which no other part of the project could make right. Whether its
  element is there and has that action, whether the action takes those arguments, whether
  another clip of the track is in its way and whether a name it takes a value from is seen
  depend on the rest of the project and on the drivers: the clip is created or changed,
  and the project says so.
- **`arguments` is given whole**, as an element's `config`: the list replaces the one the
  clip had; `clear` takes it away. Each is a value written (`value`) or the name it is
  taken from (`valueOf`).
- The order of the clips of a track is the order they were made in; nothing depends on it,
  since each says its time.
- No operation changes the parameters or the blocks of a sequence yet.

Events, schedules and automations are each one file, changed as `set_sequence` changes a
sequence: named by the id of the file, only what is given changes (decision 0051).

```json
{ "op": "set_event", "event": "9c1d…", "source": "element", "element": "f346…", "trigger": "on" }
{ "op": "set_schedule", "schedule": "5e0a…",
  "times": [{ "days": ["sat", "sun"], "at": "09:00" }], "clear": ["windows"] }
{ "op": "set_automation", "automation": "77b2…", "if": "visitors > 0",
  "do": [{ "action": "start_sequence", "sequence": "f12a…" }] }
```

- **What has no id is given whole.** The `times` and `windows` of a schedule, and the
  `when`, `during` and `do` of an automation, are lists of things with no id of their
  own: the list given replaces the one the file had, as `arguments` in a clip. Whoever
  adds one time sends them all. `clear` takes away the ones a file may be without, and
  so does giving one of them empty (`"times": []`): the file says it in one way, without
  the field. An automation always has a `when` and a `do`, so neither is cleared, and
  neither is given empty.
- **A field given another value is judged as new.** An operation is refused only for the
  problems it adds, but nothing is left of a value it replaces, so the problems the old
  one had do not excuse the new one: a `do` whose first action lacked its `sequence` is
  not replaced by another whose first action lacks it, nor an `if` that could not be
  read by another that cannot. It holds for every operation that changes a field, a
  text or a number as much as a list: the `arguments` of a clip, the `config` of an
  element, the `initial` of a variable. A field given the value it had is not changed,
  and keeps what it had; values are told apart as a file writes them (`1` is not `true`).
- **The ids named are written in small letters**, as an id is written: the `element` of an
  event, the `when` and `during` of an automation and the `sequence` of its actions.
- **An operation judges the shape, not what is named.** What refuses one is what the
  schema says of the file and what no other part of the project could make right: an
  event whose fields do not go with its source (an `element` on an event of the phone, an
  event of an element with no `trigger`), an action with the fields of another (a
  `sequence` in `set_variable`, a `set_variable` with no `value`), a window that closes when it opens
  (`schedule.window_empty`), an `if` that cannot be read (the issues of
  `expressions.md`, at `/if`; one too long is said once, by the schema). Changing an event from an element to the phone therefore
  clears `element` and `trigger` in the same operation. Whether the element, the events,
  the schedules, the sequences and the variables named are there and seen, whether the
  names of the `if` are known and its types go together, whether the project has a time
  zone, depend on the rest of the project: the file is changed, and the project says so.
- A time or a window that is none (`25:00`, no days) is refused as the operation is read,
  as any field of the wrong shape, so its issue has no place in a file and says the field
  (`times[0].at`).

## Operations on files

A project is its files, by path; it has no folders of its own: a folder is there while a
file is inside it, so there is nothing to create but files, and a folder is moved or
deleted as all of its files at once (below). A file is
named by its `id`, and only where it goes is a path, `/` between folders (decision 0041).
Code: `primum_core.file_operations`.

```json
{ "op": "create_file", "id": "0b6f…", "path": "scenes/close.sec", "name": "Close" }
{ "op": "move_file", "file": "0b6f…", "path": "night/close.sec" }
{ "op": "delete_file", "file": "0b6f…" }
```

- **`create_file`** adds an empty file of the kind the extension of `path` says, with the
  `id` given: whoever asks makes the id, `core` makes none. What it holds is the least its
  schema takes: no boards or elements (`.hw`, its `name` optional), no constants or
  variables (`.vars`, which has no `name`), no tracks (`.sec`), an event of the phone
  (`.evt`, `source: "ui"`), a schedule with no times (`.sched`); these three need a `name`.
  An automation has no empty form: it needs what starts it and what it does, so
  `create_file` of an `.auto` is given `when` and `do` (and a `name`), as `set_automation`
  takes them, and is refused without them (`schema.missing_field`) or when what they make
  has a problem of its own. It may be given `enabled`, `during` and `if` too, so an
  automation with a condition or a schedule, or one not yet in use, is made in one
  operation; `during` given empty is `during` not given, as `set_automation` takes it.
  Given to a file of another kind, any of the five is refused
  (`schema.unexpected_field`).
- **`move_file`** puts the same bytes at another path: another name, another folder, or
  both. Nothing that refers to the file changes, since references are by id. The extension
  stays, in any case of letters: it is what says the kind. Moved to where it is, nothing
  changes.
- **`delete_file`** takes the file away, whatever uses it.

What refuses them, besides not being an operation (below), each issue with no location:

| Code | When |
|---|---|
| `operation.unknown_file` (`id`) | No project file has that id. Looked for in the JSON of every file of a project type, whatever problems it has; one that is not a JSON object cannot be looked in, and its problem comes with this one. The manifest is no file to move or take away |
| `id.duplicate` (`id`) | Two files have the id named: it names neither. Or the `id` for a new file is already the id of anything in the project, at any depth of any file that reads as JSON |
| `operation.path_not_a_project_file` (`path`) | `create_file`: the path does not end in `.hw`, `.vars`, `.sec`, `.evt`, `.sched` or `.auto` |
| `operation.path_changes_type` (`path`, `extension`) | `move_file`: the path does not end in the extension the file has |
| `operation.path_unsafe` (`path`) | A name of the path is one some system cannot hold, as in a `.primum` file (`workspace.md`: empty, `.` or `..`, ending in a space or a dot, over 255 bytes, with any of `\ : * ? " < > \|` or a control character, a device name of Windows), the file would be more than 16 folders down, a name starts with a dot (hidden files and folders are no part of a project), or the path has a character nobody sees or that looks like a plain space: two names would look the same and be two files (below). A `.primum` file is still read with such a name; an operation gives none |
| `operation.path_taken` (`path`) | Something is there: a file, a folder (a file cannot be named as one), a file where the path needs a folder, or a name a disk would not tell from it (capitals, the two ways of writing an accent). A file's own place is free to it: `Show.sec` may become `show.sec` |
| `schema.missing_field`, `schema.unexpected_field` (`field`: `name`) | `create_file` of a kind that needs a name without one, or of a `.vars` with one |

### On a folder

A folder has no id: it is its path, and it is there while a file is under it. Two
operations change every file of one at once, all of them or none (decision 0057). Code:
`primum_core.folder_operations`.

```json
{ "op": "move_folder", "folder": "scenes/night", "path": "shows/late" }
{ "op": "delete_folder", "folder": "scenes/night" }
```

- **`move_folder`** puts every file under `folder` under `path`, each as deep inside as it
  was, with the same bytes. The files are every file there, whatever they are (a `.wav`, a
  file that does not read): none is looked in. `folder` is told as a disk tells it
  (`Scenes` names `scenes`). Where a file would go through a folder that is already there, but for
  its capitals or how an accent is written, it goes into that one, under the name it has,
  however deep: `path` itself, and every folder inside the one moved (`A/Sub` moved to `B`
  where `B/sub` is ends in `B/sub`). No project is left with `Shows` and `shows`. A folder's own capitals can be changed, and a
  folder can go inside itself. Moved to where it is, nothing changes.
- **`delete_folder`** takes every file under `folder` away, whatever uses them.

| Code | When |
|---|---|
| `operation.unknown_folder` (`folder`) | No file is under that path: nothing, or a file, is there |
| `operation.path_unsafe` (`path`) | `move_folder`: `path` is one no system or no project could hold, as for a file (then `path` is the one given), or a file of the folder would be more than 16 folders down (then it is where that file would go) |
| `operation.path_taken` (`path`) | `move_folder`: a file of the folder would go where something is, as for a file. `path` is where that file would go. Nothing is moved |

What they mean for the rest of the project is not judged, as with every operation: a
`.vars` file moved to another folder changes who sees its names (`variables-and-scopes.md`),
and a file taken away leaves whoever referred to it, or to what it defined, with a problem
`load_workspace` lists (`ref.unknown`).

A character nobody sees is: a control, a formatting mark (zero width, direction), a private
use or unassigned one, a line or paragraph break (Unicode's categories `C*`, `Zl`, `Zp`);
any space but the plain one (`Zs`: no-break, ideographic); what Unicode says is not drawn
though it is a mark or a letter (`Default_Ignorable_Code_Point`: variation selectors, the
combining grapheme joiner, the hangul fillers, the khmer inherent vowels); and the blank
braille pattern. So an emoji that needs a joiner or a variation selector to be drawn
(`❤️`, `👩‍🚀`) is refused in a name. Two names can still look alike with letters that are
drawn (a Latin `a` and a Cyrillic `а`): that is not looked at.

Which characters are unassigned is what the Unicode tables of the Python that runs
`primum-core` say (15.1 in Python 3.13): a character Unicode has given a meaning since is
refused by an older Python and taken by a newer one. The rest of the rule is the same on
any.

What cannot be done with them yet:

- A file that is not JSON, or has no id, cannot be named: it is replaced by giving the
  project again.
- Two files with one id (a file copied by hand on a laptop) are both stuck: neither can
  be moved nor taken away, since the id names neither, and no operation gives a file
  another id. The project is given again without the copy.
- The operations work on the files they are given, hidden ones too. `load_workspace` is
  never given a hidden file by the CLI, which does not read them from a folder, but a
  `.primum` file may carry one (`.trash/old.sec`): it can be moved or taken away by its
  id, and its ids count as used when a file is created, though the project's checks do not
  read it. No operation makes one.

## What refuses an operation

1. **It is not an operation.** Its shape against the schema (`schema.*`, with the `field`),
   a field that belongs to another `op` (`schema.unexpected_field`), the id of what it
   changes or a field its `op` needs missing (`schema.missing_field`), a field both set and cleared (`operation.set_and_cleared`), a
   text with half a character (`operation.invalid_text`), lists and objects more than 64
   deep inside one another (`operation.too_nested`), a number that is none (`NaN`, an
   infinity, an integer too large for any float: `schema.expected_number`). These issues have
   no location: they are about the operation, not about a file. An integer a float holds but
   not exactly (above 2^53) is taken, as reading a file takes it; see the plan.
2. **What it names is not there.** `operation.unknown_variable` or
   `operation.unknown_constant`, with the `id`: no `.vars` file has that variable or that
   constant (a constant's id names no variable, nor the other way round);
   `operation.unknown_board` or `operation.unknown_element` the same for a `.hw` file, and
   `operation.unknown_clip` for the tracks of a `.sec` file (a track that is no object, or
   whose `clips` is no list, holds none to find). `set_sequence` names a file:
   `operation.unknown_file`, or `operation.wrong_file_kind` when it is no `.sec`;
   `set_event`, `set_schedule` and `set_automation` the same, each for its kind. For
   an operation that creates, `operation.unknown_file` when no project file has the id of
   `file`, and `operation.wrong_file_kind` (`path`, `extension`) when the file that has it
   is not of the kind that lists such things (`.vars`, `.hw`, `.sec`). Files are looked in as the JSON they hold, whatever problems they
   have; a `.vars` file that is not a JSON object cannot be looked in, and its problem comes
   with the answer, as does one whose `variables` (or `constants`) is missing or no list. An
   id that two variables have names neither
   (`id.duplicate`): nothing is changed until the project has it once. A project without a
   manifest, or with one that is not a JSON object, takes no `set_project` (its problem).
3. **The object it changes would have a problem of its own that it did not have before**: a
   name too long, a minimum above the maximum, an initial value outside the limits, a step of
   0. The issues are the ones `primum validate` gives about that object, with their place in
   the file: for `set_project` the manifest, for `set_variable` the variable alone.

   A problem of a field the operation gives another value is new, whatever the old value
   had: a text variable with an `initial` that is a number is refused another number.

   A problem it had under another name is not a new one: an issue says whose it is by
   name, so an operation that gives a `name` compares the problems without it. A variable
   whose `initial` is outside its limits can be renamed; what an operation is refused for is
   said with the name it gives.

   No state of a variable hides a problem an operation brings to its values:
   - A field the schema finds fault with does not stop the checks. Each value that is what
     its schema asks is checked and the others are left out: a field the schema does not
     know (as a newer Primum may write), a limit that is a text, an `initial` that is
     missing, `null` or a list, a `name` that is none (the issue then names no one, and
     points at the variable all the same).
   - A problem among its values does not hide another: each check is made whatever the
     others found, so an `initial` of the wrong type does not let limits the wrong way round
     through.
   - With the limits the wrong way round there is no range for `initial` to be in: it is
     judged by the operation that turns them round, which is refused if `initial` then lies
     outside them.
   - Only a `type` that is not one leaves nothing to check, since whether limits, a step or
     an initial value fit depends on it. Such a variable takes any values until it has a
     type, and no operation gives it one yet (block 5.5).

   A test walks every state of a variable, sound or not, against every kind of change, and
   compares the verdict with the checks made one by one.
4. **The file would keep a number JSON does not have** (`NaN`, `1e999` written in it by
   hand): there is nothing to write it back as. The issues say where those numbers are; an
   operation that replaces them is taken.

## What does not refuse it

A project being built has problems: an element with no pin yet, a schedule before the project
has a time zone. So an operation is **not** refused for what it means to the rest of the
project, nor for problems the file already had, nor for the problems of other objects of its
file: a variable is changed, or fixed, while another of its file has a field of the wrong
type, and a fix that lets a file validate is not blamed for what then shows elsewhere in it.
This is what lets a project uploaded with problems be fixed on the board. The project that
comes back may be invalid; `load_workspace` lists its problems, and only building a package
asks for none.

An operation that changes nothing (every field it gives already has that value, or it gives
none) gives back the files it was given, the same objects: whoever keeps revisions of a
project sees no change.

## How a changed file is written

UTF-8, two spaces of indentation, a line end at the end, and the fields of the changed object
in the order of its schema, so a file reads the same whoever edited it; a field its schema
does not know (a misspelling) is kept, after the others, as a problem to show. A whole number
given with a fraction (`90.0`) is written as reading a file takes it, `90`. A file that was
written by hand in another style is written again whole in this one the first time an
operation changes it.

## Not here yet

Taking away a field the schema does not know: `clear` takes only the fields an `op` may
clear, so such a field stays until a new operation, or a hand, removes it. Undoing (operations are pure, so it is keeping the files of before); who may apply one and
on which revision of the project (the board's API, block 5.4b); operations on a whole
folder (each of its files is moved or taken away, one operation each); naming a file that
has no id; a variable or a constant renamed in every file that writes it; moving one to
another `.vars` file or to another place in its list; what a `.vars` file exports and
imports; one option of an element's configuration changed by itself; operations on
sequences and automations (5.6, 5.7).

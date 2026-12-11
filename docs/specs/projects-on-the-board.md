# Projects on the board

A board keeps **projects**, to be read and edited from a phone or a program, apart from the
**packages** it runs (`deployment-package.md`). Storing or editing a project changes nothing
that runs: a package is built from a project, and activated, as steps of their own.
Decision 0038.

## What is kept

- One file per project, `projects/<id>.primum` under the data directory (`/data`): the
  archive `primum_core.archive` writes (`workspace.md`), named by the id of the project's
  manifest. One project per id: given again, under any name, it is the same project.
- The file is written as `core` writes it, whatever packed the upload, so the same project
  is the same bytes. The hash of those bytes is the project's **revision**
  (`sha256:` and 64 hex digits): it changes with every change, and with nothing else.
- Every change writes the file whole, beside the old one, and renames it into place: a
  power cut leaves the project before or the project after. What it left half written
  (`*.tmp`) is dropped when the service starts.
- A project is kept **with its problems**: a project being built has them, and is fixed on
  the board (decision 0037). Whoever reads it is told them all, warnings included, as
  `primum validate` would, checked against every board profile and driver this version
  ships and the time zones this board knows. `valid` says whether none is an error.
- A file in `projects/` that no longer reads, or holds another project than its name says,
  is left out of the list (and logged); asked for by its id it is `project.unreadable`. It
  is replaced like any other project (below).
- A project is written with the limits it is read with: an operation that would take it
  past 8 MiB is refused (`project.operation_refused`, with `archive.too_large`), so what
  is kept always reads back.
- A project is checked **before** it is written, so one that cannot be checked is never
  kept. The list of projects checks none: it reads each one's name, and a file that breaks
  the reading of it is left out and logged, never the whole list.
- Beside each file, `<id>.changed` says when the project became the one it is (ISO 8601,
  UTC), if the board knew the time: the file cannot, being the same bytes whenever it was
  given. A note of another revision (the power went between the two) says nothing. The
  note is no part of the project: if it cannot be written the change is made all the
  same, it is logged, and the project has no date.
- There is no deleting a project yet.

## What is taken

The body of an upload is a `.primum` file, at most 8 MiB (`project.too_large`, refused
while it arrives: reading a zip costs by its list of entries, so the size is the bound).
Its files may be 8 MiB together once unpacked, less than the format's 64 MB
(`archive.too_large`, `max_mb` 8): the board holds a project in memory to check it, and a
zip of zeros is a thousand times smaller than what it unpacks to. No more than that is
ever unpacked. It is refused (`project.archive_refused`, with the issues) when it is no
archive `core` reads (`archive.*`), has no `project.json` (`project.manifest_missing`), or its manifest
does not say which project it is (not JSON, no `id`).

A zip made by hand is taken when it is clear what it holds: `__MACOSX/` and `.DS_Store`
are left out, and if all the rest is under one folder with a `project.json` in it, that
folder is the project. `core` does this for every reader of a `.primum`.

## Two devices and one project

Nothing is locked. Every change says the revision it was made on:

- An **operation** carries the `revision` its author saw. If the project is no longer that
  one it is refused with `project.revision_stale` and the revision there is now; nothing is
  merged. The device reads the project again and asks again if it still wants to.
- An **upload** of a project the board already keeps is refused with `project.exists`
  (`id`, `revision`) unless it says `replace=<revision>`, the one it replaces. So what was
  edited on the board is never lost to a file from a laptop without someone seeing it.
- Changes are made one at a time, by the store itself, whatever becomes of the request
  that asked: of several asked at once on the same revision, one is made and the others
  are told it is stale. A stale one is told so before the project is checked.
- An operation that changes nothing writes nothing, and the revision stays.

## API

All behind pairing (`pairing.md`). Errors are `{code, params}`; a refusal of `core` adds
`issues`, each `{code, params, severity, path, pointer, fileId}` (the last three `null`
when the issue is of what was asked, not of a file).

| Request | Does | Refused with |
|---|---|---|
| `GET /api/projects` | `{projects: [{id, name, revision, changedAt}]}`, by name. `changedAt` is `null` when the board did not know the time. `name` is `null` when the manifest has none that reads | |
| `PUT /api/projects[?replace=<revision>]`, the body the `.primum` | Keeps the project and answers it, as `GET` of it would | `project.too_large` (413); `project.archive_refused` (422, with `issues`); `project.exists` (409: `id`, `revision`); `project.unwritable` (500) |
| `GET /api/projects/{id}` | `{id, name, revision, changedAt, valid, files: [{path, bytes, text}], problems: [issue], names: [{sequence, names: [{name, kind, type}]}], seen: [{folder, names: [{name, kind, type}]}]}`. `names` are, for each sequence by its id, the names an argument of it may take its value from (`variables-and-scopes.md`): `kind` is `parameter`, `constant` or `variable`. `seen` are the constants and variables a file of each folder sees, which an automation names: the project's own folder (`""`) and each folder a `.vars` file gives names to; a folder not listed sees what the nearest one above it does. `bytes` is the file's size; `text` is `null` for a file that is not UTF-8 or is over 512 KiB (no file a screen edits is; its archive has it) | `project.unknown` (404: `id`); `project.unreadable` (500) |
| `GET /api/projects/{id}/archive` | The `.primum` file, as kept (`application/zip`) | the same |
| `GET /api/hardware` | `{boards: [board profile], drivers: [driver manifest]}`: what this version knows and checks its projects against, each as its file is (`board-profiles.md`, `drivers.md`), boards by model and drivers by element type. Read when the service starts | |
| `POST /api/projects/{id}/operations` with `{"revision": "sha256:…", "operation": {…}}` | Applies the operation (`operations.md`) and answers the project after it | `project.revision_stale` (409: `revision`); `project.operation_refused` (422, with `issues`); `project.unknown`; `project.unreadable`; `project.unwritable` |
| `GET /api/projects/{id}/sequences/{sequence}/preview` | What the sequence does started on its own, worked out and moving nothing (`preview.md`): `{sequence, revision, durationMs, holds, elements, variables}` | `project.preview_refused` (422, with `issues`: the errors of the project, or why the sequence has none); `project.unknown`; `project.unreadable` |
| `POST /api/projects/{id}/package` with `{"revision": "sha256:…"}` | Builds the package of the project as the caller saw it (`core`'s compiler, the document `primum build` writes) and stores it as `PUT /api/package` would: checked against this board and kept as the staged one, with the revision it was built from. Nothing that runs changes: activating it is `POST /api/package/activate`. Answers as `GET /api/package` (`deployment-package.md`) | `project.revision_stale` (409: `revision`); `project.build_refused` (422, with `issues`: the errors of the project, without its warnings, or why no package is made of it, `package.no_board`, `package.several_boards`); `package.fixed` (409), said before anything is built; what storing a package refuses (`package.board_unsupported` for a project of another board…); `project.unknown`; `project.unreadable` |

Reading, checking and writing a project, and building its package, are off the event loop. Its answer is written on
the loop, and is bounded by the limits above: for the largest project taken (8 MiB of
files under 512 KiB), 80 ms and 40 MB on a laptop; not measured on a Pi. An answer never says where the board keeps its files.

The body of an operation, as every JSON body of the API, is cut at 64 KiB
(`request.too_large`, 413: `max_bytes`): FastAPI reads and parses a body on the event loop
before the route sees it, so its size is what keeps panic from waiting. A body it cannot
parse at all (nested thousands deep) is `request.invalid` (422).

The state (`events.md`) carries `projects`, a number that changes with every change to the
projects: a second device learns from it that it must read them again.

A time zone the board does not know is taken by `set_project` and comes back as a problem
of the project (`project.time_zone_unknown`): the project is then not `valid`.

## In the web UI

The Projects tab (decision 0040) lists the projects, takes a `.primum` file and opens a
project. It reads the list, and the project that is open, when it connects and whenever
the state's `projects` changes. A file of a project the board keeps is sent first without
`replace`; on `project.exists` the person is asked, and the second request names the
revision the board said. A form sends one operation with only what it changes, on the
revision it saw; on `project.revision_stale` it reads the project again and says the
change was not made. A file over 8 MiB is not sent.

The project's page says, with what the project says of itself, how it stands **on the
board** (decision 0053), from `GET /api/package`: the board runs this project as it is
(the package that runs is of this project and was built from the revision shown), as it
was before the last changes (another revision, or a package given from outside, which
says none), another project, or nothing. Two steps put it to work. *Prepare* asks for
`POST …/package` on the revision shown; it is not offered for a project with errors, nor
when the board runs the project as it is. Once the staged package is this project at this
revision, the page says what activating does (everything stops, every output goes to its
safe state, the project starts from the beginning) beside the button that asks for it,
`POST /api/package/activate` with the hash of that package. Not in panic, nor out of
reach. Prepared again with changes that leave the package the same (a file moved), the
board answers the package that runs with the new revision, and there is nothing to
activate. On `project.revision_stale` the project is read again. Going back to the
package before is in Settings, as before.

Above the parts of a project's page, a **folder** is chosen (decision 0055): the folders
of the project as a tree, the project's own first. Variables, Sequences and Automations
show what is in the folder chosen, and make what is new there; Summary and Hardware are of
the whole project. Each folder of the tree has what is done with it: a new folder inside
it, renamed or moved (its name, typed, and the folder it goes inside, chosen among the
ones there are that are not inside it), deleted (asked for twice). The name of a folder is
one name, made from what is typed as the name of a file is: a bar in it is a space, and
it does not end in a dot. A folder, new or renamed or moved, that differs from another there is only in its capitals,
or in how an accent is written, is that one: the board tells no two such paths apart. The
capitals of a folder's own name can be changed. A folder is not moved where one of its
files would land on a file that stays (two folders that each have a `variables.vars`,
say): the form says which, and asks nothing of the board, which would refuse that file
only once the ones before it were moved. A whole folder is one
operation for each of its files, each on the revision the one before left: the first that
is refused stops the rest and leaves the ones before it made. A project has no folders of
its own (`operations.md`): a new one is kept by the page, not the board, until something
is made in it. The folder chosen is not in the address: it starts as the project's own.
Both are kept for the tab, by project, so a page read again has them; another tab, or
another device, has neither. A folder as deep as a file can be (16 folders down) offers
no folder inside it. One that is moved takes the choice along, and the new
folders inside it; one that is gone leaves the nearest above it chosen; a new one that is
forgotten takes the new ones inside it along, and so does one that is deleted. The
folders above a new one are folders to choose even with no file left in them. What is
being typed for something new is of the folder it is typed in: another folder chosen
starts clean, whatever the part.

A sequence, an event, a schedule and an automation each have, in their form, what moves
them to another folder (`move_file`, the name of the file kept). One moved out of the
folder chosen takes the choice to where it went, so it stays in sight and its form says
it was moved. A variable, a constant, a
board and an element are not moved: there is no operation for it. The files no part shows
(not a project file, an id that cannot be read, an id two files have) are listed in
Summary, each with why nothing is done with it there. There is no part that lists the
files, and none is renamed: a file made here is named from the name a person gave.

A project is shown in five parts (decisions 0045, 0050 and 0052), each with its address:
Summary (`#/projects/<id>`), Variables (`…/variables`), Hardware (`…/hardware`),
Sequences (`…/sequences`) and Automations (`…/automations`). A word after the project that
is no part shows the first. All five are in the page and four are out of sight, so what is typed in
one stays while another is looked at. What Hardware and Sequences offer comes from
`GET /api/hardware`, asked for once when one of them is first shown, and again when the
board is back if it did not answer.

Hardware (decision 0047) is a section for each `.hw` file, of whatever folder: its boards,
then its elements, each list ending with the form that makes a new one in that file. A
project with no `.hw` file offers to make one (`hardware.hw`, in its own folder). A board has a name and
a model, chosen among the profiles the board has. An element has a name, a type, a board
(any of the project), a pin and the options of its driver:

- The types offered are `digital_output`, `digital_input` and `pwm_output`, each if the
  board has its driver.
- The pins are the GPIOs of the profile of the element's board, by GPIO, each with its
  pin of the header; for `pwm_output`, only the ones with a PWM channel. A pin another
  element of that board has, one the profile lists as reserved and one that is a signal
  of a bus say so in the list and, once chosen, under it; any can be chosen. For
  `pwm_output`, so does a pin whose PWM channel another `pwm_output` of that board has
  through another pin (`pwmChannels`: GPIO 12 and 18 on a Raspberry Pi). A board whose
  model has no profile takes the GPIO as a number.
- The options are the `config` of the type's manifest, one field each: a list for
  `choices` or a boolean, a field otherwise, with its limits (the manifest's, narrowed by
  the profile's `limits`) and its default. An option left empty is not sent. One with no
  default that is not optional says so under its field while it is not given. A new
  element is not sent without it, nor is a change that takes it away or gives the element
  another type; an element whose file already lacks it is changed all the same.
- A value the file wrote by hand is shown and kept as it is: one no list offers is in the
  list, said as such; a number written as text stays in its field, with a note, and is
  sent again as it was until another is written.
- `activeLow` is a switch, not shown for `pwm_output`.

A form sends one operation with only what differs. The options go whole (`config`), with
any the element had that the manifest does not list while the type stays, in the order
the file had them and new ones after, so options that did not change are not sent; none
left is `clear: ["config"]`. A type that is another starts the options again, and `pwm_output`
goes with `clear: ["activeLow"]` if the element had it. The web UI checks no pin and no
limit: the project says the problem after. An element of another type (`i2c_device`), or
any while the board has not answered `GET /api/hardware`, has only its name, its board and
its button; then nothing new is made either. Deleting is asked for twice: a board lists
the elements wired to it, an element the files that hold its id.

Variables (decision 0046) shows the `.vars` file of the folder chosen: its variables, then
its constants, each list ending with the form that makes a new one in that file (name,
type and value; the id made by the browser). In a folder with no `.vars` file the lists
are empty, and the first thing made there makes the file first (`create_file`,
`variables.vars`), as a change of its own; if that is refused, nothing else is sent. Two
`.vars` files in one folder are a section each, called by its path; a file whose id cannot
be read takes nothing new. Under them, the variables and the constants of other folders
that the folder sees are listed (`variables-and-scopes.md`): every one of the folders
above, the nearest first, and the ones the folder or a folder above imports, while `seen`
has their name for the folder. None hides another: two of one name in sight are a problem
of the project, and both are listed. They are not changed there, and pressing one chooses
its folder. A variable's
form has its name and type with the rest and sends one `set_variable` with only what
differs; a constant's sends one `set_constant`. A type that is another starts from an
empty value unless both are numbers, is sent with that value, and, when it is no number,
with the `clear` of the limits and the step the variable had: the form says so first. A
form with no name, or no number where one is needed, sends nothing. Before a rename, and
before a deletion (asked for twice), the form lists the other files of the project that
hold the name as a whole word in a text that is a value of their JSON (not in the name of
a field): a warning of who may be left with a problem, not what the board will say. A
constant or a variable whose value is none of its type is shown with the empty value of
its type and says that saving gives it that one.

Sequences (decision 0050) lists the sequences of the folder chosen, the list ending with
the form that makes a new one there (its name; `create_file`), each a link to its page,
where it is also moved to another folder and deleted (asked for twice, with the files that
seem to use it). The page of a sequence is shown whatever folder is chosen, at
`#/projects/<id>/sequences/<its id>`. The sequence that is open stays open, with what is
being typed in it, while another part is looked at, and the link to Sequences leads back
to it; only an address in Sequences names another, or none (the list). The page shows its preview (`preview.md`), a form for
what it says of itself (one `set_sequence` with only what differs; a field emptied is a
`clear`) and its clips by track, each track with the number and the colour of its place.
A clip's form has when it starts and how long it lasts, written in seconds and sent in
whole milliseconds, its action, from the manifest of the element's type, and each
parameter of the action: a value written, or one of the `names` the project's answer
gives for the sequence, sent as `valueOf`. It sends one `set_clip` with only what
differs, its `arguments` whole and in the order the file had them, or `clear:
["arguments"]` when none is left; an action that is another starts the arguments again, and the clip's own action chosen
again brings back the ones it has.
A change that would take away an argument its action needs is not sent; one the file
already lacked keeps nothing else from changing. The last form makes a clip
(`create_clip`, the id made by the browser) on an element of the project whose type has
actions; its track is made with it. A name the clip takes that is not among the ones
given, and an action its type does not have, are shown as they are. A clip of an element
whose type has no manifest here, of an element parameter, or any while the board has not
answered `GET /api/hardware`, has only its times and its button. Deleting a clip is asked
for twice. The blocks and the parameters of a sequence are shown and not changed. The web
UI checks no overlap, no type and no limit: the project says the problem next to the clip.

Automations (decision 0052) is one part with three lists: the automations of the folder
chosen, its events and its schedules, each a file of its own shown as a form that opens in its
place, and each list ending with the form that makes a new one. A file whose id cannot be
read is not listed: Summary lists it with the other files. An automation is offered the
events, the schedules and the sequences of every folder. The problems the project has in a file are
shown in its form, and counted in its row.

- An **event** has its name and where it comes from: an element, the phone or a request
  to the board. One of an element chooses it among the elements whose type has triggers
  (all of them while the board has not answered `GET /api/hardware`) and whether it
  happens when the element turns on or off. It sends one `set_event` with only what
  differs; with another source, the `element` and the `trigger` it had go in its `clear`.
- A **schedule** has its name, its times (days of the week and an hour) and its windows
  (days, from an hour to another). Each list is held whole by the form and sent whole when
  anything in it differs (`set_schedule`), or cleared when none is left; nothing is sent
  while a time or a window lacks a day or an hour. With schedules and no time zone in the
  manifest, the list says so and links to Summary.
- An **automation** has its name, whether it is in use (`enabled`), what starts it (any
  of the events and schedules chosen, `when`), the schedules that must be open (`during`),
  its condition (`if`) and its steps (`do`), each with buttons to move it up or down and
  to remove it. The condition is a text: the names the board gives for the folder of the
  file (`seen`) are under it, each a button that writes it, and the screen reads nothing
  of it; what the board could not read, or a name it does not know, shows under the field
  as a problem of the project, or of the change when it is refused. A step starts or stops
  a sequence of the project, sets a variable the automation sees to a value of the
  variable's type, or adds to one that is a number (1 when the amount is left empty). It
  sends one `set_automation` with only what differs, each list whole; `during` and `if`
  left empty go in its `clear`. Nothing is sent while nothing starts it or a step lacks
  its sequence, its variable or its value.
- A **new** event or schedule asks for its name, and is made in the folder chosen as the
  least there is (`create_file`: an event of the phone, a schedule with no times). A new
  automation is the whole form, and is made there by one `create_file` with its
  `when` and `do`, and `enabled`, `during` and `if` when it says them.
- A name is any text. The file of a new sequence, event, schedule or automation is named
  from it: a space where the name has what no file name holds on some system or a person
  would not see (`/ \ : * ? " < > |`, controls, other spaces), no dots or spaces first, no
  name that is a device to Windows, no more than a name holds, and the kind when nothing
  is left. `name`, in the file, is the text as written, and the file goes in the folder
  chosen. A file with no name of its own is named after its kind (`variables.vars`,
  `hardware.hw`).
- What a file names that the project does not have (an element, an event, a schedule, a
  sequence, a variable) is shown as it is and stays unless it is taken away.
- Deleting one deletes its file (`delete_file`), asked for twice, with the files that
  seem to use it.

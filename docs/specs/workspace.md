# Workspace

A project is a folder of files (decision 0004). This spec says what the folder holds, how
`core` reads it and what it checks. Formats: `schemas/`. Code: `primum_core.workspace`.

## The folder

- `project.json` at the root: the manifest (name, description, and `timeZone`, the time
  zone its schedules are in: needed when it has any, `events.md`).
- Any number of project files, in any folders, each read by its extension (without regard to
  case: `SHOW.SEC` is a sequence):

| Extension | Kind | Holds |
|---|---|---|
| `.hw` | `hardware` | Boards (`model` names a board profile) and the elements wired to them, each with the options of its driver (`config`) |
| `.vars` | `variables` | Constants and variables of its folder; names exported and imported |
| `.sec` | `sequence` | Tracks of clips per element, each clip an action of the element's driver with its `arguments`, each a `value` or a `valueOf` (a name, decision 0024); blocks that include other sequences; parameters (a component); `priority` and `exclusiveGroup` (decision 0006); `whenDone` (`end` or `hold`, decision 0017); `whenStartedAgain` (`restart` or `ignore`, decision 0023) |
| `.evt` | `event` | Something from outside: an input element, a button of the phone UI, the local API |
| `.sched` | `schedule` | Times of day and windows of time: both start automations (a window also when the engine starts inside it, decision 0023), and windows are conditions too (`events.md`) |
| `.auto` | `automation` | When events or schedules fire, during the windows it names, if a condition holds, do actions |

- Any other file is not part of the project: it is ignored with a warning
  (`file.not_in_format`). Hidden files and folders (`.git`) and links are not read at all, and neither is a
  deployment package (`*.package.json`), which `primum build` may write there.

Every file has `id` (a UUID that never changes), `kind` and `schemaVersion`. So has everything
defined inside a file that others refer to: boards, elements, constants, variables, parameters,
clips and blocks. Times are integer milliseconds; pins are GPIO numbers (BCM).

## References

Files and the things in them refer to each other **by id, never by path**: a file can be
renamed or moved to another folder without breaking anything. Each reference must name
something of the right kind:

| Field | Refers to |
|---|---|
| `.hw` `elements[].board` | a board, of this or another `.hw` file (one file per board is fine) |
| `.vars` `imports[].from` | a `.vars` file |
| `.sec` `tracks[].element` | an element, or a parameter of type `element` of this same sequence |
| `.sec` `blocks[].sequence` | a sequence |
| `.sec` `blocks[].arguments[].parameter` | a parameter of the included sequence |
| `.sec` `blocks[].arguments[].element` | an element, or a parameter of type `element` of this sequence |
| `.evt` `element` | an input element (`digital_input`, `i2c_device`), never an output |
| `.auto` `when[]` | an event or a schedule |
| `.auto` `during[]` | a schedule |
| `.auto` `do[].sequence` | a sequence |

Names of constants and variables are not ids: they follow the scopes of decision 0005
(`variables-and-scopes.md`), which also says how a block's arguments fit the parameters they
name.

## Fields that depend on the case

| Object | Case | Needs | Must not have |
|---|---|---|---|
| Element | `digital_output`, `digital_input` | `pin` | `bus`, `address` |
| Element | `pwm_output` | `pin` | `bus`, `address`, `activeLow: true` (its driver writes the duty as it is: wired active low it would rest fully on) |
| Element | `i2c_device` | `bus`, `address` | `pin`, `activeLow: true` |
| Event | `source: element` | `element`, `trigger` | |
| Event | `source: ui` or `api` | | `element`, `trigger` |
| Action | `start_sequence`, `stop_sequence` | `sequence` | `variable`, `value` |
| Action | `set_variable` | `variable`, `value` | `sequence` |
| Action | `increment_variable` | `variable` (`value`: the amount, 1 if absent) | `sequence` |

## Reading a project

`load_workspace(files, profiles, drivers)` takes every file as path (relative to the folder) →
bytes, the board profiles by model and the driver manifests by element type (`core` reads no
files: the caller loads them), and returns the `Workspace` (manifest and files, by path) or the
issues that prevent it. Checks come in stages, so each problem is reported once, where it is:

1. each file on its own: UTF-8, JSON, lists and objects no more than 64 deep inside one
   another (`file.too_nested`: the formats need under twenty, and what reads a document
   goes down a level at a time), no half characters (`file.invalid_text`: a surrogate
   escape without its pair, which JSON allows and nothing can write back), its schema
   (`file.*`, `schema.*`), then the fields that
   depend on the case (`schema.missing_field`, `schema.unexpected_field`) and the configuration
   of each element against its driver (`config.*`, `drivers.md`);
2. once every file reads, the project as a whole: unique ids (`id.duplicate`) and references
   (`ref.unknown`, `ref.wrong_kind`), which need every file: a file that does not read would
   make references to what it defines look wrong; then the names and their scopes, the
   components (`variables-and-scopes.md`), the action of each clip against the driver of its
   element (`action.*`, `drivers.md`), the clips and sequences that overlap (below) and the
   resources of each board (`board-profiles.md`).

Without `project.json` the folder is not a project (`project.manifest_missing`). Warnings do
not make a project invalid; errors do.

## Sequences in time

Each clip of a track runs from `atMs` for `durationMs`, in the time of its sequence; a block
runs the included sequence from its `atMs`, its parameters bound to the block's arguments. For
the checks, a sequence is **flattened**: its own clips plus the clips of what it includes, at
their offsets, each sequence flattened once (`primum_core.timeline`).

What a clip does (decisions 0016 and 0017):

- **A command is in force while it lasts.** A clip with a length, for its length. A clip of
  `durationMs: 0` is an **instant command**: the element takes the state the action ends in (a
  `fade`, its `to`) and keeps it until the next instant command of that element in its own
  sequence, the one it is written in, or until that sequence ends. Included as a block, that
  is the end of the block: a sequence does the same included as started on its own.
- **Who commands an element**: of the commands in force on it, those of the highest
  `priority` count, and among them the one that **started last** wins, within a sequence as
  between sequences. Two that started in one instant: a clip with a length wins over an
  instant command, then the sequence started last. With nothing in force, the element is in
  its driver's safe state. So:
  - a clip plays over an instant command that started before it and gives the element back
    to it when it ends: `on` at 0 s and `set(30)` from 5 to 6 s is on, dimmed for a second,
    on again;
  - an instant command inside a clip cuts it;
  - to leave an element somewhere else after a clip, an instant command goes where the clip
    ends (a `fade` to 0, then an instant `off`). Without it, a `fade` to 0 in the middle of a
    sequence gives the element back to a standing `on`; `core` does not warn about it yet.
- **A sequence ends when its last clip ends**, an instant clip ending where it starts (a
  block that includes a sequence without clips adds none, so it does not make it longer), unless
  it **holds** (`whenDone: "hold"`): then it stays as it is in its last instant until it is
  stopped (an automation's `stop_sequence`, another sequence of its exclusive group starting,
  stop or panic). Every command in force just before its end stays in force: its instant
  commands, and the clips that end with it, each in the state its action ends in. A clip that
  ended earlier is not kept. `whenDone` is ignored when the sequence is included in another:
  a block ends with the last clip of what it includes. Including a sequence that holds is a
  warning at the block, `block.hold_ignored` (`sequence`: the included one, `including`),
  since what it was meant to keep is given back. Not when the block ends with a sequence
  that holds, at any depth: that one keeps it all the same.

`primum_core.commands` runs these rules, for tests today and for the engine to agree with
(phase 4): `timelines_of(workspace)` prepares the sequences of a valid project, and
`command_at(element, at_ms, running, timelines)` gives the command in force on an element at
an instant, or nothing (its safe state). `running` are the sequences started and not stopped,
each with when it started, in the order they were started; the caller keeps that list, with
`primum_core.runs` (`engine-semantics.md`), so exclusive groups and stopping are not this
function's. A command says its clip, the sequence
it is from, since when, and whether it is `settled`: the action is over and the element stays
where it ends (an instant command, or a clip held by a sequence that holds). A `Timeline` is a
priority and, per element, its `Span`s: a clip, when its command starts and until when it is
in force in the time of its sequence (`None`: what a sequence that holds keeps). A running
sequence that is not of the project is the caller's mistake: `ValueError`. `command_at` walks
the commands of the element on each call: it is the oracle the engine is tested against, not
what the engine asks on every tick.

The checks (`primum_core.overlaps`):

- **Within a sequence**, two clips with a length of one element whose times overlap are an
  error, `track.clips_overlap` (`element`, `atMs`: where the later one starts), and so are
  two instant commands of one element in the same millisecond. An instant command and a clip
  with a length never overlap: the one that started last commands. It points at the later
  clip, or at the block if the clip comes through one. Two clips that come through the same
  block on the same element of the included sequence are not compared: their overlap belongs
  to it, and is reported there once. Two that only meet because the block bound a parameter to
  an element the component also uses directly are new, and are reported at the block, once per
  element (a component of twenty clips included twice is one problem, not twenty). Clips that
  only touch (one ends where the next starts) do not overlap. A clip on an element the project
  does not define is only `ref.unknown`.
- **An instant command that is the last thing of its own sequence** is never seen: its
  sequence ends there, started on its own or included in the middle of another. A warning,
  `clip.instant_at_end` (`sequence`: the one it is written in, `element`, `action`), at the
  clip. When the element is a component's parameter the clip is reported at the block that
  gives it its element, as `block.instant_at_end`, with the same params and a hint of its
  own: there, holding is no way out, since a sequence holds only when started on its own.
  Not reported: what some sequence
  that holds keeps in its last instant, its own clips or those of what it includes (a
  sequence that is only an instant `on`, placed at the end of a show that holds, is seen
  there; it is then not reported for where it is not); one that leaves its element where its driver's safe state does, after something
  else (an instant `on`, and an instant `off` or `set` to 0 to end with: the element goes
  there anyway),
  though a sequence that is only that, and so lasts no time, is reported; one that another
  element's later clip keeps alive; and two of one element in that instant (they overlap:
  that error is enough). Where an action leaves its element is what its driver declares
  (`endState`, [drivers](drivers.md)), not its name.
- **A clip that moves its element to rest and gives it back to an earlier instant command**
  (a `fade` to 0 under a standing `on`): a warning, `clip.returns_to_instant`
  ([drivers](drivers.md)).
- **Between sequences**, the engine arbitrates (decision 0006, phase 4): by `priority` (a higher
  one layers over a lower one while it runs; within one priority the latest command wins) and
  by `exclusiveGroup` (starting one sequence of a group stops the others). What can be said
  without the engine is a warning: two sequences that **automations start**, on the **same
  priority**, **not in one exclusive group**, that touch the **same element**, may run at the
  same time: `sequence.may_overlap` (`sequence`, `other`, `element`), once per pair, at the
  second sequence by path. If one of the shared elements has an **exclusive** driver (one
  sequence owns it while it runs: `conflictPolicy` in `drivers.md`), it is an error instead,
  `sequence.exclusive_element_shared`, with the same params and that element named. Sequences
  nothing starts are not compared (those the phone UI or
  the API will start, phase 5, are not known here); a parameter bound to nothing (a component's
  own, or one of a component included without that argument) counts as no element, and so does
  an element the project does not define. An `exclusiveGroup` is one name for the whole
  project, outside the folder scopes of names (`variables-and-scopes.md`): two sequences in any
  folders with the same group are in the same group. The `priority`, `exclusiveGroup` and `whenDone` of an
  included sequence play no part when it runs inside another: the including sequence's apply to
  everything it flattens. They matter when the included sequence is started on its own.

## From the command line

    uv run primum validate <folder> [--lang en|es] [--json] [--strict]

It writes each issue with its place, message and hint (English by default, Spanish with
`--lang es`), or JSON with codes, params, places and the text in the chosen language. Scripts
and AI assistants should rely on the codes and params, not on the text. Exit status: 0 valid,
1 problems (warnings count with `--strict`), 2 the command could not run (on stderr).

## The `.primum` file

A whole project is saved or shared as one `.primum` file: a zip of the folder, with
`project.json` at its root. Internal files are never shared on their own.

`core` writes and reads it in memory (`primum_core.archive`, decision 0037):

- **Written without the day or the machine in it**: files in order of path, compressed, with
  no date of their own (1980-01-01, the first a zip holds) and as plain files. The same
  project gives the same bytes wherever the same zlib compresses it; another build of zlib
  may pack it otherwise, so two archives are compared by the files in them, not byte by byte.
- **Read with care**, since the file may come from anywhere. At most 2000 files
  (`archive.too_many_files`) and 64 MB unpacked, whatever the sizes it declares
  (`archive.too_large`). Bytes that are no zip, or a damaged one, are `archive.unreadable`.
  A path that would leave the folder (`..`, `/…`, `C:`), a link, an encrypted entry, or a
  name that not every system can hold (`\ : * ? " < > |`, a control character, half a
  character, a space or a dot at the end, more than 255 bytes in UTF-8, a file more than 16
  folders down (as written in the zip, so a zip made by hand of the folder has 15), a device of Windows
  such as `CON`, `nul.vars`, `COM0.sec`, `LPT¹` or `CONIN$`) is `archive.unsafe_path`. Two
  entries that would land in one place on some disk are `archive.duplicate_path`: the same
  path twice, two that differ only in capitals (letter by letter, as disks compare them:
  `Straße` and `Strasse` are two) or in how an accent is written (composed or not), a file
  where another entry needs a folder. Any of these refuses the whole file.
- The limit of files is counted once the zip library has read the zip's whole list of
  entries, so an archive of many empty entries costs time and memory before it is refused
  (on a Pi 4, 3.4 s and 120 MB for 200,000): whoever takes archives from outside caps their
  size first.
- Reading never raises on bytes it is given: whatever is wrong with the zip is one of the
  issues above.
- **Never written if it could not be read back**: a project whose paths or sizes reading
  would refuse (`Lights.vars` beside `lights.vars`, which a Linux folder holds; `CON.vars`;
  more than the limits) is not written, and every issue comes back at once, each path that
  needs renaming among them.
- A reader with less room than the format allows gives its own limit of bytes
  (`read_archive(content, max_bytes)`), and is told `archive.too_large` with it, and writes
  with the same one (`write_archive(files, max_bytes)`): the board
  takes 8 MiB (`projects-on-the-board.md`).
- **A zip made by hand is read as the project it holds**, when that is clear: `__MACOSX/`
  and `.DS_Store`, which macOS adds, are left out, and if everything else is under one
  folder that has a `project.json`, that folder is the project. Otherwise it is read as it
  is, and whoever loads it reports the manifest that is missing.
- Folders listed in the zip are skipped: a project is its files. What the files say, and
  whether `project.json` is there, is for the project's loader.

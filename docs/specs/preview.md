# Preview: what a sequence does, worked out

A preview says what a sequence does to its elements over time when it is started on its
own, without moving anything. `core` works it out (`primum_core.preview.preview_sequence`)
from a project that passed every check; the board gives it for a project it keeps
(decision 0049). It is what the sequence editor draws and plays.

## What it is

The sequence is read as the compiler reads it (`deployment-package.md`): its blocks
flattened, its clips made commands by the rule of who commands an element (`workspace.md`,
decision 0017), constants and the parameters of components put in place. For each element
it commands, the preview gives its **level**, the number from 0 to 100 a driver gives each
state (`drivers.md`), from the start of the sequence to its end, in **segments**: pieces
of time in which the level is flat or goes in a straight line.

| Field | |
|---|---|
| `sequence` | Its id |
| `durationMs` | When its last clip ends |
| `holds` | Whether it then stays as it is until it is stopped (`whenDone: "hold"`) |
| `elements` | One for each element it commands: `element`, its id; `restLevel`, the level of its safe state; `segments` |
| `variables` | The variables its arguments read, by name: `id`, `name` and `value`, the one the preview took |

A segment:

| Field | |
|---|---|
| `startMs`, `endMs` | When it starts and ends, in the time of the sequence. `endMs` is `null` for the last segment of a sequence that holds: it has no end |
| `startLevel`, `endLevel` | The level at each. Equal: flat. Not equal: at a time `t` into a segment of length `d`, the level is `startLevel + (endLevel - startLevel) × t / d` |
| `clip` | The id of the clip that commands the element then, as written in its `.sec` file, of an included sequence too. `null` while nothing commands it: it is in its safe state |

## Rules

- **The segments of an element have no gap and do not overlap**: the first starts at 0 and
  each starts where the one before ends, up to `durationMs`. A sequence that holds has one
  more, from `durationMs`, with no end. One that does not hold ends at `durationMs`: its
  elements go back to what was under it, which a preview of the sequence alone does not
  know and a screen shows as the safe state.
- **A new segment starts where anything changes**: a command starts, stops being in force,
  or its action is over. Two that follow each other may have the same clip (a fade and
  the time it stays where it ended).
- **The level may jump between two segments.** Inside one it never does.
- **A fade** (an action whose driver gives it a `startState`, on a clip with a length)
  goes from its start to its end over the length of the clip (`engine-semantics.md`).
  Without a `from` it starts from the level the element has when the fade first commands
  it: where the segment before ends, or the safe state. Its time counts from when its clip
  starts, so one that is handed the element late joins where it would be by then. A
  component included twice fades twice, each from its own start: its clips come again
  with the same ids, and each time is told apart by when it starts.
- **A variable an argument reads has its initial value**, and `variables` says which were
  read. A persistent variable or a setting may have another value on a board that runs.
- **It is the sequence alone.** No other sequence runs, so its priority and its exclusive
  group change nothing; nobody holds an output by hand; no limit of a board stops it.
- **A component has no preview** (`preview.of_component`, `sequence`: its name): it is
  never started on its own, and its parameters have no values. It is seen in the preview
  of a sequence that includes it.
- The number of segments depends on the number of clips, never on how long the sequence
  is: times have no maximum in the format.
- An element with no clip in the sequence, own or included, is not in the preview.

The preview agrees with the engine: a test starts every sequence of the test show, and two
that include a component twice, alone on
a simulated board and asks, inside every segment, that the output is where the preview says
(`packages/runtime/tests/test_preview_agrees.py`).

## From the board

`GET /api/projects/{id}/sequences/{sequence}/preview` answers the preview of a sequence of
a project the board keeps, as above, with `revision`: the revision of the project it was
worked out from. Nothing that runs changes, and the project does not either.

| Refusal | When |
|---|---|
| `project.preview_refused` (422, with `issues`) | The project has errors: `issues` are its errors, without its warnings. Or the sequence has no preview: `preview.unknown_sequence` (`id`), `preview.of_component` |
| `project.unknown` (404), `project.unreadable` (500) | As reading the project |

## On the screen

The page of a sequence (decision 0050) asks for its preview when it opens and after every
change of the project, by its revision; an answer of another revision than the project
shown is dropped. It draws a line for each element, time across and level up, from the
segments as they come: two points for each segment with an end. Its cursor plays at the
speed of the clock from where it is, stops at `durationMs`, starts over from there, and
is dragged; next to each element is its level at the cursor, by the rule of a segment
above. At the very end of a sequence that does not hold, that level is `restLevel`: the
line ends where the last clip left it, and the element is back at rest. `holds` and `variables` are said in words under the drawing.

A project that is not `valid` is not asked for a preview: the page says why and links to
the project's problems. A sequence with parameters is not asked for one either: the page
says a component has none. Any other refusal shows its issues.

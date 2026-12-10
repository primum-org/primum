# Variables and scopes

Constants and variables (`.vars` files), where their names are visible (decision 0005), and
components: sequences with parameters. Code: `primum_core.scopes`, `primum_core.components`
and the value checks of `primum_core.variants`. Formats: `schemas/variables.schema.json`,
`schemas/sequence.schema.json`.

## Constants and variables

A `.vars` file holds constants and variables for the folder it is in.

| | Constant | Variable |
|---|---|---|
| Changes while running | never: resolved when the project is compiled | yes, through atomic operations (set, increment) |
| Fields | `name`, `type`, `value` | `name`, `type`, `initial`, `label`, `min`/`max`/`step` (numeric only), `persistent`, `setting` |
| Set by an automation | no (`name.not_a_variable`) | yes |

- Types: `number`, `integer`, `boolean`, `text`. A value is of its declared type: `2` is an
  integer and a number, `2.5` only a number, `true` only a boolean, `"2"` only a text
  (`value.expected_number`, `value.expected_integer`, `value.expected_boolean`,
  `value.expected_text`). This holds for a constant's `value`, a variable's `initial`, the
  value an automation sets or adds, and the value given to a component's parameter.
- Limits: only a numeric variable has `min` and `max` (`schema.unexpected_field` otherwise);
  `min` is not above `max` (`variable.limits_invalid`); `initial` lies within them, limits
  included (`variable.initial_out_of_range`). Each of these is reported whatever the others
  find (an `initial` of another type does not hide limits the wrong way round); only the
  range waits until `initial` is a number of its type and the limits are the right way round.
- `label` is how the phone UI calls a variable, instead of its `name`, which is what conditions
  write. `step` is how much the UI changes a number at a time: only on a numeric variable,
  above 0, and whole for an integer (`variable.step_invalid`). Both go with the variable
  into the package and the state of the API. The step is for whoever shows the variable:
  the board, an automation or a program may give it any value within its limits.
- A value an automation sets lies within the variable's limits
  (`variable.set_out_of_range`, with `name` and `value`, at the value). An increment cannot
  be judged here: the engine holds every assignment to the limits while running (phase 4).
- Only a numeric variable is incremented (`variable.not_numeric`); the amount, when given, is
  of the variable's type.
- `setting: true` exposes a variable in the phone UI. `persistent: true` keeps its value across
  restarts and power cuts, on the board, for the project (`engine-semantics.md`).

## Scopes

Scopes follow the folders of the project: project root → folder → file → component (the
parameters of a sequence).

- A `.vars` file defines its names **for its folder**. Every `.vars` file of a folder adds to
  the same scope.
- A file **sees** the names of its own folder and of the folders above it, never those of
  sibling or child folders (`name.unknown` otherwise).
- **No shadowing**: two different definitions with the same name are never visible from one
  place. Defining a name that is already visible, in the same folder or in a folder above, is
  `name.redefined`, with the path of the file that defines the existing name. The second
  definition, by folder depth and then by path, is the one reported.
- **Exports and imports**: a folder shares a name by listing it in `exports` (of the file
  that defines it: `name.unknown` otherwise). Another folder uses it after importing it, by
  the `.vars` file's id and the name (`imports[]`): the name must exist there
  (`name.unknown`) and be exported (`name.not_exported`). An imported name enters the
  importing folder's scope, so the folders below it see it too, and the no-shadowing rule
  applies to it. An import may go up as well as sideways: the root may import a counter from
  `scenes/`, and then every folder sees it. Importing a definition that is already visible is
  redundant, not an error: the definition is still unique.
- **Parameters** are the innermost scope: unique within their sequence, and never a name the
  sequence's folder sees (`name.redefined`).

## Uses

An automation resolves names in the scope of its own folder:

- `do[].variable`, the variable an action sets or increments: it must be visible
  (`name.unknown`) and be a variable (`name.not_a_variable`). On an action that takes no
  variable, a stray `variable` is only `schema.unexpected_field`.
- The names of its `if` condition (`expressions.md`): each must be visible (`name.unknown`),
  and the condition must fit the types they have. A word inside a text (`mode == "night"`) is
  not a name.

A constant or a variable cannot be called `and`, `or`, `not`, `true` or `false`, the words of
the condition language (`name.reserved`, at its `name`): in a condition the word would win
and the name would never be read.

A sequence uses names too (decision 0024): an argument of a clip or of a block may take its
value from one (`valueOf`) instead of writing it. The name is a parameter of the sequence that
is not an element (`name.not_a_value` for an element one), or a constant or a variable its
folder sees (`name.unknown` otherwise). A clip's argument is a `value` or a `valueOf`, one of
the two (`schema.missing_field`, `schema.unexpected_field`). What the value is checked
against is in [`drivers.md`](drivers.md).

A constant or variable that nothing uses, is not exported and is not a setting is a warning:
`name.unused`.

### The names a sequence may take

`scopes.names_to_take` gives, for each sequence, the names a `valueOf` of it resolves to:
its parameters that are not elements, in the order it lists them, then the constants and
variables its folder sees, by name, each with its kind (`parameter`, `constant`,
`variable`) and the type of value it stands for. A name of the folder that is also a
parameter is given once, as the parameter, and not at all when the parameter is an
element: it is then no value (`name.not_a_value`). It is for whoever offers names instead of
judging one written: the board gives them with a project (`projects-on-the-board.md`,
decision 0050), worked out from the `.vars` and `.sec` files that read
(`workspace.sequence_names`), whatever else is wrong with the project. Names of every
type are given: which fit a parameter is a check of the project's (`drivers.md`).

### The names a folder sees

`scopes.names_seen` gives, by folder, the constants and variables a file in it sees, by
name, each with its kind and its type: for the project's own folder and for each folder
that has names of its own. A folder that is not listed sees what the nearest one above it
does, so the names of an automation, also of one not made yet, are those of the folder of
its file. The board gives them with a project as `seen` (`workspace.folder_names`, decision
0052), worked out from the `.vars` files that read, whatever else is wrong with the
project. An automation sets only variables, and adds only to numbers: whoever offers the
names chooses among them by `kind` and `type`.

## Components

A sequence with `parameters` is a component. Another sequence includes it with a block,
giving one argument per parameter:

| Parameter type | Argument | Otherwise |
|---|---|---|
| `element` | `element`: an element, or an element parameter of the including sequence | `argument.expected_element`; a `value` is `schema.unexpected_field` |
| `number`, `integer`, `boolean`, `text` | `value`, of that type, or `valueOf`: a name that stands for one of that type (a whole number is a number) | `argument.expected_value`, `value.expected_*`; an `element`, or both, is `schema.unexpected_field` |

Every parameter of the included sequence gets an argument (`argument.missing`), and each one
only once (`argument.duplicate`). An argument naming a parameter of another sequence is
`ref.wrong_kind` (workspace spec).

Sequences never include each other in a loop, directly (`sequence.includes_itself`) or through
others (`sequence.cycle`, with the chain of sequence names): a loop could never be flattened
into a deployment package. Each block that closes a loop is reported once. Including the same
sequence twice, at different times, is fine.

A component is only ever included. An automation that starts or stops one is
`automation.starts_component` (`sequence`), at the action: it has nothing to give its
parameters.

## Not yet

- The limits of an `integer` variable are not checked against its type: `min: 0.5` passes.
- An exported name that nothing imports is not reported as unused.
- Which board owns a variable (decision 0005): a package is for one board, which owns them
  all; open again with projects on several boards.
- Element parameters that no track plays are not reported.

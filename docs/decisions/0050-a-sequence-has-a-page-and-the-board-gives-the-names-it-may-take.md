# 0050. A sequence has a page of its own, and the board gives the names its arguments may take

- Status: Accepted
- Date: 2026-12-09

## Context
Block 5.6c is the screen of the sequence editor. The operations on a sequence (decision
0048) and its preview (decision 0049) were there, with no screen using them. What was
open: where a sequence is shown, how times are written, what an argument of a clip may be
on the screen, and, once it may be a name, who says which names there are: the scopes of
names are a rule of `core` (decision 0005, `variables-and-scopes.md`).

## Decision
- **A fifth part of the project's page, *Sequences*, and each sequence with an address of
  its own** (Joan's choice): `#/projects/<id>/sequences/<sequence id>`. Going back and
  loading the page again stay on the sequence.
- **Times are written in seconds, with decimals** (Joan's choice), and kept in whole
  milliseconds, as the format has them.
- **A parameter of a clip's action takes a value written or a name** (Joan's choice): a
  parameter of the sequence that is not an element, or a constant or a variable its
  folder sees (`valueOf`, decision 0024).
- **The board gives the names with the project.** `core` works them out
  (`scopes.names_to_take`, by the rule `check_scopes` resolves a `valueOf` with) and every
  answer that is a project carries them, by sequence (`names`). They are given whatever
  problems the project has, from the files that read: a form offers them while the
  project is being put right. The web UI offers what it is given and works out no scope.
- **The screen judges nothing.** The actions and their parameters come from the manifest
  of the element's type; every name is offered whatever its type; a clip that overlaps
  another, a name of the wrong type or a value out of its limits is saved, and the
  project says the problem next to the clip (decision 0044). The only thing a form holds
  back is a change that would take away an argument its action needs.
- **The preview is asked for again after every change**, by the revision of the project,
  and drawn from its segments: a line of level for each element, a cursor that plays at
  the speed of the clock, stops, and is dragged. A project with errors is not asked for
  one: the screen says so and leads to the problems. A component says it has none.
- **Blocks and parameters are shown, not changed**: they have no operations yet.

## Alternatives
- *Work the scopes out in the web UI*: no change to the API, and the rule of who sees a
  name written a second time, in TypeScript.
- *A request of its own for the names of a sequence*: smaller answers; one more thing to
  ask again after every change, and a moment in which the form and the project disagree.
- *The names by folder, and the web UI adds the parameters*: fewer repeated names in the
  answer; the rule that an element parameter is not a value would be the screen's.
- *Only values written, names shown and kept* (what was recommended): less to build; a
  sequence could not follow a setting without editing its file by hand.
- *Offer only the names of the parameter's type*: fewer wrong choices; a second judge of
  which types fit, which `core` already is.
- *A timeline dragged with a finger*: the natural editor on a large screen; on a phone
  held in one hand a form per clip is what can be hit. The drawing is there to see, and
  dragging clips can come over the same operations.

## Consequences
- Every answer that is a project is larger by the names of each sequence, and reading a
  project reads its `.vars` and `.sec` files once more to find them.
- The automation editor (5.7) needs the names an automation sees: `visible_definitions`
  has them, and they are not in the answer yet.
- A new clip can only be made on an element of the project whose type has actions: a
  clip on an element parameter of a component is still written by hand, since nothing
  says which type it will be given.
- Actions and parameters are shown by the names their manifests give them (`fade`, `to`):
  manifests have no words for people yet.

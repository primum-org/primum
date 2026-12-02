# 0046. The screens of variables and constants warn, and the board judges

- Status: Accepted
- Date: 2026-12-02

## Context
Block 5.5c-2 puts the operations on variables and constants (decision 0043) on the
Variables part of a project's page (decision 0045). The operations change one variable or
constant alone: a rename does not follow into who wrote the old name, a type goes with the
value it needs, and deleting is never refused. What was open: how they are grouped when a
project has several `.vars` files, where a new one goes, what a person is told before a
change that leaves others with a problem, and how a change of type is shown.

## Decision
- **A section for each `.vars` file**, called by its path, with its variables and then its
  constants. A file holds them for its folder, so the file says who sees them. Each list
  ends with the form that makes a new one in that file: nobody is asked where.
- **A project with no `.vars` file says so and leads to Files.** The web UI makes no file
  on its own with a name nobody chose.
- **A new variable or constant is asked its name, its type and its value**, which is what
  one must have. The browser makes its id, as a file's. The rest of a variable (label,
  limits, step, setting, persistent) is given in its own form once it is there.
- **Name and type are fields of the same form as the rest**, saved with the one button as
  one operation. A type goes with its value to start with in any case, and limits only
  make sense with it.
- **A type that is another starts from an empty value**, unless both are numbers. A type
  that is no number takes the limits and the step away in the same operation (`clear`),
  and the form says so before it is saved.
- **Before a rename or a deletion, the form lists who seems to write the name**: the other
  files the explorer shows that hold the name as a whole word in a text that is a value
  of their JSON. Not in the names of their fields: those are the words of the formats
  (`name`, `id`, `type`, `value`, `on`), which a person may well choose as a name, and
  every file has them. It is a warning: it lists a file that only happens to hold the
  word, or that sees another thing of that name, and the board is who says what is left
  with a problem. It is looked for when it is about to be said (the name is another, or
  deleting was asked for), since it reads every file.
- **The web UI judges no name and no value.** It does not send a change without a name,
  or without a number where one is needed, since there is nothing to send; whatever else
  is wrong is said by the board's refusal, under the form.
- **Deleting is asked for twice**, as a file's, and says nothing is kept.
- **A `.vars` file whose id cannot be read shows what it holds and takes nothing new**:
  `create_variable` names its file by id.

## Alternatives
- *One list of all the variables, the file chosen in a field when creating*: fewer
  headings with one file, but with several nobody sees which folder a name is for.
- *Rename and type each in a form of its own*: a clearer consequence each, and two more
  buttons in every variable on a phone; a type would still need the value in the same
  operation.
- *Find who uses a name by reading conditions and actions*: exact, and a second reader of
  expressions and scopes in TypeScript that must agree with `core`. An operation of
  `core` that renames every use is the way (noted in the plan).
- *Refuse in the browser a name another variable has*: the rules of names and scopes are
  in `core`, and a second copy would disagree with it one day.

## Consequences
- A rename is honest and blunt: the person is told the files, then fixes them by hand,
  until an operation renames the uses.
- The warning does not look in the file that defines the name: its own `exports` are
  left for the project's problems to say.
- Two variables may be given one name: `core` takes the second and the project says both
  have a problem (decision 0043).
- The button that deletes, asked for twice, is one component for variables and constants;
  the row of a file has its own copy still.

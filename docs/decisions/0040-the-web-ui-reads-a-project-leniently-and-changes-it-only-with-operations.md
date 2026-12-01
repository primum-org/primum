# 0040. The web UI reads a project leniently, and changes it only with operations

- Status: Accepted
- Date: 2026-12-01

## Context
Block 5.4c gives the web UI its first screens over a project the board keeps: the list, a
project file given and taken, and forms for what the two operations of `core` change. The
board answers a project as its files, as text, with its problems; a project is kept with
them (decision 0038), so a file may be anything. The UI needs the shapes of the formats,
which exist only as the schemas in `schemas/` (decision 0008), and a way to show a form
over a file nobody promises is valid.

## Decision
- **The types of the formats are generated in the web UI's build**, by
  `apps/webui/tools/gen-formats.mjs`, from `schemas/` into `src/generated/formats.ts`: one
  interface per object, named as `core` names its classes. With the API's types
  (decision 0035), at every build and check, and not in the repository. No dependency:
  the subset of JSON Schema the formats use is small.
- **A file is read field by field** (`src/project.ts`): a field is taken only if it is
  what its format says, and what is not is left out for the project's problems to say. A
  variable is shown when it has an `id` and a `type`, whatever else is wrong with it: it
  can then be named by an operation and fixed. An initial value that is none of its type
  is shown as the empty one of the type (an empty text, No, an empty field for a number)
  and said: saving gives the variable the value shown.
- **Nothing in the UI writes a file.** A form builds one operation with only what differs
  from what the project has (an optional field left empty is cleared), sends it with the
  revision it saw, and shows the project the board answers.
- **One Save per object**: the project's own data, each variable. Limits and an initial
  value only make sense together, and an operation is made whole or not at all.
- **A change that is not made is said next to the form it came from**, with the issues
  `core` gave. A stale one reads the project again; a form goes back to what the project
  has only when its own object changed (compared by what it says, not by the object read),
  so a change elsewhere, or the project read again, leaves what is being typed.
- **A project that changed elsewhere is read again** when the state's `projects` number
  changes, and when the connection is back; never for a state that says the same number,
  of which a show says several a second.
- **A file of a project the board already keeps is confirmed before it replaces it**: the
  board says the revision it keeps, and the second request names it.

## Alternatives considered
- Generating the TypeScript types from `tools/gen_schemas.py`, into the repository: one
  generator for two languages, and a generated file to keep in step by hand in a folder
  whose other generated file is made by the build.
- `json-schema-to-typescript`: a dependency, with its own reading of `$ref` between files,
  for fifty flat interfaces.
- Trusting a file once the board says the project is valid: a form over a project with
  problems is the case this block exists for.
- Saving each field as it is left, as the settings of the Control screen do: a minimum
  above the old maximum would be refused before the new maximum could be typed.
- Keeping what was typed after another device changed the same object: the next Save
  would put back, unseen, the fields the person never touched.

## Consequences
- A format that leaves the subset of JSON Schema fails the web UI's build, as it fails
  `just gen`.
- A variable without an `id` or with a `type` that is none cannot be fixed from the phone
  until an operation can name it (5.5).
- A form whose object another device changes loses what was being typed in it.
- The web UI repeats the board's limit for a project file (8 MiB), to say it before
  sending; if the board's changes, both do.

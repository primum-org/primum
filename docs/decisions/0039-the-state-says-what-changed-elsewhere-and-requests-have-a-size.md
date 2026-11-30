# 0039. The state says what changed elsewhere, and every request has a size

- Status: Accepted
- Date: 2026-11-30

## Context
Block 5.4b-2 gives the runtime what the editing screens of 5.4c need: the `label` and `step`
of a variable on the phone, a way for a second device to learn that a project or the active
package changed, a date to show instead of a hash, and no open door for a forgotten device.
The review of 5.4b-1 also found that a JSON body of any size is read and parsed on the
event loop.

## Decision
- **`label` and `step` are optional fields of a package's variable, in `schemaVersion` 1.**
  A package without them is byte for byte what it was. A runtime older than this one
  refuses a package that has them (unknown field): packages are built for the board they
  go to, and there is no release yet.
- **`step` is a hint for whoever shows the variable.** The board checks that it is one
  (above 0, whole for an integer) and never holds a value to it.
- **The state carries pointers, not lists**: `package`, the hash of what runs, and
  `projects`, a number that changes with any change to the projects. A device that sees
  another value reads the list it shows again. The state stays small and cheap to say.
- **Dates only when the time is trusted** (the clock the schedules use): `storedAt` of a
  package, in the pointers file, and `changedAt` of a project, in a note beside its file.
  Otherwise `null`. The date of the file on the card is never used.
- **Every JSON body is cut at 64 KiB**, by a middleware, before FastAPI reads it; the two
  routes that take a file read it themselves, a piece at a time, with their own limit.
- **An open WebSocket asks again whether its device is paired** when the service forgets
  one, and at every beat, and closes with 1008 if it is not.

## Alternatives considered
- `schemaVersion` 2 for the package: a migration and a test for two optional fields that
  change nothing of what a package without them means.
- The list of projects inside the state: every state said (several a second during a fade)
  would carry it, and it would have to be kept in memory and in step with the card.
- The date of the file (`mtime`): always there, and wrong on a Pi that has not yet heard
  the time, which starts at the time it was last shut down.
- Parsing JSON off the event loop instead of limiting it: FastAPI does the parsing before
  the route runs; with a limit of 64 KiB the parse is under a millisecond.
- A registry of open connections by device, closed by `forget`: exact, and it would not
  see a code renewed by `primum-pairing`, another process.

## Consequences
- `projects` starts over with the service: a device must read the projects after it
  connects again, not only when the number changes.
- A package or project stored before the board knows the time has no date, for good.
- A new route that takes a file must be added to `UPLOADS` in `api/app.py`, or it is cut
  at 64 KiB.
- A device forgotten from the board (`--renew`) may be sent states for up to a beat (2 s).

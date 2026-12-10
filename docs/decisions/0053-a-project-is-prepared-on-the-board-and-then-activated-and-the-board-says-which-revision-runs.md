# 0053. A project is prepared on the board and then activated, and the board says which revision runs

- Status: Accepted
- Date: 2026-12-10

## Context
A project is edited on the board from a phone (5.4 to 5.7), and what the board runs is a
package (decision 0033). Between the two there was a computer: `primum build` made the
package and something sent it. Block 5.8 closes that. What was open: who compiles; whether
putting a project to work is one step or two; where it is asked for; and how a person
knows whether what runs has the last changes.

## Decision
- **The board builds the package**, with `core`'s compiler and the profiles and drivers
  it checks its projects against: `POST /api/projects/{id}/package`. The package is the
  document `primum build` writes, and it is stored by the same path as one given from
  outside: checked against this board, kept as the staged one. No second way in.
- **The request names the revision the caller saw**, as an operation does: a package is
  never built from a project another device changed meanwhile without the person seeing it.
- **Two steps, as decision 0033 says: prepare, then activate.** Preparing changes nothing
  that runs. Activating is the request there was, with the hash of the package prepared.
  The page says what activating does beside the button that does it; the press is the
  confirmation. Nothing moves hardware without a person asking for exactly that.
- **A project with errors is not built**; one with warnings is, as `primum build` does.
  The page does not offer to prepare a project the board says is not valid, and the board
  refuses it all the same (`project.build_refused`, with the errors).
- **The board notes, for each package it keeps, the id of its project and, for one it
  built, the revision of the project it was built from**, in the state file of the
  packages. `GET /api/package` says both. A package given from outside says no revision.
- **Whether what runs is the project as it is now is a comparison of revisions**, made by
  the page: the package that runs is of this project and was built from the revision
  shown. Not a comparison of what they hold: that would be compiling the project at each
  look.
- **A revision is of the files, not of the package**: a file moved is another revision and
  the same package. Prepared again, the board notes the new revision for the package that
  already runs, and the page says there is nothing to activate.
- **It is asked for in the project's page**, with what the project says of itself.
  Settings keeps the packages as they are, and going back to the one before.

## Alternatives considered
- **One button that builds and activates**: one press, and one request, changes what a
  board does. Decision 0033 chose two steps for that reason, and a slow build on a Pi
  would leave a person waiting without knowing which half failed.
- **A confirmation after pressing Activate**, as in Settings: three presses for what a
  person does after every change. There the button is in a list of packages; here the
  page says what it does before it is pressed.
- **Compile at each read and compare hashes**: exact, also for a package given from
  outside, and it costs a whole build each time a project is looked at.
- **Compile in the browser**: `core` is Python, and the board has the profiles and the
  drivers the package is checked against.
- **A way to send the package to another board**: several boards are after version 1.

## Consequences
- A project is made, changed and put to work from a phone, with no computer.
- A package given from outside for a project the board keeps is said to be "as it was
  before the last changes", even if it is the same: the board cannot tell without
  building. Preparing it again settles it.
- The state file of the packages has two more fields, `owners` and `built`. A state
  written before has neither: the package that runs still says its project (it is read
  to be run) and no revision, so the project is said to run as it was until it is
  prepared again.
- Building is as long as checking the project plus checking the package; it is off the
  event loop, and not measured on a Pi.

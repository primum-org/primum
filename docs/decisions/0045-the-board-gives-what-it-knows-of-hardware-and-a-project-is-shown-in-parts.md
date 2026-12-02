# 0045. The board gives what it knows of hardware, and a project is shown in parts

- Status: Accepted
- Date: 2026-12-02

## Context
Block 5.5c puts the operations on variables, constants, boards and elements (decisions
0043, 0044) on screens. Two things come before any form. A form for an element offers the
pins of its board and the options of its type, which are in the board profiles and the
driver manifests: the web UI has neither. And the project's page already has three
sections one under the other; with the new screens it is too long for a phone.

## Decision
- **The board gives the profiles and the manifests it has**: `GET /api/hardware` answers
  `{boards, drivers}`, each profile and each manifest as its file is, behind pairing as
  everything else. They are the ones the board checks its projects against, so a screen
  offers what the board accepts, whatever version each has.
- **As their files are, not as a model of the API.** Their shape is their schema's
  (`board-profile.schema.json`, `driver.schema.json`), which the web UI already has types
  from (decision 0008). A second description of them in the API's models would be a second
  source.
- **Read once, when the service starts**, and asked for once by a page, when a screen
  needs them: they change only with the version of Primum.
- **A screen that has not been given them shows the hardware as the project writes it**
  (the model's word, the GPIO number) and asks again when the board is back. Nothing is
  hidden for lack of them.
- **A project is shown in four parts**: Summary (what it says of itself, whether it has
  problems, the problems), Files, Variables and Hardware. Each has its address
  (`#/projects/<id>/files`); the first is the project's own (`#/projects/<id>`), and a
  word that is no part shows it.
- **Every part stays in the page, and the others are out of sight**: what is typed in one
  is still there after a look at another. The project is read once for all of them.
- **Hardware only shows, for now**: the boards with the name of their model, the elements
  with their type in words, their board and their pin as GPIO and as pin of the header.
  Its forms are the next pull request.

## Alternatives
- *The profiles and manifests built into the web UI*: no request, and they work offline.
  But the web UI and the service are deployed together today and may not be tomorrow
  (Primum Studio, a page kept open across an update): a screen would offer a pin or an
  option the board then refuses.
- *One endpoint each* (`/api/boards`, `/api/drivers`): two requests for what is always
  needed together.
- *Only what a form needs* (the free pins of a board, the options of a type), worked out
  by the board: more endpoints and more to keep in step, for a few kilobytes saved. Which
  pins are taken is in the project, which the page already has.
- *Parts without an address*: loading the page again, or coming back from another screen,
  would always land on the first.
- *A route for each part, each its own component*: what is typed in a part would be lost
  on leaving it, and the project would be held outside the page that shows it.

## Consequences
- The answer is some 5 KiB today and grows with every profile and manifest. It is the
  same for every device and never changes while the service runs.
- A profile says more than a form needs (the GPIO chip, the PWM controller): a paired
  device reads it all. Nothing in it is a secret: the files are in the repository.
- Going from part to part adds to the browser's history, as going from screen to screen
  does: back goes to the part before.
- The whole project page is in the document at once, as it was before the parts.
- A problem can later lead to the part its file is shown in; none does yet.

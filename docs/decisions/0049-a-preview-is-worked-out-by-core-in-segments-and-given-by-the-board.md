# 0049. A preview is worked out by `core`, in segments, and given by the board

- Status: Accepted
- Date: 2026-12-02

## Context
Block 5.6b is the simulated preview of the sequence editor: what a sequence does, shown
without moving hardware. The rule of who commands an element is a pure function of `core`
(decision 0017) and the compiler turns clips into commands with it (decision 0024); what a
command does to the level of an output, a fade included, was only in the runtime's
controller (decision 0027). What was open: who works the preview out, in what shape, for
which projects, and with what values for what is only known while running.

## Decision
- **`core` works it out** (`primum_core.preview`), from a `Workspace` and with the pieces
  the compiler uses: the same flattening, the same commands, the same arguments. The web
  UI draws it and judges nothing.
- **The answer is segments**: for each element the sequence commands, pieces of time with
  the level at their start and at their end, flat or a straight line, and the clip that
  commands it. Not samples: segments are exact, as many as the clips ask for however long
  the sequence is, and a screen can draw them at any zoom.
- **Only a project with no errors has a preview** (Joan's choice). The board answers the
  errors instead. A preview of what can be understood of a broken project could show what
  the board would never do.
- **A variable is read at its initial value** (recommended; Joan's card open when this was
  written), and the preview says which variables it read and with what value.
- **It is the sequence alone**: no other sequence, no hand on an output, no priority.
- **A component has no preview of its own.**
- **The board gives it for a project it keeps**, by the id of the sequence
  (`GET /api/projects/{id}/sequences/{sequence}/preview`), with the revision it is of.
  Every edit is an operation that is kept, so there is no draft to send.
- **A test holds the preview to the engine**: every sequence of the test show, started
  alone on a simulated board, is where its preview says inside every segment.

## Alternatives
- *Work it out in the web UI*: no request, and a second implementation of who commands an
  element and of fades, in TypeScript, to keep equal to the engine by hand.
- *Run the real engine on a simulated HAL with a clock moved by hand, and record it*: the
  truest, but the engine is the runtime's, not pure, and it would give samples.
- *Samples every few milliseconds*: simple to draw; their number grows with the length of
  the sequence, which the format does not limit, and they lose the instant of a change.
- *Compile a package and preview that*: a package needs exactly one board, which a
  preview does not.
- *Preview what can be understood of a project with errors*: see above.

## Consequences
- The rule of how a fade starts and moves is written twice, in the controller and in
  `primum_core.preview`; the test that compares them is what keeps them equal. A change
  to fades changes both.
- While a project has an error anywhere, no sequence of it has a preview: the editor must
  say so and lead to the problems.
- Values of variables given by the caller, several sequences at once and a preview of a
  package are for when something needs them.
